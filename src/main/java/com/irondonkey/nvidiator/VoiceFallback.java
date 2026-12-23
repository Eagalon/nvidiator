// Nvidiator Android: what happens to the user's chosen voice when the engine dies.
// Part of Nvidiator Android, an unofficial port of NVDA to Android.
// Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
//
// The chosen engine used to be thrown away for good the first time it failed: the preference was
// cleared and the reader moved to another voice without saying so, so the user's choice was gone
// at the next start as well. The rule now is: the preference is kept, this session uses the
// phone's own engine, and the user is told once. No Android types here, so the rule can be
// tested on a plain JVM (tests/java).
package com.irondonkey.nvidiator;

final class VoiceFallback {
	private String preferred = "";
	private boolean usingFallback;
	private boolean toldUser;

	/** The engine the user chose, as read from the preferences at start. Never cleared here. */
	synchronized void chose(String engine) {
		preferred = engine == null ? "" : engine;
	}

	synchronized String preferred() {
		return preferred;
	}

	/** True while this session speaks with the phone's engine because the chosen one died. */
	synchronized boolean usingFallback() {
		return usingFallback;
	}

	/** The chosen engine died. Returns true the first time only, which is when the user should
	 *  hear one phrase about the voice change. */
	synchronized boolean fellBack() {
		if (preferred.isEmpty()) return false;
		usingFallback = true;
		if (toldUser) return false;
		toldUser = true;
		return true;
	}

	/** The engine answered. The preference still stands, so a later start tries it again. */
	synchronized void healthy() {
		usingFallback = false;
	}
}
