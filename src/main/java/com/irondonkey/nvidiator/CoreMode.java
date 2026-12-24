// Nvidiator Android: when the reader runs without its Python core, and when it stops.
// Part of Nvidiator Android, an unofficial port of NVDA to Android.
// Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
//
// Core mode is the reader working in plain Java: navigation, explore by touch and the bundled
// eSpeak voice, with the Python core out of the way. Two moments decide it, and both are here
// rather than in the service so the JVM tests hold them (tests/java).
//
// Entering: twelve seconds after the service connects, a core that has not answered puts the
// reader in core mode - except on a phone that is still locked, where the phone's own speech
// engine cannot start until the first unlock and waiting for it is not a fault.
//
// Leaving: the moment the core answers. That used to be conditional on the phone having been
// locked at start, which was right for the direct-boot case and wrong for the other one: a first
// start slow enough to pass the twelve-second check on an unlocked phone (a large update to
// unpack, a slow phone) put the reader in core mode and left it there for the whole session.
// The user then heard eSpeak instead of the voice they chose, add-on speech hooks and add-on
// events stayed off, and the NVDA menu put Recovery at the top, all until they restarted the
// reader by hand. A frozen core is the one thing that stays: the watchdog owns that, and
// Recovery reboots it.
package com.irondonkey.nvidiator;

final class CoreMode {
	private CoreMode() {}

	/** Whether the twelve-second check should put the reader into core mode. */
	static boolean enter(boolean pythonReady, boolean locked) {
		return !pythonReady && !locked;
	}

	/** Whether a reader already in core mode should leave it, now that the core answered. */
	static boolean leave(boolean coreMode, boolean pythonReady, boolean frozen) {
		return coreMode && pythonReady && !frozen;
	}
}
