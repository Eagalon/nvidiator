#!/bin/sh
# Gives the emulator a default speech engine before a check turns the reader on.
#
# Why: the app turns its accessibility service off fifteen seconds after connecting if no speech
# engine ever becomes ready (NvidiatorService, "No speech after 15 s, turning off so the phone stays
# usable"). That is right on a phone. On the emulator the google_apis image ships an engine but
# leaves tts_default_synth unset, so speech never becomes ready and the guard ends every check that
# needs a reader for longer than fifteen seconds - which is how the run at 52103481180 lost both the
# settings and the add-on checks: "speech engine: null; engines installed: 1".
#
# So set it explicitly, named by the package the image actually has, and read it back: a check that
# fails with a default set is then a real result about the app, not a device with no voice.
#
# Sourced by tools/emulator-settings-check.sh and tools/emulator-addon-check.sh. Every adb call goes
# through the runner's shim, so a dead emulator costs a bounded wait here too.
ensure_voice() {
	before=$(adb shell settings get secure tts_default_synth 2>/dev/null | tr -d '\r')
	engine=$(adb shell pm list packages 2>/dev/null | tr -d '\r' | sed 's/^package://' \
		| grep -iE 'tts|speech' | grep -viE 'nvidiator|talkback|accessibility' | sort | head -1)
	# Prefer the Google engine when the image has it: it is the one with voice data on these images.
	if adb shell pm list packages 2>/dev/null | tr -d '\r' | grep -qx 'package:com.google.android.tts'; then
		engine=com.google.android.tts
	fi
	if [ -z "$engine" ]; then
		echo "::error::no text-to-speech engine is installed on this emulator, so the reader will turn itself off fifteen seconds into the check. Nothing here is a result about the app."
		return 0
	fi
	adb shell settings put secure tts_default_synth "$engine" >/dev/null 2>&1
	after=$(adb shell settings get secure tts_default_synth 2>/dev/null | tr -d '\r')
	echo "Default speech engine: ${before:-null} -> ${after:-null} (asked for $engine)"
	if [ "$after" != "$engine" ]; then
		echo "::error::the default speech engine would not take: asked for $engine, the device still says ${after:-null}. The reader will turn itself off fifteen seconds in."
	fi
}
