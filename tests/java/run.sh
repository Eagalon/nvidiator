#!/bin/sh
# Runs the JVM tests for the pure decision classes (SpeechWatch, ScriptGate, InboxPolicy, GestureMap,
# KeyMap, BrailleKeyboard, RestartGesture, DirectBootVoice).
#
# These carry no Android types, so they need no device, no emulator and no Android SDK: just a
# Java runtime. Compilation goes through tests/java/Compile.java, which drives the JDK's own
# compiler, because some machines here have a JRE without javac on PATH.
#
#   tests/java/run.sh
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
SRC="$ROOT/src/main/java/com/irondonkey/nvidiator"
OUT=$(mktemp -d)
trap 'rm -rf "$OUT"' EXIT

java "$HERE/Compile.java" "$OUT" \
	"$SRC/GestureMap.java" \
	"$SRC/KeyMap.java" \
	"$SRC/SpeechWatch.java" \
	"$SRC/SpeechNet.java" \
	"$SRC/ReaderGuard.java" \
	"$SRC/ScriptGate.java" \
	"$SRC/RestartGesture.java" \
	"$SRC/DirectBootVoice.java" \
	"$SRC/InboxPolicy.java" \
	"$SRC/BrailleKeyboard.java" \
	"$SRC/BrailleCells.java" \
	"$SRC/BrailleLayout.java" \
	"$SRC/ShutdownPolicy.java" \
	"$SRC/SleepList.java" \
	"$SRC/VoiceFallback.java" \
	"$SRC/TickWord.java" \
	"$SRC/CellPosition.java" \
	"$SRC/HistoryTrim.java" \
	"$SRC/Rotor.java" \
	"$SRC/PendingSpeech.java" \
	"$SRC/CoreMode.java" \
	"$SRC/StartupSpeech.java" \
	"$SRC/NotificationSpeech.java" \
	"$SRC/ReportText.java" \
	"$SRC/FlowLogic.java" \
	"$SRC/SayAllLimit.java" \
	"$SRC/Fingers.java" \
	"$SRC/StopLogic.java" \
	"$SRC/WebRole.java" \
	"$SRC/ReaderSwitch.java" \
	"$SRC/AboutLinks.java" \
	"$SRC/UpdateAnswer.java" \
	"$SRC/SpinnerChoice.java" \
	"$SRC/LaunchGate.java" \
	"$SRC/ReportAttachments.java" \
	"$SRC/ReportEdits.java" \
	"$SRC/ReportUploads.java" \
	"$HERE/com/irondonkey/nvidiator/DecisionTests.java"

java -cp "$OUT" com.irondonkey.nvidiator.DecisionTests
