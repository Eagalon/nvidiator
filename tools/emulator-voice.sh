#!/bin/sh
# Gives the emulator a default speech engine before a check turns the reader on.
#
# Why: the app has a safety net that takes the reader off when it has no voice at all
# (NvidiatorService, speechNetCheck; the judgement is in SpeechNet). That is right on a phone. On the
# emulator the google_apis image ships an engine but leaves tts_default_synth unset, so speech never
# becomes ready and the guard ends every check that needs a reader for longer than a minute - which
# is how the run at 52103481180 lost both the settings and the add-on checks: "speech engine: null;
# engines installed: 1".
#
# So set it explicitly, named by the package the image actually has, and read it back: a check that
# fails with a default set is then a real result about the app, not a device with no voice.
#
# Sourced by tools/emulator-settings-check.sh and tools/emulator-addon-check.sh. Every adb call goes
# through the runner's shim, so a dead emulator costs a bounded wait here too.
#
# Every variable this sets is prefixed voice_. These helpers run in the caller's shell, so a plain
# name here is a name taken from the check that sourced it: "before" in this file silently replaced
# the settings check's saved-language variable on 28 December 2026, and the check then reported that
# choosing a language row had overwritten the language when it had overwritten nothing but a
# variable. A helper that sets unprefixed names is a bug in the harness, not in the app.
ensure_voice() {
	voice_before=$(adb shell settings get secure tts_default_synth 2>/dev/null | tr -d '\r')
	voice_engine=$(adb shell pm list packages 2>/dev/null | tr -d '\r' | sed 's/^package://' \
		| grep -iE 'tts|speech' | grep -viE 'nvidiator|talkback|accessibility' | sort | head -1)
	# Prefer the Google engine when the image has it: it is the one with voice data on these images.
	if adb shell pm list packages 2>/dev/null | tr -d '\r' | grep -qx 'package:com.google.android.tts'; then
		voice_engine=com.google.android.tts
	fi
	if [ -z "$voice_engine" ]; then
		echo "::error::no text-to-speech engine is installed on this emulator, so the reader will turn itself off fifteen seconds into the check. Nothing here is a result about the app."
		return 0
	fi
	adb shell settings put secure tts_default_synth "$voice_engine" >/dev/null 2>&1
	voice_after=$(adb shell settings get secure tts_default_synth 2>/dev/null | tr -d '\r')
	echo "Default speech engine: ${voice_before:-unset} -> ${voice_after:-unset} (asked for $voice_engine)"
	if [ "$voice_after" != "$voice_engine" ]; then
		echo "::error::the default speech engine would not take: asked for $voice_engine, the device still says ${voice_after:-unset}. The reader will turn itself off fifteen seconds in."
	fi
}

# Waits until the app says speech is possible, and says so in the app's own terms when it never is.
#
# The app has a safety net that takes its accessibility service off when it has no voice at all: an
# engine that answers "I cannot start" is a verdict at fifteen seconds, and an engine that never
# answers at all gets a minute (NvidiatorService, speechNetCheck; SpeechNet holds the judgement).
# That is right on a phone and it is what a cold emulator engine used to do: the service binds, the
# engine takes longer than the net allows, the net fires, the platform setting is cleared, and every
# dump afterwards says "the service is not connected". On 28 December that cost the add-on check a
# run: it asked for the add-on's panel two seconds before the net fired, the panel answered
# {"ok": false} because the reader was already going away, and the check reported it as the app
# refusing to open a panel it had opened an hour earlier.
#
# $1 = seconds to wait. Non-zero when speech never became ready.
voice_wait_for_speech() {
	voice_limit=${1:-12}
	voice_i=0
	while [ "$voice_i" -lt "$voice_limit" ]; do
		if adb logcat -d -s Nvidiator | grep -q "SPEECH-READY"; then
			echo "Speech ready: the app's engine started, so its guard cannot fire."
			return 0
		fi
		if adb logcat -d | grep -qE 'No speech after [0-9]+ s, turning off|The speech engine cannot start, turning off'; then
			echo "::error::speech never became ready: the app's own safety net fired. The app is doing what it promises on a device with no usable voice; this is not a dead service and not a panel that refused to open."
			return 1
		fi
		voice_i=$((voice_i + 1))
		sleep 1
	done
	echo "::error::speech never became ready within ${voice_limit}s: the app never logged SPEECH-READY, so nothing here is a result about the app."
	return 1
}
