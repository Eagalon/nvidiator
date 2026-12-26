// Nvidiator Android: Report a bug and Send feedback.
// Both file a ticket with the project's tracker bot and show the reference back, so the person
// has something to quote when they follow it up. A bug report carries what the app knows about
// itself (version, build, Android version, device, the screen it was opened from); feedback
// carries the person's own words and nothing else.
// The report is filed with this phone's device token when it has one, so it turns up in My
// reports; without one it is still filed through the shared key, unattributed, because a report
// the person could not send is worse than one the tracker cannot attribute.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Context;
import android.os.Build;
import android.os.Bundle;
import android.text.InputType;
import android.util.Log;
import android.util.TypedValue;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;

import org.json.JSONObject;

public class ReportActivity extends Activity {
    static final String EXTRA_KIND = "kind";
    static final String EXTRA_SCREEN = "screen";
    /** A report started from a ticket that closed under the person, carrying their typed words. */
    static final String EXTRA_SUBJECT = "subject";
    static final String EXTRA_BODY = "body";

    private static final String TAG = "NvidiatorReport";

    private String kind = "bug";
    private String screen = "";
    private EditText subject, body, name;
    private android.widget.CheckBox attachSpeech, attachAppLog, attachCrash;
    private TextView status;
    private Button send;
    /** What the person trimmed out of each ticked file in the preview, by file name. Empty means
     *  they never opened it, and then every file goes exactly as it would have without the editor. */
    private final ReportEdits edits = ReportEdits.empty();
    /** Debug only, for the editor's device check: trim one line off the first file and use it. */
    private boolean autotrim;
    /** Debug only, for the install check: file the report without anyone typing. */
    private boolean autosend;
    /** The idempotency key of the report in the box, so pressing Send again after a failure is a
     *  retry of the same report rather than a second ticket. */
    private String pendingKey = "";
    private String pendingFor = "";

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        String k = getIntent().getStringExtra(EXTRA_KIND);
        if ("feedback".equals(k)) kind = "feedback";
        String s = getIntent().getStringExtra(EXTRA_SCREEN);
        if (s != null) screen = s;
        boolean bug = "bug".equals(kind);

        LinearLayout col = Ui.page(this, getString(bug ? R.string.report_bug_title : R.string.feedback_title));
        Ui.text(this, col, getString(bug ? R.string.report_intro_bug : R.string.report_intro_feedback));
        Ui.text(this, col, getString(bug ? R.string.report_context_bug : R.string.report_context_feedback));

        subject = field(col, getString(R.string.report_subject), false);
        body = field(col, getString(R.string.report_details), true);
        name = field(col, getString(R.string.report_name), false);

        // What goes with the report. Everything is ticked to begin with, because a report without
        // the log that shows what happened is the round trip this exists to remove, and every box
        // can be unticked by anyone who would rather not send it.
        Ui.text(this, col, getString(R.string.report_attach_heading));
        attachSpeech = attachBox(col, getString(R.string.report_attach_speech));
        attachAppLog = attachBox(col, getString(R.string.report_attach_applog));
        attachCrash = attachBox(col, getString(R.string.report_attach_crash));
        Ui.text(this, col, getString(R.string.report_attach_note));
        // What is attached is other people's words as often as the app's - whatever the phone read
        // aloud - so the person can see the exact text before it leaves, not a summary of it.
        Ui.button(this, col, getString(R.string.report_preview), v -> showAttachPreview());

        status = Ui.text(this, col, "");
        send = Ui.button(this, col, getString(R.string.report_send), v -> sendNow());
        Ui.button(this, col, getString(R.string.report_cancel), v -> finish());

        // A new report can start with words already in it: that is how a reply typed into a ticket
        // that closed becomes a report instead of being retyped.
        String preSubject = getIntent().getStringExtra(EXTRA_SUBJECT);
        String preBody = getIntent().getStringExtra(EXTRA_BODY);
        if (preSubject != null && !preSubject.trim().isEmpty()) subject.setText(preSubject);
        if (preBody != null && !preBody.trim().isEmpty()) body.setText(preBody);

