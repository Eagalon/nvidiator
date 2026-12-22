// Nvidiator Android: which voice speaks before the first unlock, and when a voice is ruled out.
// Part of Nvidiator Android, an unofficial port of NVDA to Android.
// Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
//
// Deliberately free of Android types so the rules can be tested on a plain JVM
// (tests/java). NvidiatorService owns the two voices; this owns the judgement about them.
//
// Before the first unlock the phone's own engine cannot start, because its data is still
// encrypted, while the bundled eSpeak voice can: its library ships in the APK and its data is
// unpacked into device-protected storage. The reader is meant to be talking at the boot screen,
// so every phrase has to be routed while the phone's engine is still coming up. Two rules
// follow, and each one was a bug of its own before it was written down.
//
// 1. Nothing is sent to the phone's engine before its init callback has answered. A phrase sent
//    before that comes back ERROR, because that is what TextToSpeech.speak answers until the
//    engine is initialized, and the old code read that as "this engine is dead" on the very
//    first phrase the reader ever spoke. Phrases that arrive while the engine starts are held
//    here and handed back in order the moment it answers.
// 2. The bundled voice is only ruled out by a failure that the Python core could have answered.
//    Before the unlock the core may not have started, so importing the module that drives eSpeak
//    fails for a reason that has nothing to do with the voice; treating that as a verdict left
//    the reader with no voice at all for the rest of the session, including after the unlock.
package com.irondonkey.nvidiator;

import java.util.ArrayList;
import java.util.List;

final class DirectBootVoice {
	/** Where a phrase should go. */
	enum Voice {
		/** Speak it on the phone's own engine. */
		PHONE,
		/** Speak it with the bundled eSpeak voice. */
		ESPEAK,
		/** Held until the phone's engine answers; the caller must have started it. */
		HOLD,
	}

	private boolean phoneReady;
	private boolean phoneDead;
	private final List<String> held = new ArrayList<>();

	/** A phrase arrives. HOLD means it is queued and the caller must make sure the phone's
	 *  engine is starting. */
	synchronized Voice phrase(String text) {
		if (phoneReady) return Voice.PHONE;
		if (phoneDead) return Voice.ESPEAK;
		held.add(text);
		return Voice.HOLD;
	}

	/** The phone's engine answered its init callback: where its held phrases go now. */
	synchronized Voice phoneInit(boolean ok) {
		phoneReady = ok;
		phoneDead = !ok;
		return ok ? Voice.PHONE : Voice.ESPEAK;
	}

	/** The phone's engine refused a phrase after it had answered its init callback. That is a
	 *  dead engine, not a bad phrase: nothing more is sent to it until the full reader returns. */
	synchronized void phoneRefused() {
		phoneReady = false;
		phoneDead = true;
	}

	/** The phrases held while the engine was starting, in the order they arrived. */
	synchronized List<String> takeHeld() {
		List<String> out = new ArrayList<>(held);
		held.clear();
		return out;
	}

	/** True when a bundled-voice failure is a verdict on the voice rather than on the core being
	 *  up yet. A failure with no core is retried on the next phrase. */
	static boolean bundledVoiceRuledOut(boolean coreUp) {
		return coreUp;
	}

	/** The full reader has its own voice again: nothing here is worth keeping. */
	synchronized void reset() {
		phoneReady = false;
		phoneDead = false;
		held.clear();
	}

	/** For the log and the tests. */
	synchronized boolean phoneReady() {
		return phoneReady;
	}
}
