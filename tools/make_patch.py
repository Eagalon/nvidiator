#!/usr/bin/env python3
"""Builds a patch from one published APK to the next, so an update can be a few MB instead of 120.

    python3 tools/make_patch.py --old old.apk --new new.apk --out name.patch
    python3 tools/make_patch.py --old old.apk --new new.apk --out name.patch --json

An APK is one signed file, so the only thing that can be installed is a whole file whose bytes are
exactly the published ones. A patch therefore has to reproduce the new file byte for byte, and the
applier checks the result against the sha256 in the patch before anything is installed. This tool
does not re-sign and does not rebuild the zip: it copies runs of the old file and adds the runs that
are new.

Why a format of our own rather than bsdiff: bsdiff needs the whole file in memory to build its
suffix array (it was killed on a 120 MB APK here), and a bsdiff patch applied on a phone wants a few
times the file size in RAM. This format is applied by streaming: copy a run from the old file, or
append a deflated run, with memory bounded by one block. The builder uses the zip's own entry
boundaries first, so an entry that did not change (80 MB of a typical build) costs 13 bytes, and
then a rolling-hash match inside the entries that did change, so a small edit to a compressed
archive costs its edit and not the whole archive.

The format, all integers big-endian:

    "NVPATCH1"                      8 bytes
    format                          uint32, 1
    sha256 of the base APK          32 bytes
    sha256 of the result APK        32 bytes
    length of the result            uint64
    ops until the end of the file:
        0x01 COPY   offset uint64, length uint32
        0x02 ADD    rawLength uint32, compLength uint32, deflated bytes

See docs/patch-updates.md for how a release publishes these and how the app uses them.
"""
import argparse
import hashlib
import json
import os
import struct
import sys
import zipfile
import zlib

MAGIC = b"NVPATCH1"
FORMAT = 1
COPY = 0x01
ADD = 0x02
CHUNK = 1 << 20
BLOCK = 4096
#: A patch this fraction of the APK or larger is not worth publishing: the saving is gone and the
#: applier is one more thing that can fail.
WORTH_IT = 0.75


# --- reading the two files ---------------------------------------------------------------------


def _central_offset(path):
    """Where the central directory starts, read from the end-of-central-directory record.

    Only the last 64 KB is read: the record sits at the very end, and a 120 MB APK does not need to
    be in memory to find it."""
    with open(path, "rb") as f:
        f.seek(0, os.SEEK_END)
        size = f.tell()
        back = min(size, 1 << 16)
        f.seek(size - back)
        tail = f.read(back)
    i = tail.rfind(b"PK\x05\x06")
    if i < 0 or i + 22 > len(tail):
        raise SystemExit("%s is not a zip file: no end-of-central-directory record" % path)
    return struct.unpack("<I", tail[i + 16:i + 20])[0]


def _regions(path):
    """Every region of the file, in order: one per zip entry, then the tail.

    A region runs from a local header to the next one, so it carries the header, the data and the
    data descriptor together: copying it copies everything the entry needs. The tail is the APK
    signing block, the central directory and the end record."""
    with zipfile.ZipFile(path) as z:
        infos = sorted(z.infolist(), key=lambda i: i.header_offset)
        names = [i.filename for i in infos]
        starts = [i.header_offset for i in infos]
    size = os.path.getsize(path)
    cd = _central_offset(path)
    regions = []
    for i, start in enumerate(starts):
        stop = starts[i + 1] if i + 1 < len(starts) else cd
        regions.append((names[i], start, stop))
    if cd < size:
        regions.append(("", cd, size))
    return regions


def _read(path, offset, length):
    with open(path, "rb") as f:
        f.seek(offset)
        return f.read(length)


def _same(path_a, a_off, path_b, b_off, length):
    """Whether two runs of two files are identical, compared in chunks."""
    with open(path_a, "rb") as fa, open(path_b, "rb") as fb:
        fa.seek(a_off)
        fb.seek(b_off)
        left = length
        while left > 0:
            n = min(CHUNK, left)
            if fa.read(n) != fb.read(n):
                return False
            left -= n
    return True


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(CHUNK)
            if not chunk:
                break
            h.update(chunk)
    return h.digest()


# --- writing the patch -------------------------------------------------------------------------


class Writer:
    """Writes ops and keeps the counts the report needs."""

    def __init__(self, out):
        self.out = out
        self.copies = 0
        self.adds = 0
        self.copied = 0
        self.added = 0

    def copy(self, offset, length):
        if length <= 0:
            return
        self.out.write(struct.pack(">BQI", COPY, offset, length))
        self.copies += 1
        self.copied += length

    def add(self, data):
        if not data:
            return
        c = zlib.compressobj(9, zlib.DEFLATED, -15)
        packed = c.compress(data) + c.flush()
        self.out.write(struct.pack(">BII", ADD, len(data), len(packed)))
        self.out.write(packed)
        self.adds += 1
        self.added += len(packed)


# --- matching inside an entry that changed -----------------------------------------------------


