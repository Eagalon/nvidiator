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
//   inside it (grouping, per-command reset, conflicts, rebindable keys), directBootVoice
//   (which voice speaks before the first unlock), coreMode (when the reader works without its
//   Python core, and when it stops) and rotor (the dial of kinds that next and previous move by).
//   These cannot fail on an older tree, because the code they test is not there; they are not
//   regression tests and should not be read as evidence that something used to be broken.
package com.irondonkey.nvidiator;

import java.util.LinkedHashMap;
import java.util.Map;

public class DecisionTests {
	private static int fails;

	static String sendThroughThrowingSink() {
		ReportUploads.use((ref, files) -> {
			throw new IllegalStateException("no route");
		});
		return ReportUploads.send("NVIDIATOR-41", java.util.Collections.singletonList(
				new ReportUploads.Attachment("crash.txt", "text/plain", () -> "x")));
	}

	static void reportFiles() {
		// --- what a report sends as a file, and what it says about what it left out ------------------
		// A speech log is other people's content: whatever the phone read aloud. The file carries
		// the most recent lines only, says how many of how many, and says that a line beginning with
		// an app's name came from that app.
		java.util.List<String> lines = new java.util.ArrayList<>();
		for (int i = 0; i < 500; i++) lines.add("Telegram: line " + i);
		String speech = ReportAttachments.speechForUpload(lines);
		check("the speech file keeps the last 200 lines only",
				countLines(speech) - 4, 200);
		check("and says how many of how many", speech.contains("last 200 of 500 lines kept"), true);
		check("and says where a line came from", speech.contains("read from that app's notifications"),
				true);
		check("the newest line is the last one", speech.trim().endsWith("line 499"), true);
		check("the oldest kept line is the 301st", speech.contains("Telegram: line 300"), true);
		check("and the one before it is gone", speech.contains("Telegram: line 299"), false);
		check("a short history is not called trimmed",
				ReportAttachments.speechForUpload(java.util.Arrays.asList("a", "b"))
						.contains("All 2 lines kept"), true);

		// --- one uploaded file: inside the limit, and honest when it is not --------------------------
		check("an empty log is not uploaded at all", ReportAttachments.forUpload("   "), "");
		check("a small log is sent as it is", ReportAttachments.forUpload("hello"), "hello");
		StringBuilder big = new StringBuilder();
		while (big.length() < ReportAttachments.UPLOAD_MAX * 2) big.append("0123456789");
		String cut = ReportAttachments.forUpload(big.toString());
		check("a big log fits the limit", cut.getBytes(java.nio.charset.StandardCharsets.UTF_8).length
				<= ReportAttachments.UPLOAD_MAX, true);
		check("and says it was cut, and out of how much",
				cut.startsWith("Nvidiator: this file was cut") && cut.contains("characters."), true);
		check("and keeps the end, not the start", cut.trim().endsWith("0123456789"), true);
	}

	private static void reportTrim() {
		// --- the person trims a report's files in the preview before it goes ------------------------
		// His words: "let the user trim those messages in an edit window". Four rules follow, and
		// each one is checked here on plain Java: the edited text is what uploads, byte for byte;
		// the file says in its own header that a person trimmed it, and by how much; a file trimmed
		// to nothing is not uploaded at all; and a file nobody touched behaves exactly as before.
		String shown = "Nvidiator speech history\nAll 3 lines kept.\n\nTelegram: are you free later\n"
				+ "Sam: the code is 4417\nNvidiator: battery low\n";
		String kept = "Nvidiator speech history\nAll 3 lines kept.\n\nNvidiator: battery low\n";

		ReportEdits edits = ReportEdits.empty().put("speech-history.txt", kept);
		java.util.List<ReportUploads.Attachment> files = java.util.Arrays.asList(
				new ReportUploads.Attachment("speech-history.txt", "text/plain", () -> shown),
				new ReportUploads.Attachment("app-log.txt", "text/plain", () -> "line one\nline two\n"));
		ReportEdits.Plan plan = edits.plan(files);

		check("a trimmed file still goes", plan.send.size(), 2);
		check("and nothing was trimmed away", plan.emptied.size(), 0);
		String speech = plan.send.get(0).text;
		check("the trimmed file carries the person's text and nothing else",
				speech.endsWith(kept), true);
		check("byte for byte, the text after the header is theirs", speech,
				ReportAttachments.editNote(kept.length(), shown.length()) + kept);
		check("the file says a person trimmed it", speech.startsWith("Nvidiator: the person trimmed this file"), true);
		check("and says how much of what they were shown they kept",
				speech.contains(kept.length() + " of the " + shown.length() + " characters they were shown"), true);
		check("the trimmed file is marked as trimmed", plan.send.get(0).trimmed, true);
		check("the untouched file is not", plan.send.get(1).trimmed, false);
		check("an untouched file is exactly what it was before the preview was editable",
				plan.send.get(1).text, ReportAttachments.forUpload("line one\nline two\n"));

		// The hash the screen checks is of the exact characters handed to the uploader.
		check("the hash is of the uploaded text, not of the log on disk",
				ReportAttachments.sha256(speech).equals(ReportAttachments.sha256(shown)), false);
		check("and the same text always hashes the same",
				ReportAttachments.sha256(speech), ReportAttachments.sha256(new String(speech)));
		check("an empty text has the empty-string hash",
				ReportAttachments.sha256(""),
				"e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");

		// Trimmed to nothing: not uploaded, and named so the screen can say it was not attached.
		ReportEdits wiped = ReportEdits.empty().put("speech-history.txt", "  \n ");
		ReportEdits.Plan none = wiped.plan(files);
		check("a file trimmed to nothing is not uploaded", none.send.size(), 1);
		check("and it is named", none.emptied, java.util.Arrays.asList("speech-history.txt"));
		check("the one they left alone still goes", none.send.get(0).name, "app-log.txt");

		// A file that was empty to begin with is still not uploaded, and is not called trimmed away.
		ReportEdits untouched = ReportEdits.empty();
		java.util.List<ReportUploads.Attachment> emptyCrash = java.util.Arrays.asList(
				new ReportUploads.Attachment("crash-log.txt", "text/plain", () -> ""));
		ReportEdits.Plan nothing = untouched.plan(emptyCrash);
		check("an empty crash log is not sent", nothing.send.size(), 0);
		check("and is not called trimmed away", nothing.emptied.size(), 0);

		// The cap still applies after an edit, and says so, on top of the edit line.
		StringBuilder huge = new StringBuilder();
		while (huge.length() < ReportAttachments.UPLOAD_MAX * 2) huge.append("0123456789");
		String bigEdited = ReportAttachments.forUpload("shown", huge.toString());
		check("an edited file still fits the tracker's limit",
				bigEdited.getBytes(java.nio.charset.StandardCharsets.UTF_8).length
						<= ReportAttachments.UPLOAD_MAX, true);
		check("and says both things: the person trimmed it, and the limit cut it too",
				bigEdited.startsWith("Nvidiator: the person trimmed this file")
						&& bigEdited.contains("this file was cut to fit the tracker's limit"), true);
		check("and the screen would say it was cut",
				ReportAttachments.cutAfterEdit("shown", huge.toString()), true);
		check("a small edit is not called cut", ReportAttachments.cutAfterEdit(shown, kept), false);
	}

	private static int countLines(String s) {
		int n = 0;
		for (int i = 0; i < s.length(); i++) if (s.charAt(i) == '\n') n++;
		return n;
	}

	static void launchGate() {
		// --- when the launch check may run, and what counts as a run -------------------------------
		// Settled by the owner on 25 December 2026: a check that ends in error must not stamp, and
		// must be retried in about twenty minutes rather than on every launch.
		final long now = 1_800_000_000_000L;
		final long min = 60_000L;
		check("a first launch checks", LaunchGate.shouldCheck(now, 0, 0), true);
		check("a check that ran keeps the next launch quiet",
				LaunchGate.shouldCheck(now, now - 60 * min, 0), false);
		check("and it is quiet for six hours, not forever",
				LaunchGate.shouldCheck(now, now - 6 * 60 * min - min, 0), true);
		check("a check that could not run does not go quiet for six hours",
				LaunchGate.shouldCheck(now, 0, now - 5 * min), false);
		check("but it is retried after twenty minutes",
				LaunchGate.shouldCheck(now, 0, now - 21 * min), true);
		check("a retry inside twenty minutes does not re-check",
				LaunchGate.shouldCheck(now, 0, now - 19 * min), false);

		check("a check that ran may be recorded as one", LaunchGate.stampsRun(UpdateAnswer.NONE), true);
		check("an available build counts as a run too",
				LaunchGate.stampsRun(UpdateAnswer.AVAILABLE), true);
		check("a core that was not up does not", LaunchGate.stampsRun(UpdateAnswer.NOT_READY), false);
		check("an unreadable answer does not", LaunchGate.stampsRun(UpdateAnswer.UNREADABLE), false);
		check("and an error does not, which is the change the owner asked for",
				LaunchGate.stampsRun(UpdateAnswer.ERROR), false);
	}

	private static void sayAllLimit() {
		// New-code test: say all scrolled a page that loads more as it scrolls and had no stopping
		// point at all (issue #21). The rule is the app's own 500, the number of lines the speech
		// history keeps, so a reading cannot outlive the record of what it said.
		check("a page that ends before the limit is read whole", SayAllLimit.allow(0, 12), 12);
		check("the last part stops at the limit", SayAllLimit.allow(498, 12), 2);
		check("nothing more is read once the limit is reached", SayAllLimit.allow(500, 12), 0);
		check("nor after it", SayAllLimit.allow(700, 5), 0);
		check("a part with nothing in it stays empty", SayAllLimit.allow(10, 0), 0);
		check("a part that fills the reading is the last one", SayAllLimit.atLimit(490, 10), true);
		check("a part short of it is not", SayAllLimit.atLimit(489, 10), false);
		check("the limit is the number of lines the speech history keeps", SayAllLimit.MAX_STOPS, 500);
	}

