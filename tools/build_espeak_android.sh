#!/bin/sh
# Builds the eSpeak NG parts the app needs, for every ABI it ships.
#
# The repo does not carry these binaries: they are rebuilt here, from a pinned eSpeak NG tag,
# so the tree never holds a .so or a data file it cannot regenerate.
#
# Produces:
#   src/main/jniLibs/<abi>/libespeak-ng.so   one per ABI in $ABIS
#   src/main/assets/espeak-ng-data.zip       the compiled voice data, at the path
#                                            NvidiatorService.ensureEspeakData expects
#
# The voice data is ABI-independent, so it comes from a host build: eSpeak NG compiles it by
# running its own binary (espeak-ng --compile-intonations, --compile-phonemes, --compile=<lang>),
# and an Android binary cannot run on the build machine. The libraries are cross-compiled with
# the NDK.
#
# libpcaudio is deliberately not built. eSpeak NG only links it for live audio playback, which
# the app never uses: espeakBridge synthesises in SYNCHRONOUS mode and takes the PCM through a
# callback. pcaudiolib also needs an audio backend (ALSA, PulseAudio or OSS), none of which
# exists on Android, so a libpcaudio.so for Android would be a file that looks right and cannot
# play anything. With -DUSE_LIBPCAUDIO=OFF the engine's only dependencies are Android system
# libraries, and the check below proves that on every build.
#
# Usage:
#   ANDROID_NDK_HOME=/path/to/ndk tools/build_espeak_android.sh
#
# Environment:
#   ANDROID_NDK_HOME  required, an Android NDK (r27 tested)
#   ESPEAK_TAG        eSpeak NG tag to build, default 1.52.0
#   ANDROID_API       minimum API level, default 24 (the app's minSdk)
#   ABIS              ABIs to build, default "arm64-v8a x86_64"
#   WORK_DIR          where the builds happen, default build/espeak
#   JOBS              parallel build jobs, default the number of CPUs
set -eu

HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/.." && pwd)

TAG=${ESPEAK_TAG:-1.52.0}
API=${ANDROID_API:-24}
ABIS=${ABIS:-"arm64-v8a x86_64"}
WORK=${WORK_DIR:-$ROOT/build/espeak}
JOBS=${JOBS:-$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 4)}
NDK=${ANDROID_NDK_HOME:-${ANDROID_NDK_ROOT:-}}

fail() {
	echo "ERROR: $*" >&2
	exit 1
}

# --- what we need on this machine -------------------------------------------------------------
[ -n "$NDK" ] || fail "ANDROID_NDK_HOME is not set. Point it at an Android NDK, for example \$ANDROID_HOME/ndk/27.2.12479018"
[ -f "$NDK/build/cmake/android.toolchain.cmake" ] || fail "ANDROID_NDK_HOME ($NDK) has no build/cmake/android.toolchain.cmake, so it is not an NDK"
command -v cmake >/dev/null 2>&1 || fail "cmake is not installed"
command -v git >/dev/null 2>&1 || fail "git is not installed"
command -v zip >/dev/null 2>&1 || fail "zip is not installed"

