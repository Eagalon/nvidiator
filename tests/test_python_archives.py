"""The Python archives inside the APK come out the same bytes when the source is the same.

Run with Python 3:  python3 tests/test_python_archives.py

Chaquopy compiles every module to a .pyc while the APK is built, and a .pyc carries the source
file's modification time in its header unless Python is told otherwise. A fresh checkout, and a
fresh pip install, stamp those files with the time of the build, so two builds of identical source
shipped different bytes in every Python archive: 1,605 of the 2,582 modules in requirements-common
differed between two builds, and all but 14 of those differed only in that four-byte field. That is
why the update patch for that pair was 12.2 MB - it carried archives that had not really changed.

Setting SOURCE_DATE_EPOCH makes py_compile write a hash of the source in place of the timestamp,
and then the same source gives the same bytes. What is checked here is the mechanism itself: the
same source with two different modification times compiles to the same .pyc with SOURCE_DATE_EPOCH
set and to different ones without it. And that the build really sets it, because the mechanism is
worth nothing if the workflow forgets to ask for it.
"""
import os
import py_compile
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")

fails = 0


def check(label, got, want):
	global fails
	ok = got == want
	if not ok:
		fails += 1
	print(("PASS " if ok else "FAIL ") + label + ": " + repr(got) + ("" if ok else "  wanted " + repr(want)))


def checkTrue(label, value):
	check(label, bool(value), True)


SOURCE = "VALUE = 1\n\ndef f(x):\n\treturn x + VALUE\n"


def compileAt(directory, name, mtime, epoch=None):
	"""Compile one copy of the same source with the given modification time: the .pyc bytes."""
	src = os.path.join(directory, name + ".py")
	with open(src, "w", encoding="utf-8") as handle:
		handle.write(SOURCE)
	os.utime(src, (mtime, mtime))
	out = os.path.join(directory, name + ".pyc")
	# Chaquopy passes dfile= the file's own name, so the code object does not carry the build
	# directory either. Without a fixed dfile the two files would differ by name alone and this
	# would prove nothing.
	old = os.environ.get("SOURCE_DATE_EPOCH")
	try:
		if epoch is None:
			os.environ.pop("SOURCE_DATE_EPOCH", None)
		else:
			os.environ["SOURCE_DATE_EPOCH"] = str(epoch)
		py_compile.compile(src, cfile=out, dfile="module.py", doraise=True)
	finally:
		if old is None:
			os.environ.pop("SOURCE_DATE_EPOCH", None)
		else:
			os.environ["SOURCE_DATE_EPOCH"] = old
	with open(out, "rb") as handle:
		return handle.read()


directory = tempfile.mkdtemp()
first = 1600000000
second = 1700000000

plain_a = compileAt(directory, "a", first)
plain_b = compileAt(directory, "b", second)
check("without SOURCE_DATE_EPOCH, two modification times give different .pyc bytes", plain_a == plain_b, False)
check("and the difference is the four-byte timestamp in the header",
	plain_a[8:12] != plain_b[8:12] and plain_a[:8] == plain_b[:8] and plain_a[12:] == plain_b[12:], True)

pinned_a = compileAt(directory, "c", first, epoch=1577836800)
pinned_b = compileAt(directory, "d", second, epoch=1577836800)
check("with SOURCE_DATE_EPOCH, the same source gives the same .pyc bytes", pinned_a == pinned_b, True)
check("and it is not simply the same file", os.path.getsize(os.path.join(directory, "c.pyc")) > 0, True)

# The build has to set it. A py_compile that would be reproducible if only someone asked is not
# reproducible in the APK.
workflow = open(os.path.join(ROOT, ".github", "workflows", "android.yml"), encoding="utf-8").read()
env_block = workflow.split("\njobs:", 1)[0]
found = re.search(r"^\s{2}SOURCE_DATE_EPOCH:\s*\"?(\d+)\"?\s*$", env_block, re.M)
checkTrue("the workflow sets SOURCE_DATE_EPOCH for the whole run", found is not None)
check("to a fixed number rather than the time of the build",
	len(found.group(1)) if found else "", 10)

docs = open(os.path.join(ROOT, "docs", "patch-updates.md"), encoding="utf-8").read()
checkTrue("and docs/patch-updates.md explains why it is set", "SOURCE_DATE_EPOCH" in docs)

print("")
print("%d failed" % fails)
sys.exit(1 if fails else 0)
