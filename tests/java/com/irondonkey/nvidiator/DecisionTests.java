// Tests for the decision logic that can be checked without a phone.
//
// These classes carry no Android types on purpose, so the rules can be run on a plain JVM with no
// device and no emulator. Run them with tests/java/run.sh.
//
// Two kinds of test live here, and the difference matters when reading a failure:
//
// - Regression tests, for fixes that came from bugs: speechWatch (an engine that stops answering),
//   scriptGate (an add-on script that never returns) and inboxPolicy (an add-on package that lands
//   in the NVDA folder). Each of these fails on the code before its fix.
// - New-code tests, for rules that did not exist before they were written: gestureAvailability
//   (which gestures a phone can send), gestureGroups, gestureReset, keyMap and the menu check
//   inside it (grouping, per-command reset, conflicts, rebindable keys). These cannot fail on an
//   older tree, because the code they test is not there; they are not regression tests and should
//   not be read as evidence that something used to be broken.
package com.irondonkey.nvidiator;

import java.util.LinkedHashMap;
import java.util.Map;

public class DecisionTests {
	private static int fails;

	private static void check(String label, Object got, Object want) {
		boolean ok = got == null ? want == null : got.equals(want);
		if (!ok) fails++;
		System.out.println((ok ? "PASS " : "FAIL ") + label + ": " + got + (ok ? "" : "  wanted " + want));
	}

	public static void main(String[] args) {
		speechWatch();
		scriptGate();
		inboxPolicy();
		gestureAvailability();
		gestureGroups();
		gestureReset();
		keyMap();
		System.out.println(fails + " failed");
		System.exit(fails == 0 ? 0 : 1);
	}

	private static void gestureGroups() {
		// Every command has a home, and no command is in two: the Input gestures list walks the
		// groups, so a command with no group would simply not be listed.
		int total = 0;
		for (String g : GestureMap.GROUPS) {
			int n = GestureMap.commandsInGroup(g).size();
			// "addons" holds commands add-ons register at runtime, so it is empty in the static
			// list by design; every other group must have something in it.
			if (!"addons".equals(g)) check("group " + g + " is not empty", n > 0, true);
			total += n;
		}
		check("every command but none is grouped", total, GestureMap.COMMANDS.length - 1);
		java.util.Set<String> seen = new java.util.HashSet<>();
		int dupes = 0;
		for (String g : GestureMap.GROUPS)
			for (String c : GestureMap.commandsInGroup(g)) if (!seen.add(c)) dupes++;
		check("no command is in two groups", dupes, 0);
		check("none has no group", GestureMap.groupOf(GestureMap.NONE), null);
		check("the menu is under menus", GestureMap.groupOf("menu"), "menus");
	}

	private static void gestureReset() {
		GestureMap.apiLevel = 30;
		Map<String, String> ov = new LinkedHashMap<>();
		check("the menu starts with three gestures", GestureMap.gesturesFor("menu", ov).size(), 3);

		// A gesture moved away from the menu.
		GestureMap.assign(ov, "2fingerDoubleTap", "next");
		check("moving one leaves two", GestureMap.gesturesFor("menu", ov).size(), 2);
		check("and next gained it", GestureMap.gesturesFor("next", ov).contains("2fingerDoubleTap"), true);

		// Resetting the menu gives it back, without touching anything else.
		GestureMap.resetCommand(ov, "menu");
		check("resetting the menu restores its own gesture", GestureMap.gesturesFor("menu", ov).size(), 3);
		check("and next keeps its own", GestureMap.gesturesFor("next", ov).size(), 1);

		// The other direction: a gesture given to another command goes back when that is reset.
		GestureMap.assign(ov, "swipeDownRight", "next");
		check("next now has two", GestureMap.gesturesFor("next", ov).size(), 2);
		GestureMap.resetCommand(ov, "next");
		check("resetting next gives the menu its gesture back", GestureMap.gesturesFor("menu", ov).size(), 3);
		check("next is back to one", GestureMap.gesturesFor("next", ov).size(), 1);
		check("nothing is left over", ov.size(), 0);
	}

