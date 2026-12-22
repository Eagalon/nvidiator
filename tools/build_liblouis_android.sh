#!/bin/sh
# Builds liblouis, the braille translation library, for every ABI the app ships, and packs the
# braille tables the app carries.
#
# The repo does not carry the binary or the tables: they are rebuilt here from a pinned liblouis
# release whose SHA-256 is checked, so the tree never holds a .so or a data file it cannot
# regenerate. This is the same shape as tools/build_espeak_android.sh, and deliberately so.
#
# Produces:
#   src/main/jniLibs/<abi>/liblouis.so      one per ABI in $ABIS
#   src/main/assets/liblouis-tables.zip     the braille tables, at the path
#                                           NvidiatorService.ensureLouisTables unpacks
#   build/liblouis/host/liblouis.so         a host build, for the tests only
#
# The tables are ABI-independent text, so they come from the source tree unchanged; the library
# is cross-compiled with the NDK.
#
# Usage:
#   ANDROID_NDK_HOME=/path/to/ndk tools/build_liblouis_android.sh
#
# Environment:
#   ANDROID_NDK_HOME  required, an Android NDK (r27 tested)
#   LOUIS_TAG         liblouis release to build, default 3.40.0
#   LOUIS_SHA256      SHA-256 of that release's tarball; the build stops if it does not match
#   ANDROID_API       minimum API level, default 24 (the app's minSdk)
#   ABIS              ABIs to build, default "arm64-v8a x86_64"
#   WORK_DIR          where the builds happen, default build/liblouis
#   JOBS              parallel build jobs, default the number of CPUs
set -eu

HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/.." && pwd)

TAG=${LOUIS_TAG:-3.40.0}
SHA256=${LOUIS_SHA256:-0527738de38be935dca6e9e0031d4700a07cb4ccf6e078939f330268bd482231}
API=${ANDROID_API:-24}
ABIS=${ABIS:-"arm64-v8a x86_64"}
WORK=${WORK_DIR:-$ROOT/build/liblouis}
JOBS=${JOBS:-$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 4)}
NDK=${ANDROID_NDK_HOME:-${ANDROID_NDK_ROOT:-}}

fail() {
	echo "ERROR: $*" >&2
	exit 1
}

# --- what we need on this machine -------------------------------------------------------------
[ -n "$NDK" ] || fail "ANDROID_NDK_HOME is not set. Point it at an Android NDK, for example \$ANDROID_HOME/ndk/27.2.12479018"
[ -f "$NDK/build/cmake/android.toolchain.cmake" ] || fail "ANDROID_NDK_HOME ($NDK) has no build/cmake/android.toolchain.cmake, so it is not an NDK"
command -v make >/dev/null 2>&1 || fail "make is not installed"
command -v zip >/dev/null 2>&1 || fail "zip is not installed"
command -v unzip >/dev/null 2>&1 || fail "unzip is not installed"
command -v curl >/dev/null 2>&1 || fail "curl is not installed"