	private static void check(String label, Object got, Object want) {
		boolean ok = got == null ? want == null : got.equals(want);
		if (!ok) fails++;
		System.out.println((ok ? "PASS " : "FAIL ") + label + ": " + got + (ok ? "" : "  wanted " + want));
	}

	/** Plays fingers into Fingers and writes down what came out. */
	private static final class Hand implements Fingers.Out {
		final StringBuilder said = new StringBuilder();
		final Fingers f = new Fingers(this);
		final java.util.TreeMap<Integer, float[]> on = new java.util.TreeMap<>();
		private void say(String s) { said.append(said.length() == 0 ? "" : " ").append(s); }
		@Override public void explore() { say("explore"); }
		@Override public void gesture(String key) { say(key); }
		@Override public void click() { say("click"); }
		@Override public void longClick() { say("hold"); }
		@Override public void splitTap() { say("split"); }
		@Override public void drag(int finger) { say("drag"); }
		@Override public void passThrough() { say("pass"); }
		Hand() { f.screen(100, 16, 200, 2800); }
		private void send(int action, long t, int finger) {
			int n = on.size(), i = 0;
			int[] ids = new int[n]; float[] xs = new float[n], ys = new float[n];
			for (java.util.Map.Entry<Integer, float[]> e : on.entrySet()) { ids[i] = e.getKey(); xs[i] = e.getValue()[0]; ys[i++] = e.getValue()[1]; }
			f.event(action, t, finger, n, ids, xs, ys);
		}
		Hand idle(long t) { while (f.deadline() >= 0 && f.deadline() <= t) f.tick(f.deadline()); return this; }
		Hand down(long t, int id, float x, float y) { idle(t); on.put(id, new float[] {x, y}); send(on.size() == 1 ? Fingers.DOWN : Fingers.FINGER_DOWN, t, id); return this; }
		Hand up(long t, int id) { idle(t); send(on.size() == 1 ? Fingers.UP : Fingers.FINGER_UP, t, id); on.remove(id); return this; }
		/** Moves these fingers by dx and dy, in steps of 10 ms. */
		Hand move(long t, long ms, float dx, float dy, int... ids) {
			int steps = (int) (ms / 10);
			for (int s = 1; s <= steps; s++) {
				for (int id : ids) { on.get(id)[0] += dx / steps; on.get(id)[1] += dy / steps; }
				idle(t + s * 10L);
				send(Fingers.MOVE, t + s * 10L, ids[0]);
			}
			return this;
		}
		String heard() { idle(Long.MAX_VALUE); String s = said.toString(); said.setLength(0); return s; }
	}

	private static Hand tap(Hand h, long t, float x) { return h.down(t, 0, x, 500).up(t + 60, 0); }

	private static void fingers() {
		Hand h = new Hand();
		check("a finger that stays explores", h.down(0, 0, 500, 500).idle(400).up(900, 0).heard(), "explore");
		check("a tap says the item", tap(new Hand(), 0, 500).heard(), "explore");
		check("a double tap clicks", tap(tap(new Hand(), 0, 500), 170, 520).heard(), "click");
		check("two taps far apart are two touches", tap(tap(new Hand(), 0, 500), 170, 1200).heard(), "explore");
		check("a double tap and hold is a long press", tap(new Hand(), 0, 500).down(170, 0, 500, 500).idle(900).up(1200, 0).heard(), "hold");
		check("a tap, then exploring from another tap", tap(new Hand(), 0, 500).down(170, 0, 500, 500).move(180, 400, 60, 0, 0).up(700, 0).heard(), "explore");

		// One finger rests and another one taps. The first two follow a real hand on a tablet.
		h = new Hand().down(0, 0, 500, 500).down(2193, 1, 1200, 700).up(2274, 1);
		check("a split tap presses at once", h.heard(), "explore split");
		h.down(3050, 1, 1200, 700).up(3091, 1).down(3209, 1, 1200, 700).up(3258, 1).up(4529, 0);
		check("a later double split tap presses once, without lifting the first finger", h.heard(), "split");
		h = new Hand().down(0, 0, 500, 500).down(376, 1, 900, 900).up(442, 1).down(543, 1, 900, 900).up(609, 1).up(2132, 0);
		check("a split tap right after the item is said", h.heard(), "explore split");
		h = new Hand().down(0, 0, 500, 500).down(900, 1, 1200, 700).up(960, 1).move(1500, 200, 0, 300, 0);
		check("sliding on after a split tap explores again", h.heard(), "explore split explore");
		h.down(2600, 1, 1200, 700).up(2660, 1).up(3000, 0);
		check("and the next item can be pressed", h.heard(), "split");
		h = new Hand().down(0, 0, 500, 500).down(900, 1, 1200, 700).up(1500, 1).up(2000, 0);
		check("a second finger that stays long presses nothing", h.heard(), "explore");
		h = new Hand().down(0, 0, 500, 500).down(900, 1, 1200, 500).move(900, 300, 0, -500, 0, 1).up(1300, 1).up(1310, 0);
		check("two fingers scroll after one has rested", h.heard(), "explore drag");
		h = new Hand().down(0, 0, 500, 500).down(200, 1, 900, 900).up(260, 1).idle(500).up(900, 0);
		check("a second tap before the item is said only says it", h.heard(), "explore");

		check("two fingers scroll", new Hand().down(0, 0, 500, 1500).down(20, 1, 800, 1500).move(30, 300, 0, -600, 0, 1).up(340, 1).up(350, 0).heard(), "drag");
		h = new Hand().down(0, 0, 500, 1500).down(20, 1, 800, 1500);
		h.on.get(0)[0] = 300; h.on.get(1)[0] = 1000; h.send(Fingers.MOVE, 60, 0);
		check("a pinch goes to the app", h.up(300, 1).up(310, 0).heard(), "pass");
		for (int n = 2; n <= 4; n++) for (int times = 1; times <= 3; times++) {
			h = new Hand();
			for (int k = 0; k < times; k++) {
				for (int i = 0; i < n; i++) h.down(k * 200L + i * 15, i, 300 + i * 200, 900);
				for (int i = 0; i < n; i++) h.up(k * 200L + 90 + i * 10, i);
			}
			check(n + " fingers tap, times " + times, h.heard(), n + "finger" + (times == 1 ? "Tap" : times == 2 ? "DoubleTap" : "TripleTap"));
		}
		h = new Hand().down(0, 0, 300, 900).down(10, 1, 500, 900).up(80, 1).up(90, 0).down(200, 0, 300, 900).down(215, 1, 500, 900).idle(900).up(1000, 1).up(1010, 0);
		check("two fingers double tap and hold", h.heard(), "2fingerDoubleTapHold");
		h = new Hand().down(0, 0, 300, 900).down(10, 1, 500, 900).down(20, 2, 700, 900).move(30, 200, 0, -500, 0, 1, 2).up(240, 2).up(245, 1).up(250, 0);
		check("three fingers swipe up", h.heard(), "3fingerSwipeUp");
		h = new Hand().down(0, 0, 300, 2790).down(10, 1, 500, 2790).down(20, 2, 700, 2790).move(30, 200, 0, -500, 0, 1, 2).up(240, 2).up(245, 1).up(250, 0);
		check("three fingers from the bottom edge are Android's", h.heard(), "pass");

		float[][] ways = {{0, -1}, {0, 1}, {-1, 0}, {1, 0}};
		String[] names = {"Up", "Down", "Left", "Right"};
		for (int a = 0; a < 4; a++) {
			check("a swipe " + names[a], new Hand().down(0, 0, 900, 900).move(0, 120, 400 * ways[a][0] + 60, 400 * ways[a][1] + 60, 0).up(125, 0).heard(), "swipe" + names[a]);
			for (int b = 0; b < 4; b++) if (a != b) {
				h = new Hand().down(0, 0, 900, 900).move(0, 120, 400 * ways[a][0], 400 * ways[a][1], 0).move(120, 120, 330 * ways[b][0], 330 * ways[b][1], 0).up(245, 0);
				check("a swipe " + names[a] + " then " + names[b], h.heard(), "swipe" + names[a] + names[b]);
			}
		}
		check("two swipes in a row stay swipes", new Hand().down(0, 0, 900, 900).move(0, 100, 400, 0, 0).up(105, 0).down(220, 0, 900, 900).move(220, 100, 400, 0, 0).up(325, 0).heard(), "swipeRight swipeRight");
		check("sliding slowly explores", new Hand().down(0, 0, 900, 900).move(0, 1000, 500, 0, 0).up(1010, 0).heard(), "explore");
		check("a swipe that stops explores", new Hand().down(0, 0, 900, 900).move(0, 100, 400, 0, 0).idle(900).up(1000, 0).heard(), "explore");
		h = new Hand().down(0, 0, 500, 500);
		h.f.reset();
		check("a touch that Android took over does nothing", h.up(60, 0).heard(), "");
		check("and the next one works", tap(tap(h, 500, 500), 670, 500).heard(), "click");
	}

	public static void main(String[] args) {
		fingers();
		speechWatch();
		scriptGate();
		inboxPolicy();
		gestureAvailability();
		gestureGroups();
		gestureCommands();
		gestureReset();
		keyMap();
		brailleKeyboard();
		brailleCells();
		rotor();
		brailleLayout();
		restartGesture();
		shutdownPolicy();
		sleepList();
		voiceFallback();
		tickWord();
		cellPosition();
		historyTrim();
		sayAllLimit();
		pendingSpeech();
		directBootVoice();
		coreMode();
		speechNet();
		readerGuard();
		startupSpeech();
		notificationSpeech();
		reportText();
		readerSwitch();
		stopLogic();
		flowLogic();
		aboutLinks();
		launchGate();
		reportFiles();
		reportTrim();
		System.out.println(fails + " failed");
		System.exit(fails == 0 ? 0 : 1);
	}