	private static void keyMap() {
		Map<String, String> def = new LinkedHashMap<>();
		def.put("NVDA+n", "menu");
		def.put("NVDA+s", "speechMode");
		Map<String, String> ov = new LinkedHashMap<>();

		check("a default key runs its command", KeyMap.resolve("NVDA+s", def.get("NVDA+s"), ov), "speechMode");

		// Rebind, and unbind.
		KeyMap.assign(ov, "NVDA+t", "title", def.get("NVDA+t"));
		check("a key with no default can be bound", KeyMap.resolve("NVDA+t", null, ov), "title");
		KeyMap.assign(ov, "NVDA+s", "none", def.get("NVDA+s"));
		check("unbinding a default key", KeyMap.resolve("NVDA+s", def.get("NVDA+s"), ov), null);
		check("and it no longer runs the command", KeyMap.keysRunning("speechMode", def, ov), java.util.Collections.emptyList());

		// Reset brings the default back and drops the change.
		KeyMap.resetCommand(ov, "speechMode", def);
		check("reset restores the key", KeyMap.resolve("NVDA+s", def.get("NVDA+s"), ov), "speechMode");
		check("reset drops the change", ov.containsKey("NVDA+s"), false);

		// Assigning the default value is not a change.
		KeyMap.assign(ov, "NVDA+n", "menu", "menu");
		check("assigning the default stores nothing", ov.containsKey("NVDA+n"), false);

		// The stored form round-trips, and junk is dropped rather than crashing.
		Map<String, String> back = KeyMap.parse(KeyMap.serialize(ov));
		check("round trip", back.get("NVDA+t"), "title");
		check("junk lines are ignored", KeyMap.parse("nonsense\nNVDA+x=none\n").size(), 1);
		check("a gesture that is not ours is ignored", KeyMap.parse("s=title").size(), 0);

		// The menu rule now looks at both ways in.
		Map<String, String> touch = new LinkedHashMap<>();
		Map<String, String> keys = new LinkedHashMap<>();
		Map<String, String> keyOv = new LinkedHashMap<>();
		check("menu reachable by touch", KeyMap.menuReachable(touch, keys, keyOv), true);
		GestureMap.assign(touch, "swipeDownRight", "next");
		GestureMap.assign(touch, "2fingerDoubleTap", "next");
		GestureMap.assign(touch, "3fingerTap", "next");
		check("no touch gesture left, no key either", KeyMap.menuReachable(touch, keys, keyOv), false);
		keys.put("NVDA+n", "menu");
		check("a key is a way in", KeyMap.menuReachable(touch, keys, keyOv), true);
		KeyMap.assign(keyOv, "NVDA+n", "none", "menu");
		check("and unbinding it is caught", KeyMap.menuReachable(touch, keys, keyOv), false);
	}

	private static void gestureAvailability() {
		// Android 11 (API 30) sends two-, three- and four-finger taps and three- and four-finger
		// swipes; the "double tap and hold" pair arrived in API 31. Below API 30 the only
		// gestures in the table that exist are the one-finger swipes and the two-finger "then"
		// swipes, so the menu hangs on swipeDownRight alone.
		GestureMap.apiLevel = 30;
		check("API 30 can send a two-finger double tap", GestureMap.available("2fingerDoubleTap"), true);
		check("API 30 cannot send a two-finger double tap and hold", GestureMap.available("2fingerDoubleTapHold"), false);
		check("API 30 can send a three-finger tap", GestureMap.available("3fingerTap"), true);

		GestureMap.apiLevel = 29;
		check("API 29 cannot send a two-finger double tap", GestureMap.available("2fingerDoubleTap"), false);
		check("API 29 cannot send a three-finger tap", GestureMap.available("3fingerTap"), false);
		check("API 29 can still send swipe down then right", GestureMap.available("swipeDownRight"), true);
		check("API 29 can still send a two-finger swipe", GestureMap.available("swipeUpDown"), true);

		// The bug: on Android 10 moving swipeDownRight away left no menu at all, because the two
		// gestures that cannot fire there were still counted as ways into the menu.
		Map<String, String> moved = new LinkedHashMap<>();
		GestureMap.assign(moved, "swipeDownRight", "next");
		GestureMap.apiLevel = 30;
		check("API 30 keeps two menu gestures", GestureMap.leavesNoMenu(moved), false);
		GestureMap.apiLevel = 29;
		check("API 29 is left with no menu at all", GestureMap.leavesNoMenu(moved), true);

		// And a gesture the phone cannot send is not offered as a way to keep the menu.
		GestureMap.apiLevel = 29;
		check("API 29 menu gestures", GestureMap.gesturesFor("menu", new LinkedHashMap<>()),
				java.util.Collections.singletonList("swipeDownRight"));
		GestureMap.apiLevel = 30;
		check("API 30 menu gestures", GestureMap.gesturesFor("menu", new LinkedHashMap<>()).size(), 3);

		GestureMap.apiLevel = 31;
		check("API 31 can send double tap and hold", GestureMap.available("3fingerDoubleTapHold"), true);
		GestureMap.apiLevel = 30;
	}