READELF=$(ls "$NDK"/toolchains/llvm/prebuilt/*/bin/llvm-readelf 2>/dev/null | head -1)
[ -n "$READELF" ] || fail "no llvm-readelf under $NDK/toolchains/llvm/prebuilt, so the built libraries cannot be checked"

echo "eSpeak NG $TAG, ABIs: $ABIS, API $API, NDK $NDK"

# --- 1. the source ----------------------------------------------------------------------------
SRC=$WORK/espeak-ng
mkdir -p "$WORK"
if [ ! -d "$SRC/.git" ]; then
	echo "Cloning eSpeak NG $TAG"
	git clone --depth 1 --branch "$TAG" https://github.com/espeak-ng/espeak-ng "$SRC" \
		|| fail "cannot clone eSpeak NG $TAG"
fi
# The pinned tag is what makes the build reproducible; a moved tree is a build error, not a surprise.
HEAD_TAG=$(git -C "$SRC" describe --tags --always 2>/dev/null || echo unknown)
echo "Source at $HEAD_TAG"

CMAKE_OPTS="-DCMAKE_BUILD_TYPE=Release \
	-DBUILD_SHARED_LIBS=ON \
	-DUSE_LIBPCAUDIO=OFF \
	-DUSE_SPEECHPLAYER=OFF \
	-DUSE_MBROLA=OFF \
	-DUSE_LIBSONIC=OFF \
	-DUSE_KLATT=ON"

# --- 2. host build: the voice data ------------------------------------------------------------
echo "Building the host binary to compile the voice data"
cmake -S "$SRC" -B "$WORK/host" $CMAKE_OPTS >"$WORK/host-configure.log" 2>&1 \
	|| fail "cmake could not configure the host build, see $WORK/host-configure.log"
cmake --build "$WORK/host" --target data -j"$JOBS" >"$WORK/host-build.log" 2>&1 \
	|| fail "the host build failed, see $WORK/host-build.log"

DATA=$WORK/host/espeak-ng-data
[ -f "$DATA/phontab" ] || fail "the host build produced no espeak-ng-data/phontab: the voice data would be empty"
[ -f "$DATA/phondata" ] || fail "the host build produced no espeak-ng-data/phondata"
DICT_COUNT=$(ls "$DATA"/*_dict 2>/dev/null | wc -l | tr -d ' ')
[ "$DICT_COUNT" -gt 50 ] || fail "only $DICT_COUNT dictionaries were compiled; eSpeak NG ships around 100, so the data build is incomplete"
echo "Voice data: $DICT_COUNT dictionaries, $(find "$DATA" -type f | wc -l | tr -d ' ') files, $(du -sk "$DATA" | cut -f1) KB"

# --- 3. cross builds: one library per ABI -----------------------------------------------------
# shellcheck disable=SC2086
for ABI in $ABIS; do
	echo "Building libespeak-ng.so for $ABI"
	cmake -S "$SRC" -B "$WORK/$ABI" $CMAKE_OPTS \
		-DCMAKE_TOOLCHAIN_FILE="$NDK/build/cmake/android.toolchain.cmake" \
		-DANDROID_ABI="$ABI" \
		-DANDROID_PLATFORM="android-$API" >"$WORK/$ABI-configure.log" 2>&1 \
		|| fail "cmake could not configure $ABI, see $WORK/$ABI-configure.log"
	# Only the library target: the data targets run the engine binary, which is an Android
	# binary here and cannot execute on this machine. The data came from the host build.
	cmake --build "$WORK/$ABI" --target espeak-ng -j"$JOBS" >"$WORK/$ABI-build.log" 2>&1 \
		|| fail "the $ABI build failed, see $WORK/$ABI-build.log"

	SO=$WORK/$ABI/src/libespeak-ng/libespeak-ng.so
	[ -f "$SO" ] || fail "the $ABI build produced no libespeak-ng.so"

	case "$ABI" in
		arm64-v8a) WANT_MACHINE="AArch64" ;;
		x86_64) WANT_MACHINE="Advanced Micro Devices X86-64" ;;
		armeabi-v7a) WANT_MACHINE="ARM" ;;
		x86) WANT_MACHINE="Intel 80386" ;;
		*) fail "unknown ABI $ABI: add its expected ELF machine to this script" ;;
	esac
	MACHINE=$("$READELF" -h "$SO" | sed -n 's/^ *Machine: *//p')
	[ "$MACHINE" = "$WANT_MACHINE" ] || fail "$ABI/libespeak-ng.so is built for '$MACHINE', not '$WANT_MACHINE'"

	# Every shared library it needs must be one Android provides, or one we ship next to it.
	for NEEDED in $("$READELF" -d "$SO" | sed -n 's/.*Shared library: \[\(.*\)\]/\1/p'); do
		case "$NEEDED" in
			libc.so|libm.so|libdl.so|liblog.so|libstdc++.so|libz.so|libespeak-ng.so) ;;
			*) fail "$ABI/libespeak-ng.so needs $NEEDED, which this script does not build or ship. Do not ship a library that cannot load: fix the build or add the dependency here." ;;
		esac
	done

	mkdir -p "$ROOT/src/main/jniLibs/$ABI"
	cp "$SO" "$ROOT/src/main/jniLibs/$ABI/libespeak-ng.so"
	echo "  $(du -k "$SO" | cut -f1) KB, dependencies: $("$READELF" -d "$SO" | sed -n 's/.*Shared library: \[\(.*\)\]/\1/p' | tr '\n' ' ')"
done

# --- 4. the data archive ----------------------------------------------------------------------
# The zip holds the CONTENTS of espeak-ng-data at its root, because ensureEspeakData unpacks it
# into a folder that is already called espeak-ng-data and espeakBridge then looks for
# <parent>/espeak-ng-data/phontab.
mkdir -p "$ROOT/src/main/assets"
ZIP=$ROOT/src/main/assets/espeak-ng-data.zip
rm -f "$ZIP"
(cd "$DATA" && zip -qr "$ZIP" .) || fail "could not write $ZIP"
[ -f "$ZIP" ] || fail "no $ZIP after zipping the voice data"

# Check the archive really contains what the app looks for, at the root.
unzip -l "$ZIP" | grep -q ' phontab$' || fail "$ZIP has no phontab at its root: the app would find no voices"
unzip -l "$ZIP" | grep -q ' phondata$' || fail "$ZIP has no phondata at its root"

echo
echo "Done."
echo "  src/main/jniLibs/*/libespeak-ng.so   $(ls "$ROOT"/src/main/jniLibs/*/libespeak-ng.so 2>/dev/null | wc -l | tr -d ' ') ABI(s)"
echo "  src/main/assets/espeak-ng-data.zip   $(du -k "$ZIP" | cut -f1) KB, $(unzip -l "$ZIP" | tail -1 | awk '{print $2}') files"
