#!/bin/sh
# Prints what the merged manifests say about the report screen, for both variants, and fails if
# the release variant carries anything an outside app could start.
#
# ReportActivity must stay unexported in release: an activity that files reports should not be a
# door. Debug builds add a trampoline (src/debug/AndroidManifest.xml) for the emulator test. This
# shows both merged manifests rather than asserting the rule, because the point is to see it.
set -e

found_debug=""
found_release=""

# Variant folder names are mixed case ("sidebysideDebug"), so compare in lower case.
for f in $(find build/intermediates -name AndroidManifest.xml 2>/dev/null | sort); do
	if grep -q 'com.irondonkey.nvidiator.ReportActivity' "$f" 2>/dev/null; then
		lower=$(echo "$f" | tr 'A-Z' 'a-z')
		case "$lower" in
			*release*) [ -z "$found_release" ] && found_release="$f" ;;
			*debug*) [ -z "$found_debug" ] && found_debug="$f" ;;
		esac
	fi
done

echo "Manifests mentioning the report screen:"
for f in $(find build/intermediates -name AndroidManifest.xml 2>/dev/null | sort); do
	if grep -q 'com.irondonkey.nvidiator.ReportActivity' "$f" 2>/dev/null; then
		echo "  $f"
	fi
done

show() {
	label="$1"
	file="$2"
	if [ -z "$file" ]; then
		echo "::error::no merged manifest for the $label variant"
		exit 1
	fi
	echo "== $label merged manifest: $file"
	# One line per activity of ours, with its exported attribute as the merger wrote it.
	# Attributes may be written across lines, so flatten before matching.
	tr '\n' ' ' < "$file" \
		| grep -o '<activity[^>]*com\.irondonkey\.nvidiator\.\(ReportActivity\|DebugTrampoline\)[^>]*>' \
		| sed 's/  */ /g' || true
}

# A build with a keystore in the repository is release-only: there is no debug variant, so the
# trampoline rule has nothing to look at here. Say that rather than failing the build over a
# variant it did not build, and keep every release rule below unconditional.
if [ -n "$found_debug" ]; then
	show debug "$found_debug"
else
	echo "::notice::this build has no debug variant, so the debug-only trampoline rule is not checked here"
fi
show release "$found_release"

if tr '\n' ' ' < "$found_release" | grep -q 'DebugTrampoline'; then
	echo "::error::the release manifest carries the debug trampoline"
	exit 1
fi
if tr '\n' ' ' < "$found_release" | grep -o '<activity[^>]*ReportActivity[^>]*>' | grep -q 'android:exported="true"'; then
	echo "::error::ReportActivity is exported in the release manifest"
	exit 1
fi
if [ -n "$found_debug" ] && ! tr '\n' ' ' < "$found_debug" | grep -o '<activity[^>]*DebugTrampoline[^>]*>' | grep -q 'android:exported="true"'; then
	echo "::error::the debug trampoline is missing or not exported, so the emulator test cannot start the screen"
	exit 1
fi
if [ -n "$found_debug" ]; then
	echo "Release has no startable report activity; debug has the trampoline."
else
	echo "Release has no startable report activity."
fi
