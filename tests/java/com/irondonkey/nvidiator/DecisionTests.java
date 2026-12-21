// Tests for the decision logic behind three of the fixes: a speech engine that stops answering,
// an add-on script that never returns, and an add-on package that lands in the NVDA folder.
//
// These classes carry no Android types on purpose, so the rules can be run and checked on a
// plain JVM with no device and no emulator. Run them with tests/java/run.sh.
package com.irondonkey.nvidiator;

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
		System.out.println(fails + " failed");
		System.exit(fails == 0 ? 0 : 1);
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