	private static void speechWatch() {
		// One bad utterance is not a dead engine.
		SpeechWatch w = new SpeechWatch();
		check("one failure says nothing", w.failure(1000), SpeechWatch.Action.NONE);
		// Two inside the window is.
		check("second failure restarts", w.failure(2000), SpeechWatch.Action.RESTART);
		// A restart that has just happened is not repeated.
		check("no restart storm", w.failure(3000), SpeechWatch.Action.NONE);
		check("still no restart inside the cooldown", w.failure(50_000), SpeechWatch.Action.NONE);
		// Once the cooldown has passed, another dead engine is worth another try.
		check("restart again after the cooldown", w.failure(62_000), SpeechWatch.Action.RESTART);

		// Failures spread out beyond the window are separate problems, not one dead engine.
		SpeechWatch spread = new SpeechWatch();
		check("old failure says nothing", spread.failure(0), SpeechWatch.Action.NONE);
		check("a failure long after it says nothing", spread.failure(120_000), SpeechWatch.Action.NONE);

		// A healthy engine forgets the past.
		SpeechWatch healed = new SpeechWatch();
		healed.failure(0);
		healed.healthy();
		check("healthy resets the count", healed.failures(), 0);
		check("after recovering, one failure says nothing", healed.failure(1000), SpeechWatch.Action.NONE);

		// Giving up is announced once and never again.
		SpeechWatch gone = new SpeechWatch();
		check("give up tells the user", gone.gaveUp(), SpeechWatch.Action.GIVE_UP);
		check("give up is not repeated", gone.gaveUp(), SpeechWatch.Action.NONE);
		// ...until the engine works again, so a later failure can still be reported.
		gone.healthy();
		check("a later failure can be reported", gone.gaveUp(), SpeechWatch.Action.GIVE_UP);
	}

	private static void scriptGate() {
		ScriptGate g = new ScriptGate();
		check("first dispatch runs", g.begin(), ScriptGate.Dispatch.RUN);
		check("running while the script runs", g.isRunning(), true);
		g.finished();
		check("not running after it returns", g.isRunning(), false);
		check("the next dispatch runs", g.begin(), ScriptGate.Dispatch.RUN);
		g.finished();

		// A script that never returns must stop being dispatched, not queue up behind itself.
		ScriptGate stuck = new ScriptGate();
		check("dispatch runs", stuck.begin(), ScriptGate.Dispatch.RUN);
		stuck.timedOut();
		check("marked stuck", stuck.isStuck(), true);
		check("a gesture while stuck does not dispatch", stuck.begin(), ScriptGate.Dispatch.SKIP_STUCK);
		check("and again", stuck.begin(), ScriptGate.Dispatch.SKIP_STUCK);
		// When the stuck script finally returns, the add-on gets another chance.
		stuck.finished();
		check("no longer stuck", stuck.isStuck(), false);
		check("dispatch runs again after recovery", stuck.begin(), ScriptGate.Dispatch.RUN);
	}

	private static void inboxPolicy() {
		check("same version is not asked again", InboxPolicy.decide("1.2", "1.2"), InboxPolicy.Decision.ALREADY_INSTALLED);
		check("newer package is asked about", InboxPolicy.decide("1.3", "1.2"), InboxPolicy.Decision.ASK);
		check("older package is asked about", InboxPolicy.decide("1.1", "1.2"), InboxPolicy.Decision.ASK);
		check("not installed is asked about", InboxPolicy.decide("1.2", null), InboxPolicy.Decision.ASK);
		check("unknown installed version is asked about", InboxPolicy.decide("1.2", ""), InboxPolicy.Decision.ASK);
		check("package with no version is asked about", InboxPolicy.decide("", "1.2"), InboxPolicy.Decision.ASK);
		check("nothing known is asked about", InboxPolicy.decide(null, null), InboxPolicy.Decision.ASK);
	}
}