def _weak_index(old_data):
    """Weak checksum of every BLOCK-aligned window of the old entry, mapped to its offsets."""
    index = {}
    for off in range(0, max(0, len(old_data) - BLOCK + 1), BLOCK):
        a = sum(old_data[off:off + BLOCK]) & 0xFFFF
        b = sum((BLOCK - t) * old_data[off + t] for t in range(BLOCK)) & 0xFFFF
        index.setdefault((a << 16) | b, []).append(off)
    return index


def _extend(old_data, off, new_data, i, length):
    """How far two runs agree from a starting point, in chunks and then byte by byte."""
    n = len(new_data)
    m = len(old_data)
    while i + length + BLOCK <= n and off + length + BLOCK <= m:
        if old_data[off + length:off + length + BLOCK] != new_data[i + length:i + length + BLOCK]:
            break
        length += BLOCK
    while i + length < n and off + length < m and old_data[off + length] == new_data[i + length]:
        length += 1
    return length


def _match_region(writer, old_data, old_base, new_data):
    """Copy the runs of this entry that the old file already has, and add the rest.

    The old entry is indexed on its BLOCK boundaries and the new one is walked from every byte, so
    a run that shifted by an arbitrary number of bytes is still found. A match is only taken after
    the bytes are compared, so a weak-checksum collision costs time, not correctness."""
    n = len(new_data)
    if n < BLOCK or len(old_data) < BLOCK:
        writer.add(new_data)
        return
    index = _weak_index(old_data)
    mask = 0xFFFF
    a = sum(new_data[0:BLOCK]) & mask
    b = sum((BLOCK - t) * new_data[t] for t in range(BLOCK)) & mask
    literal = 0
    i = 0
    while i + BLOCK <= n:
        hit = index.get((a << 16) | b)
        if hit:
            best = None
            for off in hit:
                if old_data[off:off + BLOCK] == new_data[i:i + BLOCK]:
                    length = _extend(old_data, off, new_data, i, BLOCK)
                    if best is None or length > best[1]:
                        best = (off, length)
            if best is not None:
                if literal < i:
                    writer.add(new_data[literal:i])
                writer.copy(old_base + best[0], best[1])
                i += best[1]
                literal = i
                if i + BLOCK > n:
                    break
                a = sum(new_data[i:i + BLOCK]) & mask
                b = sum((BLOCK - t) * new_data[i + t] for t in range(BLOCK)) & mask
                continue
        if i + BLOCK >= n:
            break
        outgoing = new_data[i]
        a = (a - outgoing + new_data[i + BLOCK]) & mask
        b = (b - BLOCK * outgoing + a) & mask
        i += 1
    if literal < n:
        writer.add(new_data[literal:n])


# --- the tool ----------------------------------------------------------------------------------


def make_patch(old_path, new_path, out_path):
    """Writes the patch and returns a small report about it."""
    old_size = os.path.getsize(old_path)
    new_size = os.path.getsize(new_path)
    base_sha = _sha256(old_path)
    result_sha = _sha256(new_path)
    # The tail is a region too, named "": the signing block and the central directory are usually
    # identical between two builds, so they cost a copy rather than their few hundred KB.
    old_regions = {name: (start, stop) for name, start, stop in _regions(old_path)}

    with open(out_path, "wb") as out:
        out.write(MAGIC)
        out.write(struct.pack(">I", FORMAT))
        out.write(base_sha)
        out.write(result_sha)
        out.write(struct.pack(">Q", new_size))
        writer = Writer(out)
        for name, start, stop in _regions(new_path):
            length = stop - start
            if length <= 0:
                continue
            span = old_regions.get(name)
            if span and span[1] - span[0] == length and _same(old_path, span[0], new_path, start, length):
                # An entry that did not change: its compressed bytes are the same, so this run is a
                # copy and costs 13 bytes in the patch.
                writer.copy(span[0], length)
                continue
            new_data = _read(new_path, start, length)
            old_data = _read(old_path, span[0], span[1] - span[0]) if span else b""
            _match_region(writer, old_data, span[0] if span else 0, new_data)

    patch_size = os.path.getsize(out_path)
    return {
        "patch": out_path,
        "bytes": patch_size,
        "oldBytes": old_size,
        "newBytes": new_size,
        "ratio": round(patch_size / new_size, 4) if new_size else 0,
        "worthIt": patch_size < new_size * WORTH_IT,
        "baseSha256": base_sha.hex(),
        "resultSha256": result_sha.hex(),
        "copies": writer.copies,
        "adds": writer.adds,
        "copiedBytes": writer.copied,
        "addedBytes": writer.added,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="Build a patch from one APK to the next.")
    ap.add_argument("--old", required=True, help="the published APK the patch applies to")
    ap.add_argument("--new", required=True, help="the APK the patch produces")
    ap.add_argument("--out", required=True, help="where to write the patch")
    ap.add_argument("--json", action="store_true", help="print the report as JSON")
    args = ap.parse_args(argv)
    report = make_patch(args.old, args.new, args.out)
    if args.json:
        print(json.dumps(report))
    else:
        print("%s: %d bytes for %d bytes of APK (%.1f%%), %d copies, %d adds, worth publishing: %s"
              % (report["patch"], report["bytes"], report["newBytes"], 100 * report["ratio"],
                 report["copies"], report["adds"], report["worthIt"]))
    return 0 if report["worthIt"] else 1


if __name__ == "__main__":
    sys.exit(main())