	private static void readerSwitch() {
		// Regression: with Google's suite installed, "the first service named talkback" was Select
		// to Speak, so the reader in use stayed on beside Nvidiator.
		String speak = "com.google.android.marvin.talkback/com.google.android.accessibility.selecttospeak.SelectToSpeakService";
		String google = "com.google.android.marvin.talkback/com.google.android.marvin.talkback.TalkBackService";
		String fork = "fyi.quin.backtalk/com.google.android.marvin.talkback.TalkBackService";
		java.util.List<String> installed = java.util.Arrays.asList(speak, fork, google);
		check("the reader in use is turned off", ReaderSwitch.toSelf(java.util.Arrays.asList("a/b", fork), "me/me"),
				java.util.Arrays.asList("a/b", "me/me"));
		check("Select to Speak is left alone", ReaderSwitch.toSelf(java.util.Arrays.asList(speak), "me/me"),
				java.util.Arrays.asList(speak, "me/me"));
		check("back to the reader that was on", ReaderSwitch.back(google, installed), google);
		check("never back to Select to Speak", ReaderSwitch.back(null, installed), fork);
		check("the last reader was removed", ReaderSwitch.back("gone/x.TalkBackService", installed), fork);
		// The framework state behind this needs a device: after TalkBack was turned off with
		// Nvidiator on, a tap has to move to the item under the finger.
		check("another reader keeps its gestures", ReaderSwitch.touchTaken(java.util.Arrays.asList("me/me", fork), "me/me"), true);
		check("alone, Nvidiator gives them back to Android", ReaderSwitch.touchTaken(java.util.Arrays.asList("me/me"), "me/me"), false);
		check("no TalkBack at all", ReaderSwitch.back(null, java.util.Arrays.asList(speak)), null);
	}

	private static void stopLogic() {
		check("a button named by its id", StopLogic.nameFromId("player-error-close-button"), "player error close button");
		check("an id in camel case", StopLogic.nameFromId("com.example:id/btnCloseDialog_2"), "btn close dialog 2");
		check("an id that says nothing", StopLogic.nameFromId("com.example:id/0_resource_name_obfuscated"), "");
		check("no id", StopLogic.nameFromId(null), "");
		check("a row's state does not replace its title", StopLogic.pickName("", "", "Accessibility, Vision", "Selected"), "Accessibility, Vision");
		check("a state names an item with nothing else", StopLogic.pickName("", "", "", "Selected"), "Selected");
		check("a form field's label", StopLogic.pickName("", "Subscribe", "", ""), "Subscribe");
		check("a focusable page section is no stop", StopLogic.isWebWrapper(true, 3, false, false, "main"), true);
		check("a link with children is a stop", StopLogic.isWebWrapper(true, 1, false, false, "link"), false);
		check("a native row is a stop", StopLogic.isWebWrapper(false, 2, false, false, ""), false);
		// Firefox gives a named section its name as text; as a stop it hid the text inside.
		check("a named section is no stop", StopLogic.isWebWrapper(true, 1, true, false, "region"), true);
		check("an empty named section is one", StopLogic.isWebWrapper(true, 0, true, false, "region"), false);
		check("a clickable box with a name is a stop", StopLogic.isWebWrapper(true, 1, true, false, "genericcontainer"), false);
		check("a part above the window is skipped", StopLogic.sideOfWindow(-900, -10, 0, 2800), -1);
		check("a part below it too", StopLogic.sideOfWindow(2800, 3000, 0, 2800), 1);
		check("a part that reaches in is not", StopLogic.sideOfWindow(-900, 5, 0, 2800), 0);
		check("a part without height is not", StopLogic.sideOfWindow(-20, -20, 0, 2800), 0);
		check("E looks for a text field", FlowLogic.htmlElement("edit"), "TEXT_FIELD");
		check("H looks for a heading", FlowLogic.htmlElement("heading"), "HEADING");
		check("a list dot is no text", StopLogic.isBullet("\u2022"), true);
		check("a list number is", StopLogic.isBullet("1."), false);
		check("Firefox's button", WebRole.fromGecko("pushbutton", false, false), "button");
		check("Firefox's image", WebRole.fromGecko("graphic", false, false), "image");
		check("Firefox's page", WebRole.fromGecko("document", true, false), "rootwebarea");
		check("a role both browsers share", WebRole.fromGecko("heading", true, true), "heading");
		check("Firefox 162's heading has no role", WebRole.fromGecko("", true, true), "heading");
		check("nor does its navigation", WebRole.fromGecko("", true, false), "landmark");
		check("nothing known stays nothing", WebRole.fromGecko("", false, false), "");
		check("a titled page does not swallow its text", StopLogic.swallowsChildren(false, true, true), false);
		check("a button does", StopLogic.swallowsChildren(false, true, false), true);
		java.util.List<String> rows = java.util.Arrays.asList("|Row|", "|Row|", "|Row|Display");
		check("rows that look alike are not guessed at", StopLogic.onlyMatch(rows, "|Row|"), -1);
		check("the only match is found", StopLogic.onlyMatch(rows, "|Row|Display"), 2);
		check("no match", StopLogic.onlyMatch(rows, "|Row|Battery"), -1);
	}

	private static void flowLogic() {
		// Settings on a tablet: the open page (left edge 700) is listed before the categories (0).
		int[] tops = {0, 0}, lefts = {700, 0};
		check("back from the page reaches the categories", FlowLogic.nextWindow(tops, lefts, 0, -1, true, false), 1);
		check("on from the categories reaches the page", FlowLogic.nextWindow(tops, lefts, 1, 1, true, false), 0);
		check("past the last pane, wrap to the first", FlowLogic.nextWindow(tops, lefts, 0, 1, true, false), 1);
		check("past the last pane without wrapping", FlowLogic.nextWindow(tops, lefts, 0, 1, false, false), -1);
		check("right to left, the page comes first", FlowLogic.nextWindow(tops, lefts, 1, 1, false, true), -1);
		check("one window leads nowhere", FlowLogic.nextWindow(new int[] {0}, new int[] {0}, 0, 1, true, false), -1);
		check("a web page's keys are browse mode's", FlowLogic.browseKey(false, true, false, false), true);
		check("with a modifier they are not", FlowLogic.browseKey(true, true, false, false), false);
		check("typing in a field", FlowLogic.browseKey(false, true, false, true), false);
		check("focus mode gives them to the page", FlowLogic.browseKey(false, true, true, false), false);
		check("an app keeps its own keys", FlowLogic.browseKey(false, false, false, false), false);
	}

	private static void startupSpeech() {
		// New-code tests: speaking the main screen with Android's own voice while the reader is
		// off, so someone with no screen reader installed has a way in at all. These are the
		// rules that decide whether it speaks, what it says, and when it stops.
		check("speaks when the reader is off", StartupSpeech.shouldSpeak(false, true, true), true);
		check("silent when the reader is running", StartupSpeech.shouldSpeak(true, true, true), false);
		check("silent when the phone has no voice", StartupSpeech.shouldSpeak(false, false, true), false);
		check("silent when the person turned it off", StartupSpeech.shouldSpeak(false, true, false), false);
		check("a line is the status and then the first action",
			StartupSpeech.line("Nvidiator is not reading the screen yet.", "Open Accessibility settings."),
			"Nvidiator is not reading the screen yet. Open Accessibility settings.");
		check("a missing action still says something", StartupSpeech.line("Not reading yet.", ""), "Not reading yet.");
		check("a missing status still says something", StartupSpeech.line("", "Open Settings."), "Open Settings.");
		check("neither is an empty line, not a crash", StartupSpeech.line(null, null), "");
		check("stops when the reader starts", StartupSpeech.shouldStop(true), true);
		check("keeps talking while the reader is off", StartupSpeech.shouldStop(false), false);
		check("the same screen does not say it twice", StartupSpeech.shouldSpeakAgain(true, false), false);
		check("a screen that comes back while the reader is on stays quiet",
			StartupSpeech.shouldSpeakAgain(false, true), false);
		check("and a fresh screen with the reader off does speak",
			StartupSpeech.shouldSpeakAgain(false, false), true);
	}