        // Both of the next two are debug builds only. They let a device check drive a path that
        // otherwise needs a person's fingers: filing a report, and trimming one line off a file in
        // the editor. In a release build either would let any app on the phone file reports as the
        // user, which is why the report screen is not exported in the first place.
        autosend = BuildConfig.DEBUG && getIntent().getBooleanExtra("autosend", false);
        autotrim = BuildConfig.DEBUG && getIntent().getBooleanExtra("autotrim", false);
        if (autosend || autotrim) {
            subject.setText(value(getIntent().getStringExtra("subject"), "Emulator install check"));
            body.setText(value(getIntent().getStringExtra("body"),
                    "This report was filed by an installed debug build to prove the path works."));
        }
        if (autotrim) {
            // The editor is the thing under test, so the door opens it rather than sending.
            send.post(this::showAttachPreview);
        } else if (autosend) {
            send.post(this::sendNow);
        }
    }

    private static String value(String v, String fallback) {
        return v == null || v.trim().isEmpty() ? fallback : v;
    }

    /** A labelled single- or multi-line text field. */
    /** One attachment, ticked unless the person says otherwise. */
    private android.widget.CheckBox attachBox(LinearLayout col, String label) {
        android.widget.CheckBox cb = new android.widget.CheckBox(this);
        cb.setText(label);
        cb.setTextColor(Ui.FG);
        cb.setTextSize(android.util.TypedValue.COMPLEX_UNIT_SP, 16);
        cb.setMinHeight(Ui.dp(this, 48));
        cb.setChecked(true);
        // The label alone: the box says whether it is checked, and writing that into the
        // description as well makes the reader say it twice.
        cb.setContentDescription(label);
        col.addView(cb);
        return cb;
    }

    private EditText field(LinearLayout col, String label, boolean multiline) {
        Ui.heading(this, col, label, 18);
        EditText e = new EditText(this);
        e.setHint(label);
        e.setTextColor(Ui.FG);
        e.setHintTextColor(Ui.DIM);
        e.setTextSize(TypedValue.COMPLEX_UNIT_SP, 18);
        e.setInputType(multiline
                ? InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_MULTI_LINE | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES
                : InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
        if (multiline) {
            e.setMinLines(5);
            e.setGravity(android.view.Gravity.TOP | android.view.Gravity.START);
        } else {
            e.setSingleLine(true);
        }
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        col.addView(e, lp);
        return e;
    }

    /** What the app knows about itself, small and flat: the door drops a context over 4 KiB. */
    private JSONObject context() {
        JSONObject o = new JSONObject();
        try {
            o.put("app", "Nvidiator");
            o.put("version", BuildConfig.VERSION_NAME);
            o.put("build", BuildConfig.VERSION_CODE);
            o.put("android", Build.VERSION.RELEASE + " (API " + Build.VERSION.SDK_INT + ")");
            o.put("device", (Build.MANUFACTURER + " " + Build.MODEL).trim());
            if (!screen.isEmpty()) o.put("screen", screen);
        } catch (Exception ignored) {
        }
        return o;
    }

    private void sendNow() {
        String subj = subject.getText().toString().trim();
        String text = body.getText().toString().trim();
        if (subj.length() < 4) {
            status.setText(getString(R.string.report_need_subject));
            subject.requestFocus();
            return;
        }
        if (text.length() < 10) {
            status.setText(getString(R.string.report_need_body));
            body.requestFocus();
            return;
        }
        send.setEnabled(false);
        status.setText(getString(R.string.report_sending));
        Log.i(TAG, "REPORT-SENDING kind=" + kind);
        CrashLog.note("report sending, kind " + kind);
        final boolean bug = "bug".equals(kind);
        final String ctx = bug ? context().toString() : "";
        final String reporter = name.getText().toString().trim();
        // Which attachments were ticked is part of what makes this report this report: the key is
        // built from the typed words and the choice, not from the logs, which change between
        // attempts and would otherwise turn a retry into a second ticket.
        final boolean withSpeech = attachSpeech.isChecked();
        final boolean withAppLog = attachAppLog.isChecked();
        final boolean withCrash = attachCrash.isChecked();
        final String typed = text;
        final String idem = idempotencyKey(kind, subj,
                typed + "|" + withSpeech + withAppLog + withCrash);
        new Thread(() -> {
            NvdaPy.ensure(this);
            String full = ReportAttachments.compose(typed,
                    withSpeech ? speechHistoryText() : "",
                    withAppLog ? appLogText() : "",
                    withCrash ? crashText() : "");
            String answer = file(subj, full, reporter, ctx, idem);
            // The inline text above is the report; these are the whole logs, which ride along
            // once the tracker has somewhere to put them. Nothing is invented for the endpoint:
            // while it is not wired the answer says so and the trimmed text is what arrived.
            ReportUploads.use(new TrackerSink(this, edits));
            String upload = ReportUploads.send(refOf(answer),
                    attachments(withSpeech, withAppLog, withCrash));
            runOnUiThread(() -> done(answer, upload));
        }).start();
    }

    /** What was spoken, as a report carries it: the most recent lines, with a header saying how
     *  many and that a line beginning with an app's name came from that app's notifications. */
    private String speechHistoryText() {
        try {
            return ReportAttachments.speechForUpload(SpeechHistory.snapshot());
        } catch (Throwable t) {
            return "";
        }
    }

    /** The app's own log: the Python side's, plus the last events the Java side kept. Called off
     *  the main thread and with a time limit, because a log asked for while the core is wedged must
     *  not hold a report hostage. */
    private String appLogText() {
        StringBuilder b = new StringBuilder();
        try {
            final String[] out = {""};
            Thread t = new Thread(() -> {
                try {
                    String s = NvdaPy.logText();
                    if (s != null) out[0] = s;
                } catch (Throwable ignored) {
                }
            }, "report-app-log");
            t.setDaemon(true);
            t.start();
            t.join(3000);
            b.append(out[0]);
        } catch (Throwable ignored) {
        }
        String kept = CrashLog.recentText();
        if (!kept.isEmpty()) b.append("\n--- app events ---\n").append(kept);
        return b.toString();
    }

    /** The crash the handler wrote, or "" when nothing has crashed. */
    private String crashText() {
        try {
            java.io.File f = CrashLog.pending(this);
            if (f == null) return "";
            java.io.ByteArrayOutputStream out = new java.io.ByteArrayOutputStream();
            try (java.io.InputStream in = new java.io.FileInputStream(f)) {
                byte[] buf = new byte[8192];
                int n;
                while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
            }
            return out.toString("UTF-8");
        } catch (Throwable t) {
            return "";
        }
    }

    /** The key for this report, kept while the content is unchanged so a second Send is a retry. */
    private String idempotencyKey(String kind, String subj, String text) {
        String signature = kind + "\n" + subj + "\n" + text;
        if (!signature.equals(pendingFor) || pendingKey.isEmpty()) {
            pendingFor = signature;
            pendingKey = java.util.UUID.randomUUID().toString();
        }
        return pendingKey;
    }

    /** Files the report with this phone's token, and once more with a fresh one if the door says
     *  the token is not recognised. With no token at all it is still filed, unattributed. */
    private String file(String subj, String text, String reporter, String ctx, String idem) {
        String token = DeviceToken.ensure(this);
        String answer = PyNet.call("nvidiator.reportClient", "submitJson",
                BuildConfig.INGEST_ENDPOINT, BuildConfig.INGEST_KEY, kind, subj, text, reporter, ctx,
                token, idem);
        JSONObject o;
        try {
            o = new JSONObject(answer == null ? "{}" : answer);
        } catch (Exception e) {
            o = new JSONObject();
        }
        if (o.optBoolean("register", false)) {
            // The token was refused: register again and file the same report once more. The
            // idempotency key is the same, so the door cannot turn the retry into a second ticket.
            String fresh = DeviceToken.register(this);
            if (!fresh.isEmpty()) {
                answer = PyNet.call("nvidiator.reportClient", "submitJson",
                        BuildConfig.INGEST_ENDPOINT, BuildConfig.INGEST_KEY, kind, subj, text, reporter, ctx,
                        fresh, idem);
            } else if (!DeviceToken.lastError().isEmpty()) {
                // Registering was refused - a device the owner removed answers 403 with a sentence.
                // That is the thing to say, and filing again through the shared key would quietly
                // ignore the owner's decision.
                try {
                    JSONObject refused = new JSONObject();
                    refused.put("error", DeviceToken.lastError());
                    refused.put("forbidden", true);
                    return refused.toString();
                } catch (Exception ignored) {
                }
            }
        }
        return answer;
    }

    /** The last outcome, for a device test: the app's own directory, readable with run-as. */
    private void writeOutcome(String line) {
        try (java.io.FileOutputStream f = new java.io.FileOutputStream(
                new java.io.File(getFilesDir(), "last-report.txt"))) {
            f.write((line + "\n").getBytes("UTF-8"));
        } catch (Exception ignored) {
        }
    }

    /** The tracker's attachment door: one file per request, after the report holds a reference. */
    private static final class TrackerSink implements ReportUploads.Sink {
        private final Context ctx;
        /** What the person trimmed in the preview, if they opened it at all. */
        private final ReportEdits edits;

        TrackerSink(Context c, ReportEdits e) {
            ctx = c.getApplicationContext();
            edits = e == null ? ReportEdits.empty() : e;
        }

        /**
         * Sends the ticked files and returns one plain sentence for the person, or "" when every
         * file went whole.
         *
         * <p>The report is already filed by the time this runs, so nothing here can lose it. What
         * it can do is leave the person believing a log went when it did not, which is the failure
         * this screen is here to stop: a report that says "filed" while the log that shows the fault
         * never arrived is a round trip nobody knows they owe.
         */
        @Override
        public String send(String ref, java.util.List<ReportUploads.Attachment> files) {
            String token = DeviceToken.ensure(ctx);
            // What each file will upload as: the person's edited text where they trimmed it, the
            // file as it was where they did not, and nothing at all where they trimmed it away.
            ReportEdits.Plan plan = edits.plan(files);
            java.util.List<String> failed = new java.util.ArrayList<>();
            java.util.List<String> cut = new java.util.ArrayList<>();
            if (token == null || token.isEmpty()) {
                java.util.List<String> names = new java.util.ArrayList<>();
                for (ReportEdits.Item it : plan.send) names.add(it.name);
                String sentence = ctx.getString(R.string.report_upload_failed, join(names));
                return plan.emptied.isEmpty() ? sentence
                        : sentence + "\n" + emptiedNote(plan.emptied);
            }
            for (ReportEdits.Item it : plan.send) {
                String text = it.text;
                if (text.isEmpty()) continue;
                // The hash of the exact characters handed over. The client hashes what it puts on
                // the wire and refuses an answer whose stored hash differs; this is the same check
                // one link earlier, so a text that changed between here and the socket is caught
                // instead of believed.
                String digest = ReportAttachments.sha256(text);
                String answer = PyNet.call("nvidiator.reportClient", "uploadJson",
                        BuildConfig.INGEST_ENDPOINT, ref, it.name, text, token);
                String error = uploadError(answer);
                String sent = sentDigest(answer);
                if (error.isEmpty() && !sent.isEmpty() && !sent.equals(digest)) {
                    error = "the text changed on the way out";
                    Log.i(TAG, "UPLOAD-MISMATCH " + it.name + " java=" + digest + " python=" + sent);
                }
                Log.i(TAG, "UPLOAD-PROOF " + it.name + " bytes=" + utf8Length(text)
                        + " trimmed=" + it.trimmed + " cut=" + it.cut
                        + " sha256=" + digest + " answered=" + sent
                        + (error.isEmpty() ? "" : " error=" + error));
                if (!error.isEmpty()) failed.add(it.name);
                if (it.cut) cut.add(it.name);
            }
            StringBuilder note = new StringBuilder();
            if (!failed.isEmpty()) {
                note.append(ctx.getString(R.string.report_upload_failed, join(failed)));
            }
            if (!cut.isEmpty()) {
                if (note.length() > 0) note.append('\n');
                note.append(ctx.getString(R.string.report_upload_cut, join(cut)));
            }
            if (!plan.emptied.isEmpty()) {
                if (note.length() > 0) note.append('\n');
                note.append(emptiedNote(plan.emptied));
            }
            return note.toString();
        }

        /** "You trimmed speech-history.txt to nothing, so it was not attached." */
        private String emptiedNote(java.util.List<String> names) {
            return ctx.getString(R.string.report_upload_emptied, join(names));
        }

        private static int utf8Length(String text) {
            try {
                return (text == null ? "" : text).getBytes("UTF-8").length;
            } catch (Exception e) {
                return 0;
            }
        }

        /** The sha256 the client reports for the bytes it sent, or "" when it said nothing. */
        private static String sentDigest(String answer) {
            try {
                return new JSONObject(answer == null ? "{}" : answer).optString("sha256", "");
            } catch (Exception e) {
                return "";
            }
        }

        private static String join(java.util.List<String> names) {
            return ReportUploads.plainList(names);
        }

        /** "" when the file went, otherwise the sentence the client gave. */
        private static String uploadError(String answer) {
            try {
                JSONObject o = new JSONObject(answer == null ? "{}" : answer);
                return o.optBoolean("ok", false) ? "" : o.optString("error", "not confirmed");
            } catch (Exception e) {
                return "not confirmed";
            }
        }
    }

    /** The ticket reference in a filed report's answer, or "" when it was not filed. */
    private static String refOf(String answer) {
        try {
            return new JSONObject(answer == null ? "{}" : answer).optString("ref", "");
        } catch (Exception e) {
            return "";
        }
    }

    /**
     * Shows exactly what will be attached, as it will be sent, in an editor the person can trim.
     *
     * <p>His words: "let the user trim those messages in an edit window". So each ticked file opens
     * with its own text in it, the text can be cut down to nothing, and what they leave is what
     * uploads. A box they never touch sends its file as it is, because looking at the preview is not
     * something the report requires. The report body is shown below the files and is not editable
     * here: it is what they typed above, and it is trimmed to the door's limit as it always was.
     */
    private void showAttachPreview() {
        final boolean speech = attachSpeech.isChecked();
        final boolean appLog = attachAppLog.isChecked();
        final boolean crash = attachCrash.isChecked();
        status.setText(getString(R.string.report_preview_working));
        new Thread(() -> {
            java.util.List<ReportUploads.Attachment> files = attachments(speech, appLog, crash);
            final java.util.List<String> names = new java.util.ArrayList<>();
            final java.util.List<String> shown = new java.util.ArrayList<>();
            for (ReportUploads.Attachment f : files) {
                names.add(f.name);
                // The same text the uploader would send untouched, from the same function, so the
                // editor and the uploader cannot disagree about what the file holds.
                shown.add(ReportAttachments.forUpload(f.text()));
            }
            final String bodyText = ReportAttachments.compose(body.getText().toString().trim(),
                    speech ? speechHistoryText() : "",
                    appLog ? appLogText() : "",
                    crash ? crashText() : "");
            runOnUiThread(() -> showEditor(names, shown, bodyText));
        }, "report-preview").start();
    }

    /** The editor itself: one box per ticked file, then the report body, read-only. */
    private void showEditor(java.util.List<String> names, java.util.List<String> shown,
                            String bodyText) {
        int pad = Ui.dp(this, 16);
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setPadding(pad, pad, pad, pad);
        Ui.text(this, col, getString(R.string.report_preview_note));

        final java.util.List<EditText> boxes = new java.util.ArrayList<>();
        final java.util.List<String> boxNames = new java.util.ArrayList<>();
        final java.util.List<String> boxWas = new java.util.ArrayList<>();
        for (int i = 0; i < names.size(); i++) {
            String name = names.get(i);
            boolean touched = edits.touched(name);
            String text = touched ? edits.text(name) : shown.get(i);
            Ui.heading(this, col, name, 18);
            if (text.isEmpty()) {
                // An empty log has nothing to trim, and an empty editor would look like a file that
                // is about to be sent with nothing in it.
                Ui.text(this, col, getString(R.string.report_preview_empty));
                continue;
            }
            EditText e = new EditText(this);
            e.setText(text);
            e.setTextColor(Ui.FG);
            e.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
            e.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_MULTI_LINE);
            e.setMinLines(6);
            // No content description on the box itself: it would replace the text a reader speaks,
            // and the text is the whole reason the person is here. The heading above it names the
            // file, so the reader says which file this is and then reads what is in it.
            col.addView(e);
            boxes.add(e);
            boxNames.add(name);
            boxWas.add(text);
        }

        Ui.heading(this, col, getString(R.string.report_preview_body), 18);
        TextView bodyView = new TextView(this);
        bodyView.setText(bodyText);
        bodyView.setTextIsSelectable(true);
        bodyView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        col.addView(bodyView);

        if (autotrim) {
            trimOneLineForCheck(boxes, boxNames, boxWas);
            if (autosend) send.post(this::sendNow);
            return;
        }

        android.widget.ScrollView scroll = new android.widget.ScrollView(this);
        scroll.addView(col);
        new AlertDialog.Builder(this)
                .setTitle(getString(R.string.report_preview_title))
                .setView(scroll)
                .setPositiveButton(getString(R.string.report_preview_use),
                        (d, w) -> captureEdits(boxes, boxNames, boxWas))
                .setNegativeButton(getString(R.string.report_cancel), null)
                .show();
    }

    /** What the person left in each box, kept as their edit where it differs from what was shown. */
    private void captureEdits(java.util.List<EditText> boxes, java.util.List<String> boxNames,
                              java.util.List<String> boxWas) {
        int changed = 0;
        for (int i = 0; i < boxes.size(); i++) {
            String left = boxes.get(i).getText().toString();
            if (left.equals(boxWas.get(i))) continue;
            edits.put(boxNames.get(i), left);
            changed++;
        }
        status.setText(changed == 0
                ? getString(R.string.report_preview_unchanged)
                : getString(R.string.report_preview_kept));
    }

    /**
     * The device check's way in: trim the last spoken line off the first file, use the result, and
     * write what would be uploaded to the app's own directory so the check can read the bytes rather
     * than take the app's word for them.
     *
     * <p>One line is enough. This is not a general test of an editor; it is proof that a trimmed
     * file reaches the uploader trimmed, with its header saying so.
     */
    private void trimOneLineForCheck(java.util.List<EditText> boxes, java.util.List<String> boxNames,
                                     java.util.List<String> boxWas) {
        if (boxes.isEmpty()) {
            Log.i(TAG, "EDITOR-PLAN no file to trim");
            return;
        }
        EditText first = boxes.get(0);
        String[] parts = first.getText().toString().split("\n", -1);
        int last = parts.length - 1;
        while (last >= 0 && parts[last].trim().isEmpty()) last--;
        if (last < 0) {
            Log.i(TAG, "EDITOR-PLAN the first file was empty");
            return;
        }
        String removed = parts[last];
        StringBuilder kept = new StringBuilder();
        for (int i = 0; i < parts.length; i++) {
            if (i == last) continue;
            kept.append(parts[i]);
            if (i < parts.length - 1) kept.append('\n');
        }
        first.setText(kept.toString());
        Log.i(TAG, "EDITOR-REMOVED " + removed);
        captureEdits(boxes, boxNames, boxWas);
        new Thread(this::writeEditorPlan, "editor-plan").start();
    }

    /** The bytes that would be uploaded for the first ticked file, into files/editor-last.txt. */
    private void writeEditorPlan() {
        try {
            ReportEdits.Plan plan = edits.plan(attachments(true, true, true));
            if (plan.send.isEmpty()) {
                Log.i(TAG, "EDITOR-PLAN nothing to send");
                return;
            }
            ReportEdits.Item it = plan.send.get(0);
            byte[] bytes = it.text.getBytes("UTF-8");
            try (java.io.FileOutputStream f = new java.io.FileOutputStream(
                    new java.io.File(getFilesDir(), "editor-last.txt"))) {
                f.write(bytes);
            }
            Log.i(TAG, "EDITOR-PLAN name=" + it.name + " trimmed=" + it.trimmed
                    + " bytes=" + bytes.length + " sha256=" + ReportAttachments.sha256(it.text));
        } catch (Throwable t) {
            Log.i(TAG, "EDITOR-PLAN failed: " + t);
        }
    }

    /** The ticked files, with the whole log behind each one rather than the trimmed copy that
     *  travelled inline. Read only if a sink is going to send them. */
    private java.util.List<ReportUploads.Attachment> attachments(boolean speech, boolean appLog,
                                                                 boolean crash) {
        java.util.List<ReportUploads.Attachment> out = new java.util.ArrayList<>();
        if (speech) out.add(new ReportUploads.Attachment("speech-history.txt", "text/plain",
                this::speechHistoryText));
        if (appLog) out.add(new ReportUploads.Attachment("app-log.txt", "text/plain",
                this::appLogText));
        if (crash) out.add(new ReportUploads.Attachment("crash-log.txt", "text/plain",
                this::crashText));
        return out;
    }

    private void done(String answer, String upload) {
        send.setEnabled(true);
        JSONObject o;
        try {
            o = new JSONObject(answer == null ? "{}" : answer);
        } catch (Exception e) {
            o = new JSONObject();
        }
        String ref = o.optString("ref", "");
        if (!ref.isEmpty()) {
            String message = getString(R.string.report_filed_message, ref);
            // What arrived and what did not, in the same breath as "filed": the person is reporting
            // a fault, and a log that quietly stayed on the phone changes what they are reporting.
            if (upload != null && !upload.isEmpty()) message = message + "\n\n" + upload;
            status.setText(message);
            // The marker line is what a device test reads back from the log to prove a report
            // really reached the tracker, not just that the screen said so.
            Log.i(TAG, "REPORT-REF: " + ref + " kind=" + kind);
            writeOutcome("REF=" + ref + " kind=" + kind);
            if (!upload.isEmpty()) writeOutcome("UPLOAD=" + upload);
            // Remembered so the list can tell "nothing filed yet" from a token that went away.
            DeviceToken.noteFiled(this, ref);
            new AlertDialog.Builder(this)
                    .setTitle(getString(R.string.report_filed_title))
                    .setMessage(message)
                    .setPositiveButton(android.R.string.ok, (d, w) -> finish())
                    .setNeutralButton(getString(R.string.report_see_mine), (d, w) -> {
                        startActivity(new android.content.Intent(this, ReportsActivity.class));
                        finish();
                    })
                    .setCancelable(false)
                    .show();
            return;
        }
        String error = o.optString("error", getString(R.string.report_failed_message));
        status.setText(error);
        // A failed report leaves a line too: a device test that only sees silence cannot tell a
        // slow start from a refusal.
        Log.i(TAG, "REPORT-FAILED: " + error);
        writeOutcome("ERROR=" + error);
        new AlertDialog.Builder(this)
                .setTitle(getString(R.string.report_failed_title))
                .setMessage(error)
                .setPositiveButton(android.R.string.ok, null)
                .show();
    }
}