READELF=$(ls "$NDK"/toolchains/llvm/prebuilt/*/bin/llvm-readelf 2>/dev/null | head -1)
[ -n "$READELF" ] || fail "no llvm-readelf under $NDK/toolchains/llvm/prebuilt, so the built libraries cannot be checked"
TOOLCHAIN=$(cd "$(dirname "$READELF")/.." && pwd)  # .../prebuilt/<host>

echo "liblouis $TAG, ABIs: $ABIS, API $API, NDK $NDK"

# --- 1. the source ----------------------------------------------------------------------------
mkdir -p "$WORK/download"
TARBALL=$WORK/download/liblouis-$TAG.tar.gz
if [ ! -f "$TARBALL" ]; then
	echo "Downloading liblouis $TAG"
	curl -fsSL --retry 3 -o "$TARBALL.part" \
		"https://github.com/liblouis/liblouis/releases/download/v$TAG/liblouis-$TAG.tar.gz" \
		|| fail "cannot download liblouis $TAG"
	mv "$TARBALL.part" "$TARBALL"
fi
GOT=$(sha256sum "$TARBALL" | cut -d' ' -f1)
[ "$GOT" = "$SHA256" ] || fail "liblouis $TAG has SHA-256 $GOT, not $SHA256. Do not build a tarball that changed: pin the new hash deliberately."

# A fresh extract every time: an autotools tree that has been configured once refuses to be
# configured again for another target, and a stale one silently builds the wrong ABI.
rm -rf "$WORK/src"
mkdir -p "$WORK/src"
tar xzf "$TARBALL" -C "$WORK/src" --strip-components=1 || fail "cannot extract $TARBALL"
[ -f "$WORK/src/tables/en-us-g2.ctb" ] || fail "the source has no tables/en-us-g2.ctb: this is not a liblouis release tarball"

CONFIGURE_OPTS="--disable-static --enable-shared --disable-dependency-tracking"

# --- 2. host build: the library the tests load ------------------------------------------------
echo "Building liblouis for this machine (tests only)"
rm -rf "$WORK/host"
mkdir -p "$WORK/host"
(cd "$WORK/host" && "$WORK/src/configure" $CONFIGURE_OPTS >configure.log 2>&1) \
	|| fail "configure failed for the host build, see $WORK/host/configure.log"
(cd "$WORK/host" && make -j"$JOBS" >make.log 2>&1) \
	|| fail "the host build failed, see $WORK/host/make.log"
HOST_SO=$(ls "$WORK/host/liblouis/.libs/liblouis.so"* 2>/dev/null | head -1)
[ -n "$HOST_SO" ] || fail "the host build produced no liblouis.so"
cp "$HOST_SO" "$WORK/host/liblouis.so"
echo "Host library: $WORK/host/liblouis.so ($(du -k "$WORK/host/liblouis.so" | cut -f1) KB)"

# --- 3. cross builds: one library per ABI -----------------------------------------------------
# shellcheck disable=SC2086
for ABI in $ABIS; do
	case "$ABI" in
		arm64-v8a) HOST_TRIPLE="aarch64-linux-android"; WANT_MACHINE="AArch64" ;;
		x86_64) HOST_TRIPLE="x86_64-linux-android"; WANT_MACHINE="Advanced Micro Devices X86-64" ;;
		armeabi-v7a) HOST_TRIPLE="armv7a-linux-androideabi"; WANT_MACHINE="ARM" ;;
		x86) HOST_TRIPLE="i686-linux-android"; WANT_MACHINE="Intel 80386" ;;
		*) fail "unknown ABI $ABI: add its triple and expected ELF machine to this script" ;;
	esac
	CC="$TOOLCHAIN/bin/$HOST_TRIPLE$API-clang"
	[ -x "$CC" ] || fail "no $CC in the NDK: this NDK does not support $ABI at API $API"

	echo "Building liblouis.so for $ABI"
	rm -rf "$WORK/$ABI"
	mkdir -p "$WORK/$ABI"
	(cd "$WORK/$ABI" && CC="$CC" AR="$TOOLCHAIN/bin/llvm-ar" RANLIB="$TOOLCHAIN/bin/llvm-ranlib" \
		STRIP="$TOOLCHAIN/bin/llvm-strip" \
		"$WORK/src/configure" --host="$HOST_TRIPLE" --build="$(uname -m)-pc-linux-gnu" $CONFIGURE_OPTS \
		>configure.log 2>&1) \
		|| fail "configure failed for $ABI, see $WORK/$ABI/configure.log"
	(cd "$WORK/$ABI" && make -j"$JOBS" >make.log 2>&1) \
		|| fail "the $ABI build failed, see $WORK/$ABI/make.log"

	SO=$(ls "$WORK/$ABI/liblouis/.libs/liblouis.so"* 2>/dev/null | head -1)
	[ -n "$SO" ] || fail "the $ABI build produced no liblouis.so"

	MACHINE=$("$READELF" -h "$SO" | sed -n 's/^ *Machine: *//p')
	[ "$MACHINE" = "$WANT_MACHINE" ] || fail "$ABI/liblouis.so is built for '$MACHINE', not '$WANT_MACHINE'"

	# Every shared library it needs must be one Android provides, or one we ship next to it.
	for NEEDED in $("$READELF" -d "$SO" | sed -n 's/.*Shared library: \[\(.*\)\]/\1/p'); do
		case "$NEEDED" in
			libc.so|libm.so|libdl.so|liblog.so) ;;
			*) fail "$ABI/liblouis.so needs $NEEDED, which this script does not build or ship. Do not ship a library that cannot load: fix the build or add the dependency here." ;;
		esac
	done

	mkdir -p "$ROOT/src/main/jniLibs/$ABI"
	cp "$SO" "$ROOT/src/main/jniLibs/$ABI/liblouis.so"
	echo "  $(du -k "$SO" | cut -f1) KB, dependencies: $("$READELF" -d "$SO" | sed -n 's/.*Shared library: \[\(.*\)\]/\1/p' | tr '\n' ' ')"
done

# --- 4. the tables archive --------------------------------------------------------------------
# The zip holds the CONTENTS of tables at its root, because ensureLouisTables unpacks it into a
# folder that is already called liblouis-tables and the library is then given that path.
mkdir -p "$ROOT/src/main/assets"
ZIP=$ROOT/src/main/assets/liblouis-tables.zip
rm -f "$ZIP"
(cd "$WORK/src/tables" && zip -qr "$ZIP" . -x 'tests/*') || fail "could not write $ZIP"
[ -f "$ZIP" ] || fail "no $ZIP after zipping the tables"

# Check the archive really contains what the app looks for, at the root, and enough of it.
unzip -l "$ZIP" | grep -q ' en-us-g2.ctb$' || fail "$ZIP has no en-us-g2.ctb at its root: no English braille"
TABLE_COUNT=$(unzip -l "$ZIP" | grep -cE '\.(ctb|utb)$' || true)
[ "$TABLE_COUNT" -gt 200 ] || fail "$ZIP holds $TABLE_COUNT braille tables; liblouis $TAG ships around 295, so the archive is incomplete"

echo
echo "Done."
echo "  src/main/jniLibs/*/liblouis.so      $(ls "$ROOT"/src/main/jniLibs/*/liblouis.so 2>/dev/null | wc -l | tr -d ' ') ABI(s)"
echo "  src/main/assets/liblouis-tables.zip $(du -k "$ZIP" | cut -f1) KB, $TABLE_COUNT tables, $(unzip -l "$ZIP" | tail -1 | awk '{print $2}') files"