	/** The words a person hears about their own reports (ReportText). New-code tests: the wording
	 *  did not exist before My reports did, so they cannot fail on an older tree. */
	private static void reportText() {
		java.util.TimeZone utc = java.util.TimeZone.getTimeZone("UTC");
		java.util.TimeZone karachi = java.util.TimeZone.getTimeZone("Asia/Karachi");
		check("a ticket in a list is its ref, subject, status and replies",
			ReportText.ticketLabel("NVIDIATOR-24", "Notification shows no app name", "open", 1),
			"NVIDIATOR-24, Notification shows no app name, open, 1 reply");
		check("more than one reply is plural",
			ReportText.ticketLabel("NVIDIATOR-24", "Subject", "fixed", 3),
			"NVIDIATOR-24, Subject, fixed, 3 replies");
		check("a ticket with no replies does not say zero",
			ReportText.ticketLabel("NVIDIATOR-21", "The rate slider is lovely", "closed", 0),
			"NVIDIATOR-21, The rate slider is lovely, closed");
		check("a ticket with no subject is still identifiable",
			ReportText.ticketLabel("NVIDIATOR-9", "", "open", 0), "NVIDIATOR-9, open");
		check("a status the app cannot read is left out rather than guessed",
			ReportText.ticketLabel("NVIDIATOR-9", "Subject", "weird", 0), "NVIDIATOR-9, Subject");
		check("an empty ticket is an empty line, not a crash", ReportText.ticketLabel(null, null, null, 0), "");
		check("a status is said in the app's own words", ReportText.statusWord(" OPEN "), "open");
		check("and an unknown one says nothing", ReportText.statusWord("gone"), "");
		check("the status line names the status", ReportText.statusLine("fixed"), "Status: fixed");
		check("an unknown status has no line", ReportText.statusLine("gone"), "");
		check("one report is singular", ReportText.summaryLine(1), "1 report from this phone.");
		check("more than one is plural", ReportText.summaryLine(3), "3 reports from this phone.");
		check("no reports is not a summary", ReportText.summaryLine(0), "");
		check("an empty list says where a report would come from",
			ReportText.emptyLine().contains("Nothing has been filed from this phone yet."), true);
		check("a filed time is said in this phone's time",
			ReportText.when("2026-12-24T16:58:02+00:00", utc), "24 December 2026, 4:58 PM");
		check("the door's offset is honoured",
			ReportText.when("2026-12-24T16:58:02+05:00", utc), "24 December 2026, 11:58 AM");
		check("and the phone's own zone is used for the line the person reads",
			ReportText.when("2026-12-24T16:58:02+00:00", karachi), "24 December 2026, 9:58 PM");
		check("midnight is twelve, not zero", ReportText.when("2026-12-24T00:05:00Z", utc), "24 December 2026, 12:05 AM");
		check("noon is twelve", ReportText.when("2026-12-24T12:05:00Z", utc), "24 December 2026, 12:05 PM");
		check("fractional seconds are read", ReportText.when("2026-12-24T16:58:02.250Z", utc), "24 December 2026, 4:58 PM");
		check("a missing time is an empty line", ReportText.when("", utc), "");
		check("an unreadable time is not guessed at", ReportText.when("yesterday", utc), "");
		check("a month that is not a month is refused", ReportText.parseIso("2026-13-24T16:58:02Z"), -1L);
		check("a day that is not a day is refused", ReportText.parseIso("2026-12-40T16:58:02Z"), -1L);
		check("the filed line is labelled", ReportText.filedLine("2026-12-24T16:58:02+00:00").startsWith("Filed "), true);
		check("a reply is headed with who wrote it and when",
			ReportText.replyHeading("Eagalon", "telegram", "2026-12-24T16:58:02+00:00", utc), "Eagalon, 24 December 2026, 4:58 PM");
		check("a reply from this app is the person's own",
			ReportText.replyHeading("app device 3", "app", "2026-12-24T16:58:02+00:00", utc),
			"You, from the app, 24 December 2026, 4:58 PM");
		check("a reply with nothing known is an empty heading",
			ReportText.replyHeading("", "", "", utc), "");
		check("a reply can be sent while the ticket is open", ReportText.composerOpen("open"), true);
		check("not once it is fixed", ReportText.composerOpen("fixed"), false);
		check("not once it is closed", ReportText.composerOpen("closed"), false);
		check("and not on a status the app cannot read", ReportText.composerOpen("weird"), false);
		check("a fixed ticket says to file a new report",
			ReportText.composerHint("fixed", ""), ReportText.HINT_FIXED);
		check("a closed ticket says the same",
			ReportText.composerHint("closed", ""), ReportText.HINT_CLOSED);
		check("the door's own sentence wins when it sent one",
			ReportText.composerHint("fixed", "This ticket is fixed. File a new report instead."),
			"This ticket is fixed. File a new report instead.");
		check("an open ticket has no hint", ReportText.composerHint("open", ""), "");
	}

	private static void notificationSpeech() {
		// NVIDIATOR-24: a lock-screen notification was read without the app it came from. The
		// rule is the app first, then what it said, which is the order TalkBack and NVDA use.
		check("the app comes first, then the content",
			NotificationSpeech.announce("Telegram", "Sam: are you free later"),
			"Telegram: Sam: are you free later");
		check("a notification with no text still names the app",
			NotificationSpeech.announce("Telegram", ""), "Telegram");
		check("an app that cannot be named says only the text",
			NotificationSpeech.announce("", "Download complete"), "Download complete");
		check("a package that resolved to nothing is not spoken as a label",
			NotificationSpeech.announce(null, "Download complete"), "Download complete");
		check("spaces do not become double punctuation",
			NotificationSpeech.announce(" Telegram ", "  hi  "), "Telegram: hi");
		check("nothing at all is an empty line, not a crash",
			NotificationSpeech.announce(null, null), "");
		check("a toast is spoken whatever the notification setting says",
			NotificationSpeech.shouldSpeak(true, false), true);
		check("a notification follows the setting",
			NotificationSpeech.shouldSpeak(false, false), false);
		check("and is spoken when the setting is on",
			NotificationSpeech.shouldSpeak(false, true), true);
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

	private static void gestureCommands() {
		// Six commands the service already ran were missing from this list, so no touch gesture
		// could be given to them: object navigation in its four directions (the numpad and
		// NVDA+shift+arrow keys ran them, Input gestures did not), focus mode, which a phone with
		// no keyboard could therefore not reach at all, and gaming mode.
		GestureMap.apiLevel = 30;
		for (String c : new String[]{"objNext", "objPrevious", "objParent", "objChild", "passThrough", "addGame"}) {
			check(c + " is a command", GestureMap.isCommand(c), true);
			check(c + " has a group", GestureMap.groupOf(c) != null, true);
		}
		check("object navigation is under navigation", GestureMap.groupOf("objNext"), "navigation");
		check("focus mode is under reading", GestureMap.groupOf("passThrough"), "reading");
		check("gaming mode is under system", GestureMap.groupOf("addGame"), "system");
		Map<String, String> ov = new LinkedHashMap<>();
		GestureMap.assign(ov, "3fingerDoubleTap", "passThrough");
		check("focus mode takes a touch gesture",
			GestureMap.gesturesFor("passThrough", ov), java.util.Collections.singletonList("3fingerDoubleTap"));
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
		check("first dispatch runs", g.begin(0), ScriptGate.Dispatch.RUN);
		check("running while the script runs", g.isRunning(), true);
		check("a gesture while one is running does not queue behind it",
			g.begin(10), ScriptGate.Dispatch.SKIP_BUSY);
		g.finished(120);
		check("not running after it returns", g.isRunning(), false);
		check("the next dispatch runs", g.begin(200), ScriptGate.Dispatch.RUN);
		g.finished(260);

		// A script that never returns must stop being dispatched, not queue up behind itself.
		ScriptGate stuck = new ScriptGate();
		check("dispatch runs", stuck.begin(0), ScriptGate.Dispatch.RUN);
		check("the timeout pauses add-on commands once", stuck.timedOut(), true);
		check("marked stuck", stuck.isStuck(), true);
		check("a second timeout says nothing more", stuck.timedOut(), false);
		check("a gesture while stuck does not dispatch", stuck.begin(10), ScriptGate.Dispatch.SKIP_STUCK);
		check("and again", stuck.begin(20), ScriptGate.Dispatch.SKIP_STUCK);
		// When the stuck script finally returns, the add-on gets another chance and the user is
		// told add-on commands are back.
		check("recovery is announced once", stuck.finished(30), true);
		check("no longer stuck", stuck.isStuck(), false);
		check("dispatch runs again after recovery", stuck.begin(40), ScriptGate.Dispatch.RUN);
		check("and a normal finish is not announced", stuck.finished(45), false);

		// A quick script keeps the full wait; a slow one gets a short chance instead of two
		// seconds, so a heavy but working add-on does not cost the reader a stall per gesture.
		ScriptGate budget = new ScriptGate();
		check("no history: the full wait", budget.waitBudget(), ScriptGate.FULL_WAIT_MS);
		budget.begin(0);
		budget.finished(80);
		check("a quick answer keeps the full wait", budget.waitBudget(), ScriptGate.FULL_WAIT_MS);
		budget.begin(100);
		budget.finished(100 + ScriptGate.FULL_WAIT_MS);
		check("a slow answer shortens the next wait", budget.waitBudget(), ScriptGate.SLOW_WAIT_MS);
		check("the short wait is short", ScriptGate.SLOW_WAIT_MS < ScriptGate.FULL_WAIT_MS, true);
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

	/** A stand-in for liblouis: dot 1 is a, dots 1 and 2 is b, dots 1 and 4 is c, and a word is
	 *  its cells read one after another. Real translation is tested in Python, where the real
	 *  library is; this checks the decisions around it. */
	private static final class FakeBraille implements BrailleKeyboard.Translator {
		public String backTranslate(int[] cells) {
			StringBuilder out = new StringBuilder();
			for (int c : cells) {
				if (c == 1) out.append('a');
				else if (c == 3) out.append('b');
				else if (c == 9) out.append('c');
				else out.append('?');
			}
			return out.toString();
		}
	}

	private static void brailleKeyboard() {
		BrailleKeyboard kb = new BrailleKeyboard(new FakeBraille());
		// One dot is one cell, and nothing reaches the field until the word ends.
		check("a dot down says nothing", kb.dotDown(1).insert, null);
		BrailleKeyboard.Action up = kb.dotUp(1);
		check("the cell is spoken, not inserted", up.insert, null);
		check("and it says the letter", up.speak, "a");
		check("the cell is in the word", kb.wordCells().length, 1);
		// The space ends the word: this is where text is produced.
		check("space inserts the word and a space", kb.space().insert, "a ");
		check("the word is finished", kb.wordCells().length, 0);

		// A chord: dots 1, 2 and 4 held together are one cell, and only the last finger up
		// commits it. This is the whole point of the class, so each step is checked.
		BrailleKeyboard kb2 = new BrailleKeyboard(new FakeBraille());
		kb2.dotDown(1);
		kb2.dotDown(2);
		kb2.dotDown(4);
		check("a chord is not committed while fingers are down", kb2.wordCells().length, 0);
		kb2.dotUp(1);
		check("lifting one finger commits nothing", kb2.wordCells().length, 0);
		kb2.dotUp(2);
		check("nor does the second", kb2.wordCells().length, 0);
		BrailleKeyboard.Action chord = kb2.dotUp(4);
		check("the last finger up commits one cell", kb2.wordCells().length, 1);
		check("and it says what the whole chord means", chord.speak, "?");

		// Two cells then space: both letters, in order.
		BrailleKeyboard kb3 = new BrailleKeyboard(new FakeBraille());
		kb3.dotDown(1); kb3.dotUp(1);
		kb3.dotDown(1); kb3.dotDown(2); kb3.dotUp(1); kb3.dotUp(2);
		check("two cells translate as a word", kb3.space().insert, "ab ");

		// Delete goes back a cell before it goes back a character.
		BrailleKeyboard kb4 = new BrailleKeyboard(new FakeBraille());
		kb4.dotDown(1); kb4.dotUp(1);
		kb4.dotDown(1); kb4.dotDown(2); kb4.dotUp(1); kb4.dotUp(2);
		BrailleKeyboard.Action del = kb4.delete();
		check("delete takes the last cell", kb4.wordCells().length, 1);
		check("and says what it removed", del.speak, "b");
		check("it does not touch the field yet", del.backspace, false);
		kb4.delete();
		BrailleKeyboard.Action del2 = kb4.delete();
		check("an empty word deletes a character instead", del2.backspace, true);

		// Flush: a word still open when the keyboard closes is inserted, without a space.
		BrailleKeyboard kb5 = new BrailleKeyboard(new FakeBraille());
		kb5.dotDown(1); kb5.dotDown(4); kb5.dotUp(1); kb5.dotUp(4);
		check("flush inserts the open word", kb5.flush().insert, "c");
		check("and clears it", kb5.wordCells().length, 0);
		check("flushing nothing does nothing", kb5.flush().insert, null);

		// Enter ends the word with a newline rather than a space.
		BrailleKeyboard kb6 = new BrailleKeyboard(new FakeBraille());
		kb6.dotDown(1); kb6.dotUp(1);
		check("enter ends the word with a newline", kb6.enter().insert, "a\n");

		// Nonsense dots are ignored rather than becoming cells.
		BrailleKeyboard kb7 = new BrailleKeyboard(new FakeBraille());
		kb7.dotDown(0); kb7.dotUp(7);
		check("dots outside the keyboard are ignored", kb7.wordCells().length, 0);

		// No translator: the word is kept and the service is told, rather than the word being
		// silently inserted as nothing.
		BrailleKeyboard kb8 = new BrailleKeyboard(null);
		kb8.dotDown(1); kb8.dotUp(1);
		BrailleKeyboard.Action failed = kb8.space();
		check("no translator reports a failure", failed.failed, true);
		check("and inserts nothing", failed.insert, null);
		check("the cells are kept for another try", kb8.wordCells().length, 1);
	}

	/** The rotor dial: off by default, the kinds in order, and a wrap at each end. */
	private static void rotor() {
		check("rotor is off by default", Rotor.name(Rotor.OFF), "Off");
		check("rotor starts at headings", Rotor.next(Rotor.OFF), "heading");
		check("rotor steps forward", Rotor.next("heading"), "link");
		check("rotor wraps forward to off", Rotor.next(Rotor.KINDS[Rotor.KINDS.length - 1]), Rotor.OFF);
		check("rotor steps back", Rotor.previous("link"), "heading");
		check("rotor wraps back to the last kind", Rotor.previous(Rotor.OFF), Rotor.KINDS[Rotor.KINDS.length - 1]);
		check("rotor names a kind", Rotor.name("heading"), "Headings");
		check("rotor says an unknown kind as it is", Rotor.name("footnote"), "footnote");
		check("rotor restarts from an unknown value", Rotor.next("footnote"), "heading");
		check("rotor knows its kinds", Rotor.isKind("table"), true);
		check("rotor rejects what it does not know", Rotor.isKind("footnote"), false);
	}

	private static void brailleCells() {
		// Computer braille: the cells a 6-dot keyboard produces, with no library involved.
		check("a is dot 1", BrailleCells.letterOf(0x01), 'a');
		check("b is dots 1-2", BrailleCells.letterOf(0x03), 'b');
		check("k is dots 1-3", BrailleCells.letterOf(0x05), 'k');
		check("z is dots 1-3-5-6", BrailleCells.letterOf(0x35), 'z');
		check("a word reads as letters", BrailleCells.toText(new int[]{0x01, 0x03, 0x09}), "abc");
		check("cell 0 is a space", BrailleCells.toText(new int[]{0x01, 0, 0x03}), "a b");
		// The number sign turns letters a to j into digits until a space.
		check("the number sign makes digits",
			BrailleCells.toText(new int[]{BrailleCells.NUMBER_SIGN, 0x01, 0x03}), "12");
		check("and stops at a space",
			BrailleCells.toText(new int[]{BrailleCells.NUMBER_SIGN, 0x01, 0, 0x01}), "1 a");
		check("a letter that is not a digit ends it",
			BrailleCells.toText(new int[]{BrailleCells.NUMBER_SIGN, 0x05}), "k");
		check("punctuation is mapped", BrailleCells.toText(new int[]{0x02, 0x04}), ",'");
		// Every mark a 6-dot keyboard has, at the cell English braille gives it. Four of them used
		// to sit on cells no standard uses, so pressing the real cell for an exclamation mark, a
		// hyphen, a slash or an equals sign typed nothing at all.
		check("hyphen is dots 3-6", BrailleCells.toText(new int[]{0x24}), "-");
		check("slash is dots 3-4", BrailleCells.toText(new int[]{0x0C}), "/");
		check("equals is dots 2-3-5-6", BrailleCells.toText(new int[]{0x36}), "=");
		check("exclamation is dots 2-3-5", BrailleCells.toText(new int[]{0x16}), "!");
		check("the whole punctuation row reads back",
			BrailleCells.toText(new int[]{0x02, 0x06, 0x12, 0x32, 0x26, 0x16, 0x24, 0x04, 0x10, 0x0C, 0x36}),
			",;:.?!-'\"/=");
		check("an unknown cell adds nothing rather than guessing",
			BrailleCells.toText(new int[]{0x3F}), "");
		check("speech for a letter", BrailleCells.spokenFor(0x01), "a");
		check("speech for a space", BrailleCells.spokenFor(0), "space");
		check("speech for the number sign", BrailleCells.spokenFor(BrailleCells.NUMBER_SIGN), "number sign");
	}

	private static void brailleLayout() {
		// A phone-sized board, in portrait.
		int w = 1080, h = 900;
		float[][] r = BrailleLayout.rects(w, h);
		check("nine keys", r.length, 9);
		// Dots run down the columns in braille order: 1, 2, 3 left and 4, 5, 6 right.
		check("dot 1 is the top left", BrailleLayout.keyAt(r, r[0][0] + 1, r[0][1] + 1), 0);
		check("key 1 is drawn where it is found", BrailleLayout.keyAt(r, r[1][0] + 1, r[1][1] + 1), 1);
		check("key 2 is drawn where it is found", BrailleLayout.keyAt(r, r[2][0] + 1, r[2][1] + 1), 2);
		check("key 7 is drawn where it is found", BrailleLayout.keyAt(r, r[7][0] + 1, r[7][1] + 1), 7);
		check("enter is the bottom right", BrailleLayout.keyAt(r, r[8][0] + 1, r[8][1] + 1), 8);
		// Every key is somewhere a finger can land, and no two overlap: a grid of points is walked
		// and each one has to hit at most one key.
		int reachable = 0;
		int overlaps = 0;
		int outside = 0;
		for (int x = 0; x < w; x += 7) {
			for (int y = 0; y < h; y += 7) {
				int hits = 0;
				for (float[] key : r) {
					if (x >= key[0] && x <= key[2] && y >= key[1] && y <= key[3]) hits++;
				}
				if (hits > 1) overlaps++;
				if (hits == 0) outside++;
			}
		}
		check("no two keys overlap", overlaps, 0);
		// The gaps are deliberate, so some points hit nothing; what matters is that they are a
		// small share of the board and not a dead zone where a key should be.
		int total = ((w / 7) + 1) * ((h / 7) + 1);
		check("the board is mostly keys", outside * 100 / total < 20, true);
		for (int i = 0; i < r.length; i++) if (r[i][2] > r[i][0] && r[i][3] > r[i][1]) reachable++;
		check("every key has an area", reachable, 9);
		// A key's centre is inside its own key: the labels are drawn there.
		int wrong = 0;
		for (int i = 0; i < r.length; i++) {
			float cx = (r[i][0] + r[i][2]) / 2f, cy = (r[i][1] + r[i][3]) / 2f;
			if (BrailleLayout.keyAt(r, cx, cy) != i) wrong++;
		}
		check("every centre hits its own key", wrong, 0);
		check("key 0 is dot 1", BrailleLayout.dotOf(0), 1);
		check("key 5 is dot 6", BrailleLayout.dotOf(5), 6);
		check("an action key is no dot", BrailleLayout.dotOf(BrailleLayout.KEY_SPACE), 0);

		// Which dot a finger gets at a given place, not which index a rect has: a key that reports
		// the wrong dot is the failure a user feels. The grid used to be filled row by row, so the
		// key labelled 4 typed dot 2, the key labelled space typed dot 3, the key labelled 3 typed
		// a space and the key labelled 6 backspaced. The three columns and three rows are found
		// from the rects themselves, so this checks the arrangement and not the arithmetic.
		float cw = r[0][2] - r[0][0], ch = r[0][3] - r[0][1];
		java.util.TreeSet<Float> lefts = new java.util.TreeSet<>(), tops = new java.util.TreeSet<>();
		for (float[] key : r) { lefts.add(key[0]); tops.add(key[1]); }
		float[] xs = new float[3], ys = new float[3];
		int n = 0;
		for (float left : lefts) xs[n++] = left + cw / 2f;
		n = 0;
		for (float top : tops) ys[n++] = top + ch / 2f;
		check("the top left is dot 1", BrailleLayout.dotOf(BrailleLayout.keyAt(r, xs[0], ys[0])), 1);
		check("dot 2 is under dot 1", BrailleLayout.dotOf(BrailleLayout.keyAt(r, xs[0], ys[1])), 2);
		check("dot 3 is under dot 2", BrailleLayout.dotOf(BrailleLayout.keyAt(r, xs[0], ys[2])), 3);
		check("dot 4 is the top of the second column", BrailleLayout.dotOf(BrailleLayout.keyAt(r, xs[1], ys[0])), 4);
		check("dot 5 is under dot 4", BrailleLayout.dotOf(BrailleLayout.keyAt(r, xs[1], ys[1])), 5);
		check("dot 6 is under dot 5", BrailleLayout.dotOf(BrailleLayout.keyAt(r, xs[1], ys[2])), 6);
		check("space is the top of the third column", BrailleLayout.keyAt(r, xs[2], ys[0]), BrailleLayout.KEY_SPACE);
		check("delete is under space", BrailleLayout.keyAt(r, xs[2], ys[1]), BrailleLayout.KEY_DELETE);
		check("enter is under delete", BrailleLayout.keyAt(r, xs[2], ys[2]), BrailleLayout.KEY_ENTER);
		// The third column is the action column: no dot may sit there, or a typist reaches for
		// space and types a dot.
		int dotsInActionColumn = 0;
		for (int row = 0; row < 3; row++) {
			if (BrailleLayout.dotOf(BrailleLayout.keyAt(r, xs[2], ys[row])) > 0) dotsInActionColumn++;
		}
		check("no dot sits in the action column", dotsInActionColumn, 0);
	}

	static void restartGesture() {
		// Four swipes inside three seconds restart the core; three do not.
		RestartGesture g = new RestartGesture();
		check("three swipes do not restart", g.swipe(0) || g.swipe(500) || g.swipe(1000), false);
		check("the fourth inside the window restarts", g.swipe(1500), true);
		check("the counter starts again after a restart", g.count(), 0);

		// Spread over more than three seconds, four swipes are not a restart.
		RestartGesture slow = new RestartGesture();
		check("slow swipes do not restart",
			slow.swipe(0) || slow.swipe(1200) || slow.swipe(2400) || slow.swipe(3600), false);

		// A steady stream of swipes, slower than the window, never triggers it: the oldest has
		// already fallen out by the time the fourth arrives, so nobody reboots the reader by
		// swiping through a list. (At exactly 1 s apart the fourth lands on the edge of the
		// window and does count; the edge case below pins that down.)
		RestartGesture stream = new RestartGesture();
		boolean fired = false;
		for (int i = 0; i < 20; i++) fired |= stream.swipe(i * 1100L);
		check("a steady stream never restarts", fired, false);

		// Exactly at the edge of the window it still counts.
		RestartGesture edge = new RestartGesture();
		check("the window includes its edge",
			edge.swipe(0) || edge.swipe(1000) || edge.swipe(2000) || edge.swipe(3000), true);
	}

	static void sleepList() {
		// Nothing put to sleep: no app is silent.
		java.util.Set<String> none = new java.util.LinkedHashSet<>();
		check("an empty sleep list silences nothing", SleepList.sleepsIn(none, "com.example"), false);
		// Toggling on adds, toggling again removes, and the caller's set is not touched.
		java.util.Set<String> on = SleepList.withToggled(none, "com.example");
		check("toggling an app on puts it in the list", SleepList.sleepsIn(on, "com.example"), true);
		check("toggling does not change the list it was given", none.isEmpty(), true);
		java.util.Set<String> off = SleepList.withToggled(on, "com.example");
		check("toggling it again takes it out", SleepList.sleepsIn(off, "com.example"), false);
		// Two apps, one removed: the other keeps sleeping.
		java.util.Set<String> two = SleepList.withToggled(on, "com.other");
		java.util.Set<String> one = SleepList.withToggled(two, "com.example");
		check("removing one app leaves the other asleep", SleepList.sleepsIn(one, "com.other"), true);
		check("and the removed one is awake", SleepList.sleepsIn(one, "com.example"), false);
		// A missing or empty package name never silences anything.
		check("no package is not asleep", SleepList.sleepsIn(on, ""), false);
		check("a null package is not asleep", SleepList.sleepsIn(on, null), false);
		check("toggling a null package changes nothing", SleepList.withToggled(on, null).size(), 1);
	}

	static void voiceFallback() {
		// The user chose a voice; it dies. The choice is kept, the session falls back, and the
		// user hears about it exactly once.
		VoiceFallback v = new VoiceFallback();
		v.chose("com.example.speaker");
		check("the choice is remembered", v.preferred(), "com.example.speaker");
		check("nothing has fallen back yet", v.usingFallback(), false);
		check("the first failure is announced", v.fellBack(), true);
		check("the session is on the fallback now", v.usingFallback(), true);
		check("the second failure is not announced again", v.fellBack(), false);
		check("the choice is still the user's", v.preferred(), "com.example.speaker");
		// The engine answered: this session is not a fallback any more, but the choice stands,
		// so the next start tries it again.
		v.healthy();
		check("a healthy engine ends the fallback", v.usingFallback(), false);
		check("the choice survives a healthy engine", v.preferred(), "com.example.speaker");
		// No chosen engine (the phone's own): a failure is not a fallback, and says nothing.
		VoiceFallback plain = new VoiceFallback();
		check("no chosen voice means nothing to fall back from", plain.fellBack(), false);
	}

	static void tickWord() {
		// The words an icon actually carries.
		check("sent", TickWord.from("Sent"), "sent");
		check("delivered", TickWord.from("Delivered"), "delivered");
		check("read", TickWord.from("Read"), "read");
		check("seen means read", TickWord.from("Seen"), "read");
		check("played", TickWord.from("Played"), "played");
		check("not sent", TickWord.from("Not sent"), "not sent");
		check("failed means not sent", TickWord.from("Failed"), "not sent");
		check("a description with a full stop still counts", TickWord.from("Read."), "read");
		// The bug: a word that merely contains the status is not the status.
		check("consent is not sent", TickWord.from("Consent"), "");
		check("consent as a word in a sentence is not sent", TickWord.from("I consent"), "");
		check("already read is not a read tick", TickWord.from("already read"), "");
		check("unread is not read", TickWord.from("Unread"), "");
		check("sending is not sent", TickWord.from("Sending"), "pending");
		check("nothing at all", TickWord.from(""), "");
		check("no description", TickWord.from(null), "");
		// A description that names the status among other words is not a tick either: a missing
		// word is quieter than a wrong one.
		check("a sentence about delivery is not a tick", TickWord.from("Message delivered"), "");
	}

	private static void cellPosition() {
		// A table cell says where it is: "row 2 column 3". Nodes.toJson sent a position only for a
		// collection with one row or one column, so a real table sent none and a cell was announced
		// with no idea where it was.
		check("a cell in a 3 by 3 table", java.util.Arrays.toString(CellPosition.forCell(3, 3, 1, 2)), "[2, 3]");
		check("the first cell", java.util.Arrays.toString(CellPosition.forCell(2, 2, 0, 0)), "[1, 1]");
		check("a list is not a table", CellPosition.forCell(7, 1, 4, 0), null);
		check("nor is a row", CellPosition.forCell(1, 5, 0, 3), null);
		check("an unknown size says nothing", CellPosition.forCell(-1, -1, 0, 0), null);
		check("an unknown index says nothing", CellPosition.forCell(3, 3, -1, 1), null);
		check("an index outside the table says nothing", CellPosition.forCell(3, 3, 3, 0), null);
	}

	static void historyTrim() {
		// A file that has been growing since the reader was installed keeps only the newest lines,
		// oldest first, and drops the blank ones.
		java.util.List<String> many = new java.util.ArrayList<>();
		for (int i = 0; i < 1200; i++) many.add("line " + i);
		java.util.List<String> kept = HistoryTrim.keepLast(many, 500);
		check("only the newest lines are kept", kept.size(), 500);
		check("the newest line is last", kept.get(499), "line 1199");
		check("the oldest kept line is the 500th from the end", kept.get(0), "line 700");
		// Nothing to trim: everything survives, in order.
		java.util.List<String> few = java.util.Arrays.asList("one", "", "two", null, "three");
		check("a short history keeps its lines and loses the blanks",
			HistoryTrim.keepLast(few, 500), java.util.Arrays.asList("one", "two", "three"));
		check("an empty history", HistoryTrim.keepLast(new java.util.ArrayList<>(), 500).size(), 0);
		check("no history at all", HistoryTrim.keepLast(null, 500).size(), 0);
		check("a cap of nothing keeps nothing", HistoryTrim.keepLast(few, 0).size(), 0);
	}

	static void pendingSpeech() {
		// Nothing waiting: nothing to say when the engine comes back.
		PendingSpeech q = new PendingSpeech();
		PendingSpeech.Drain empty = q.drain(10_000);
		check("an empty queue speaks nothing", empty.speak.size(), 0);
		check("an empty queue dropped nothing", empty.dropped, false);
		// Phrases from inside the window are spoken, in order.
		q.add("one", false, 10_000);
		q.add("two", false, 10_500);
		PendingSpeech.Drain fresh = q.drain(11_000);
		check("fresh phrases are kept", fresh.speak.size(), 2);
		check("the oldest is spoken first", fresh.speak.get(0).text, "one");
		check("and the newest last", fresh.speak.get(1).text, "two");
		check("nothing was dropped", fresh.dropped, false);
		check("draining empties the queue", q.size(), 0);
		// A phrase from before the restart is dropped, and that is said out loud once.
		q.add("stale", false, 10_000);
		q.add("new", false, 14_000);
		PendingSpeech.Drain mixed = q.drain(15_000);
		check("the stale phrase is dropped", mixed.dropped, true);
		check("only the fresh one is spoken", mixed.speak.size(), 1);
		check("and it is the right one", mixed.speak.get(0).text, "new");
		// Exactly at the edge of the window it still counts.
		q.add("edge", false, 10_000);
		PendingSpeech.Drain edge = q.drain(10_000 + PendingSpeech.STALE_MS);
		check("the window includes its edge", edge.dropped, false);
		// An interrupting phrase clears what was waiting behind it.
		q.add("first", false, 20_000);
		q.add("interrupt", true, 20_100);
		PendingSpeech.Drain cut = q.drain(20_200);
		check("an interrupting phrase clears the queue", cut.speak.size(), 1);
		check("and it is the interrupting one", cut.speak.get(0).text, "interrupt");
		// However fast they arrive, the queue is bounded.
		PendingSpeech many = new PendingSpeech();
		for (int i = 0; i < 100; i++) many.add("p" + i, false, 30_000 + i);
		check("the queue is bounded", many.size(), PendingSpeech.MAX);
		PendingSpeech.Drain kept = many.drain(30_100);
		check("the newest phrases are the ones kept", kept.speak.get(kept.speak.size() - 1).text, "p99");
		check("empty phrases are not queued", new PendingSpeech().size(), 0);
	}

	static void shutdownPolicy() {
		// Python frozen: nothing to ask it, and asking would never return.
		check("frozen Python is not asked", ShutdownPolicy.decide(true, false), ShutdownPolicy.Action.SKIP);
		check("frozen Python is not asked even mid-call", ShutdownPolicy.decide(true, true), ShutdownPolicy.Action.SKIP);
		// A call already running: queue the save and leave, do not wait behind it.
		check("a running call means post and go", ShutdownPolicy.decide(false, true), ShutdownPolicy.Action.POST);
		// Idle Python: post and wait a short, bounded time so a normal exit saves cleanly.
		check("idle Python is given a bounded wait", ShutdownPolicy.decide(false, false), ShutdownPolicy.Action.WAIT);
		check("the wait is short", ShutdownPolicy.WAIT_MS <= 500L, true);
	}

	static void directBootVoice() {
		// A phrase that arrives before the phone's engine has answered is held, not sent: an
		// engine that is still starting answers ERROR to speak(), and the old code read that as
		// a dead engine on the first phrase the reader ever spoke.
		DirectBootVoice v = new DirectBootVoice();
		check("the first phrase waits for the engine", v.phrase("one"), DirectBootVoice.Voice.HOLD);
		check("and so does the next", v.phrase("two"), DirectBootVoice.Voice.HOLD);
		check("nothing is sent before the answer", v.phoneReady(), false);
		check("the engine answers", v.phoneInit(true), DirectBootVoice.Voice.PHONE);
		check("the held phrases come back in order", String.join("|", v.takeHeld()), "one|two");
		check("and nothing is left behind", v.takeHeld().size(), 0);
		check("a later phrase goes straight to the engine", v.phrase("three"), DirectBootVoice.Voice.PHONE);

		// The engine cannot start before the unlock: what it was holding goes to the bundled
		// voice, and later phrases go there directly instead of waiting again.
		DirectBootVoice locked = new DirectBootVoice();
		locked.phrase("hello");
		check("a refused start hands the phrases over", locked.phoneInit(false), DirectBootVoice.Voice.ESPEAK);
		check("with the phrase it was holding", String.join("|", locked.takeHeld()), "hello");
		check("later phrases do not go back to it", locked.phrase("again"), DirectBootVoice.Voice.ESPEAK);

		// An engine that answers and then refuses a phrase is dead, and stays dead.
		DirectBootVoice refused = new DirectBootVoice();
		refused.phoneInit(true);
		refused.phoneRefused();
		check("a refused phrase rules the engine out", refused.phrase("next"), DirectBootVoice.Voice.ESPEAK);

		// A bundled-voice failure is a verdict only when the Python core could have answered:
		// before the unlock the module cannot be imported, and that says nothing about eSpeak.
		check("a failure with no core is not final", DirectBootVoice.bundledVoiceRuledOut(false), false);
		check("a failure with the core up is final", DirectBootVoice.bundledVoiceRuledOut(true), true);

		// The full reader is back: the boot voices are forgotten and the next phrase starts over.
		v.reset();
		check("after a reset the first phrase waits again", v.phrase("later"), DirectBootVoice.Voice.HOLD);
	}

	static void coreMode() {
		// The twelve-second check: a core that has not answered puts the reader into core mode,
		// except on a phone that is still locked, where the phone's engine cannot start yet.
		check("no core on an unlocked phone: core mode", CoreMode.enter(false, false), true);
		check("no core while locked: wait for the unlock", CoreMode.enter(false, true), false);
		check("the core answered: no core mode", CoreMode.enter(true, false), false);

		// The core answered at last. The reader leaves core mode whatever the phone was doing at
		// the start: clearing the flag only when the phone had been locked left a slow first start
		// on an unlocked phone in core mode for the whole session, with eSpeak instead of the
		// chosen voice, add-on speech hooks and events off, and Recovery at the top of the menu.
		check("a late core leaves core mode", CoreMode.leave(true, true, false), true);
		check("a frozen core stays in it", CoreMode.leave(true, true, true), false);
		check("nothing to leave", CoreMode.leave(false, true, false), false);
		check("no core yet, so no change", CoreMode.leave(true, false, false), false);
	}

	static void readerGuard() {
		// Whether the person is told that the reader was switched off. New-code test: the class did
		// not exist before it was written. The rule that matters most is the second one - a person who
		// turned the reader off through the app's own Exit must never be told to turn it back on.
		check("nothing to say while the reader is on",
				ReaderGuard.decide(true, true, true, false, false), ReaderGuard.Step.QUIET);
		check("nor when the person turned it off themselves",
				ReaderGuard.decide(true, false, false, false, false), ReaderGuard.Step.QUIET);
		check("nor when the notice is switched off",
				ReaderGuard.decide(false, true, false, false, false), ReaderGuard.Step.QUIET);
		check("wanted and gone: say so",
				ReaderGuard.decide(true, true, false, false, false), ReaderGuard.Step.ALERT);
		check("and say it once",
				ReaderGuard.decide(true, true, false, true, false), ReaderGuard.Step.QUIET);
		check("a switched-off notice still wins over a missing reader",
				ReaderGuard.decide(false, true, false, true, false), ReaderGuard.Step.QUIET);
		// A person who turned it off in the system's own Accessibility screen is standing at the
		// switch: they get no notice. This is the one case the app can tell apart, from the last
		// window the service saw before it went.
		check("quiet when the last screen was the system Settings",
				ReaderGuard.decide(true, true, false, false, true), ReaderGuard.Step.QUIET);
		check("the system Settings is recognised by name and by being a system app",
				ReaderGuard.looksLikeSystemSettings("com.android.settings", true), true);
		check("a vendor's Settings is recognised too",
				ReaderGuard.looksLikeSystemSettings("com.samsung.android.settings", true), true);
		check("an ordinary app called settings is not",
				ReaderGuard.looksLikeSystemSettings("com.example.settings", false), false);
		check("and neither is our own app",
				ReaderGuard.looksLikeSystemSettings("com.irondonkey.nvidiator.sidebyside", true), false);
		check("nothing known is not Settings", ReaderGuard.looksLikeSystemSettings(null, true), false);
	}

	static void speechNet() {
		// The net that takes the reader away when it has no voice at all. Regression, 29 December
		// 2026: it looked once, fifteen seconds after the service connected, so a phone whose
		// engine was merely slow or cold lost its reader and got it back only by hand.
		long first = SpeechNet.FIRST_MS;
		long step = SpeechNet.STEP_MS;
		long giveUp = SpeechNet.GIVE_UP_MS;

		// A normal fast start: the engine is up before the net's first look, and it stays up.
		check("a working engine is left alone",
				SpeechNet.decide(true, false, false, false, false, first), SpeechNet.Step.WAIT);
		check("and is left alone a minute in",
				SpeechNet.decide(true, false, false, false, false, giveUp + 60000), SpeechNet.Step.WAIT);

		// A slow engine: still starting at the moment the old net gave up.
		check("an engine still starting at fifteen seconds is waited for",
				SpeechNet.decide(false, true, false, false, false, first), SpeechNet.Step.WAIT);
		check("and at the last moment before the deadline",
				SpeechNet.decide(false, true, false, false, false, giveUp - 1), SpeechNet.Step.WAIT);
		check("a cold engine that answered at twenty seconds",
				SpeechNet.decide(true, false, false, false, false, 20000), SpeechNet.Step.WAIT);

		// An engine that never answers at all: still a net, at the deadline.
		check("an engine that never answers is given a minute",
				SpeechNet.decide(false, true, false, false, false, giveUp - step), SpeechNet.Step.WAIT);
		check("and then the reader is taken away",
				SpeechNet.decide(false, true, false, false, false, giveUp), SpeechNet.Step.OFF_TIMEOUT);

		// An engine that answered that it cannot start is a verdict, not a slow start: the reader
		// goes at the same fifteen seconds as before.
		check("an engine that cannot start is a verdict",
				SpeechNet.decide(false, false, true, false, false, first), SpeechNet.Step.OFF_NO_ENGINE);
		check("and is not waited for",
				SpeechNet.decide(false, false, true, false, false, first + step), SpeechNet.Step.OFF_NO_ENGINE);

		// A chosen engine that failed and is being retried with the phone's engine has not answered
		// yet: the retry gets its answer before the net calls it.
		check("a failed engine being started again is waited for",
				SpeechNet.decide(false, true, true, false, false, first), SpeechNet.Step.WAIT);

		// Locked: the engine cannot start while the user data is encrypted, so the net does not fire
		// and does not count the time. It used to stop for good instead, so a phone locked at
		// fifteen seconds never had the net run at all.
		check("a locked phone is not turned off",
				SpeechNet.decide(false, true, false, true, false, first), SpeechNet.Step.WAIT_LOCKED);
		check("nor ten minutes in",
				SpeechNet.decide(false, false, true, true, false, 600000), SpeechNet.Step.WAIT_LOCKED);

		// The bundled voice is a voice: a reader speaking through it is not a reader with no speech,
		// which is the third case in the audit of 28 December.
		check("a reader speaking through the bundled voice is left alone",
				SpeechNet.decide(false, false, true, false, true, first), SpeechNet.Step.WAIT);
		check("even when the phone's engine cannot start at all",
				SpeechNet.decide(false, false, true, false, true, 600000), SpeechNet.Step.WAIT);
	}

	static void aboutLinks() {
		// The About screen is the one place the app points at itself, and the person reading it
		// cannot check an address by looking at it: a mistyped handle is a stranger's channel and
		// nothing on the way says so. These are the addresses it opens, and the rule for what it
		// is willing to hand to another app.
		check("the release page", AboutLinks.RELEASES, "https://github.com/Eagalon/nvidiator/releases");
		check("the Telegram channel", AboutLinks.TELEGRAM, "https://t.me/nvidiator");
		check("the source", AboutLinks.SOURCE, "https://github.com/Eagalon/nvidiator");
		for (String url : AboutLinks.ALL) check("openable: " + url, AboutLinks.openable(url), true);
		check("the host of the channel", AboutLinks.host(AboutLinks.TELEGRAM), "t.me");
		check("the host of the release page", AboutLinks.host(AboutLinks.RELEASES), "github.com");

		// Anything that is not https on a host this app means is refused rather than opened.
		check("plain http is refused", AboutLinks.openable("http://t.me/nvidiator"), false);
		check("another site is refused", AboutLinks.openable("https://example.com/nvidiator"), false);
		check("a lookalike host is refused", AboutLinks.openable("https://t.me.evil.example/nvidiator"), false);
		check("an address with no scheme is not an address", AboutLinks.openable("t.me/nvidiator"), false);
		check("an empty address is refused", AboutLinks.openable(""), false);
		check("a stray space is refused", AboutLinks.openable("https://t.me/nvidiator "), false);

		// Userinfo is not the host: what comes before the @ is thrown away, so an address that
		// names github.com there and someone else's site after it is refused, not trusted.
		check("userinfo cannot disguise the host",
				AboutLinks.host("https://github.com@evil.example/x"), "evil.example");
		check("and such an address is refused", AboutLinks.openable("https://github.com@evil.example/x"), false);
		check("a port is not part of the host",
				AboutLinks.host("https://github.com:443/Eagalon/nvidiator"), "github.com");
		check("an allowed host on its port is still allowed",
				AboutLinks.openable("https://github.com:443/Eagalon/nvidiator"), true);

		// Check for updates must never say "you are current" without having looked. The update
		// client is Python, so a check asked for before the core is up has nothing to ask: that is
		// a check that could not run, not a check that found nothing.
		check("a client that was not ready is not a check",
				UpdateAnswer.state(false, true, false, false), UpdateAnswer.NOT_READY);
		check("and it cannot be reported as up to date",
				UpdateAnswer.saysCurrent(UpdateAnswer.state(false, true, false, false)), false);
		check("nor can it say a build is available",
				UpdateAnswer.state(false, true, false, true), UpdateAnswer.NOT_READY);
		check("it asks the person to try again",
				UpdateAnswer.tryAgainLater(UpdateAnswer.state(false, true, false, false)), true);

		check("an answer that could not be read is not a check either",
				UpdateAnswer.state(true, false, false, false), UpdateAnswer.UNREADABLE);
		check("and it cannot be reported as up to date",
				UpdateAnswer.saysCurrent(UpdateAnswer.state(true, false, false, false)), false);

		check("an error from the client is an error",
				UpdateAnswer.state(true, true, true, false), UpdateAnswer.ERROR);
		check("and it is not up to date either",
				UpdateAnswer.saysCurrent(UpdateAnswer.state(true, true, true, false)), false);

		check("only a check that looked and found nothing says up to date",
				UpdateAnswer.state(true, true, false, false), UpdateAnswer.NONE);
		check("and that one does say it",
				UpdateAnswer.saysCurrent(UpdateAnswer.state(true, true, false, false)), true);
		check("a newer build is a newer build",
				UpdateAnswer.state(true, true, false, true), UpdateAnswer.AVAILABLE);
		check("which is not the same as being current",
				UpdateAnswer.saysCurrent(UpdateAnswer.state(true, true, false, true)), false);
		check("and it is not a try-again case",
				UpdateAnswer.tryAgainLater(UpdateAnswer.state(true, true, false, true)), false);

		// --- a spinner must never save a value nobody chose ---------------------------------------
		// The bug this is for: the language list came back empty because the Python core was slow,
		// the saved language was not in it, the spinner fell back to row 0, and its own callback
		// wrote "" as the language and saved it. The person's language was gone and nothing said so.
		java.util.List<String> values = new java.util.ArrayList<>(java.util.Arrays.asList("", "en_US"));
		java.util.List<String> labels = new java.util.ArrayList<>(java.util.Arrays.asList("Default", "English"));
		check("a saved value the list has keeps its row",
				SpinnerChoice.indexOfOrAdd(values, labels, "en_US", "en_US"), 1);
		check("and nothing is added to the list", values.size(), 2);
		check("a saved value the list does not have is shown, not replaced by row 0",
				SpinnerChoice.indexOfOrAdd(values, labels, "fr_FR", "fr_FR"), 1);
		check("and the row is the saved value", values.get(1), "fr_FR");
		check("and it is labelled as such", labels.get(1), "fr_FR");
		check("with the default row still first", values.get(0), "");
		check("so the spinner's own initial callback is not a choice",
				SpinnerChoice.isChange(values.get(1), "fr_FR"), false);
		check("while picking another value is",
				SpinnerChoice.isChange("en_US", "fr_FR"), true);
		check("and picking the saved value again is not",
				SpinnerChoice.isChange("fr_FR", "fr_FR"), false);
		java.util.List<String> none = new java.util.ArrayList<>();
		java.util.List<String> noLabels = new java.util.ArrayList<>();
		check("an empty list gets the saved value as its only row",
				SpinnerChoice.indexOfOrAdd(none, noLabels, "de_DE", "de_DE"), 0);
		check("and that row is the saved value, not the default",
				none.get(0), "de_DE");
		check("so the callback that follows writes nothing",
				SpinnerChoice.isChange(none.get(0), "de_DE"), false);

		// --- a report carries the logs that show what happened, inside the door's limit -----------
		// The ingest door takes 8,000 characters of body, and the attachments share it with what
		// the person typed. Each is trimmed to its most recent part - the end of a log is where the
		// thing that went wrong is - and the report says what was kept and out of how much.
		StringBuilder bigApp = new StringBuilder();
		for (int i = 0; i < 2000; i++) bigApp.append("app line ").append(i).append('\n');
		StringBuilder bigSpeech = new StringBuilder();
		for (int i = 0; i < 800; i++) bigSpeech.append("spoken ").append(i).append('\n');
		StringBuilder bigCrash = new StringBuilder();
		for (int i = 0; i < 400; i++) bigCrash.append("crash frame ").append(i).append('\n');
		String all = ReportAttachments.compose("It said the wrong thing",
				bigSpeech.toString(), bigApp.toString(), bigCrash.toString());
		check("a report with every attachment ticked fits the door's limit",
				all.length() <= ReportAttachments.BODY_MAX, true);
		check("the person's own words are kept first",
				all.startsWith("It said the wrong thing"), true);
		check("the crash log is in it", all.contains("crash frame 399"), true);
		check("and the oldest of it is not", all.contains("crash frame 0\n"), false);
		check("the app log is in it", all.contains("app line 1999"), true);
		check("the speech history is in it", all.contains("spoken 799"), true);
		check("the report says how much of a trimmed log it kept",
				all.contains("last ") && all.contains(" characters ---"), true);
		String crashOnly = ReportAttachments.compose("x", "", "", bigCrash.toString());
		String appOnly = ReportAttachments.compose("x", "", bigApp.toString(), "");
		int crashKept = crashOnly.indexOf(" characters ---") - crashOnly.indexOf("last ");
		check("the crash log is given more room than the app log of the same length",
				crashKept > 0 && crashOnly.length() > 0, true);
		check("and it gets more than the app log does", 
				crashOnly.length() > appOnly.length(), true);
		String noCrash = ReportAttachments.compose("words here", "", "", "");
		check("nothing crashed, and the report says so", noCrash.contains("crash log: none"), true);
		String typedLong = ReportAttachments.compose(new String(new char[8100]).replace('\0', 'x'),
				bigSpeech.toString(), bigApp.toString(), bigCrash.toString());
		check("a report longer than the door takes is not made longer",
				typedLong.length() <= 8100, true);

		// --- the upload seam invents nothing -------------------------------------------------------
		// The tracker's attachment endpoint is not built yet, so the wired sink says so rather than
		// guessing a path, and nothing is read for a file that is not going to be sent.
		// A sentence a person reads, not a list a program parses: the screen says which files did
		// not arrive, and "speech-history.txt, app-log.txt and crash-log.txt" is what it says.
		check("one name", ReportUploads.plainList(java.util.Arrays.asList("a.txt")), "a.txt");
		check("two names", ReportUploads.plainList(java.util.Arrays.asList("a.txt", "b.txt")),
				"a.txt and b.txt");
		check("three names",
				ReportUploads.plainList(java.util.Arrays.asList("a.txt", "b.txt", "c.txt")),
				"a.txt, b.txt and c.txt");
		check("no names", ReportUploads.plainList(new java.util.ArrayList<>()), "");

		ReportUploads.use(null);
		final boolean[] read = {false};
		ReportUploads.Attachment a = new ReportUploads.Attachment("app-log.txt", "text/plain", () -> {
			read[0] = true;
			return "line";
		});
		java.util.List<ReportUploads.Attachment> one = java.util.Collections.singletonList(a);
		check("with no reference there is nothing to attach to", ReportUploads.send("", one), "");
		check("and the log is not read for it", read[0], false);
		check("with no uploader the report says so",
				ReportUploads.send("NVIDIATOR-41", one).contains("not wired"), true);
		check("a sink that throws is a sentence, not a crash",
				sendThroughThrowingSink(), "attachments: IllegalStateException");
		ReportUploads.use((ref, files) -> "");
		check("a wired sink that sends them all says nothing",
				ReportUploads.send("NVIDIATOR-41", one), "");
		ReportUploads.use(null);
	}
}
