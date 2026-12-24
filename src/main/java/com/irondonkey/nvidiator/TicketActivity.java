// Nvidiator Android: one report, with its whole thread, and a box to add a reply.
// What the person filed, where it stands, and every reply with who wrote it and when - read from
// the tracker through this phone's own token, so nothing from another phone can arrive here.
// A reply can be sent while the ticket is open. The moment the ticket is fixed or closed the
// composer closes and the door's own sentence takes its place, with the typed text kept so it can
// become a new report instead of being lost.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.text.InputType;
import android.util.Log;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

public class TicketActivity extends Activity {
    static final String EXTRA_REF = "ref";

    private static final String TAG = "NvidiatorReports";

    private String ref = "";
    private LinearLayout body;
    private TextView status;
    private EditText replyBox;
    private Button replySend;
    private TextView replyStatus;

    private JSONObject ticket;
    /** What the person has typed and not sent, kept across a reload and across a closed ticket. */
    private String pendingReply = "";
    private String serverHint = "";
    private boolean retried;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        String r = getIntent().getStringExtra(EXTRA_REF);
        if (r != null) ref = r.trim();
        LinearLayout col = Ui.page(this, getString(R.string.ticket_title));
        status = Ui.text(this, col, "");
        body = new LinearLayout(this);
        body.setOrientation(LinearLayout.VERTICAL);
        col.addView(body, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));
        Ui.button(this, col, UiText.get(this, "close"), v -> finish());
        if (ref.isEmpty()) {
            status.setText(getString(R.string.ticket_no_ref));
            return;
        }
        load();
    }

    private void load() {
        status.setText(getString(R.string.ticket_loading));
        new Thread(() -> {
            String token = DeviceToken.ensure(this);
            JSONObject answer = token.isEmpty()
                    ? error(notRegistered())
                    : parse(PyNet.call("nvidiator.ticketClient", "threadJson",
                            BuildConfig.INGEST_ENDPOINT, token, ref));
            runOnUiThread(() -> show(answer));
        }).start();
    }

    private void show(JSONObject o) {
        String error = o.optString("error", "");
        if (!error.isEmpty()) {
            if (o.optBoolean("register", false) && !retried) {
                retried = true;
                DeviceToken.clear(this);
                load();
                return;
            }
            if (o.optBoolean("missing", false)) {
                // The door answers the same way for a ref that never existed and one that belongs
                // to another phone, so this is the only honest thing to say.
                error = getString(R.string.ticket_missing, ref);
            }
            status.setText(error);
            Ui.speak(error);
            return;
        }
        status.setText("");
        render(o);
    }

    /** Draws the ticket from what the door sent. Called again after a reply, so the thread the
     *  person sees is the thread the server has. */
    private void render(JSONObject t) {
        ticket = t;
        String state = t.optString("status", "");
        body.removeAllViews();
        Ui.heading(this, body, ref, 20);
        String subject = t.optString("subject", "");
        if (!subject.isEmpty()) Ui.heading(this, body, subject, 18);
        String stateLine = ReportText.statusLine(state);
        if (!stateLine.isEmpty()) Ui.text(this, body, stateLine);
        String filed = ReportText.filedLine(t.optString("filed_at", ""));
        if (!filed.isEmpty()) Ui.text(this, body, filed);

        String text = t.optString("body", "");
        if (!text.isEmpty()) {
            Ui.heading(this, body, getString(R.string.ticket_what_you_sent), 18);
            Ui.text(this, body, text);
        }

        Ui.heading(this, body, getString(R.string.ticket_replies), 18);
        JSONArray replies = t.optJSONArray("replies");
        int count = replies == null ? 0 : replies.length();
        if (count == 0) {
            Ui.text(this, body, getString(R.string.ticket_no_replies));
        } else {
            for (int i = 0; i < count; i++) {
                JSONObject r = replies.optJSONObject(i);
                if (r == null) continue;
                String heading = ReportText.replyHeading(r.optString("author", ""),
                        r.optString("from", ""), r.optString("at", ""));
                if (!heading.isEmpty()) Ui.heading(this, body, heading, 16);
                Ui.text(this, body, r.optString("body", ""));
            }
        }
        composer(state);
    }

    /** The box to reply in, or what stands in its place once the ticket is not open. */
    private void composer(String state) {
        replyBox = null;
        replySend = null;
        replyStatus = null;
        Ui.heading(this, body, getString(R.string.ticket_reply_heading), 18);
        if (!ReportText.composerOpen(state)) {
            String hint = ReportText.composerHint(state, serverHint);
            if (!pendingReply.isEmpty()) {
                EditText kept = field(getString(R.string.ticket_reply_label));
                kept.setText(pendingReply);
                kept.setEnabled(false);
                Ui.button(this, body, getString(R.string.ticket_file_new), v -> fileNew());
            }
            if (!hint.isEmpty()) {
                Ui.text(this, body, hint);
                Ui.speak(hint);
            }
            return;
        }
        Ui.text(this, body, getString(R.string.ticket_reply_intro));
        replyBox = field(getString(R.string.ticket_reply_label));
        replyBox.setText(pendingReply);
        replyStatus = Ui.text(this, body, "");
        replySend = Ui.button(this, body, getString(R.string.ticket_send_reply), v -> sendReply());
    }

    private void sendReply() {
        if (replyBox == null) return;
        final String text = replyBox.getText().toString().trim();
        if (text.isEmpty()) {
            if (replyStatus != null) replyStatus.setText(getString(R.string.ticket_reply_empty));
            replyBox.requestFocus();
            return;
        }
        pendingReply = text;
        if (replySend != null) replySend.setEnabled(false);
        if (replyStatus != null) replyStatus.setText(getString(R.string.ticket_replying));
        new Thread(() -> {
            String token = DeviceToken.ensure(this);
            String answer = token.isEmpty()
                    ? error(notRegistered()).toString()
                    : PyNet.call("nvidiator.ticketClient", "noteJson",
                            BuildConfig.INGEST_ENDPOINT, token, ref, text);
            runOnUiThread(() -> replyDone(parse(answer)));
        }).start();
    }

    private void replyDone(JSONObject o) {
        if (o.optBoolean("closed", false)) {
            // The ticket was fixed or closed while this screen was open. Nothing was stored and
            // nothing reached the group; the status and the sentence come from the door.
            serverHint = o.optString("hint", "");
            String state = o.optString("status", "");
            Log.i(TAG, "reply refused, ticket is " + state);
            JSONObject t = ticket == null ? new JSONObject() : ticket;
            try {
                t.put("status", state);
            } catch (Exception ignored) {
            }
            render(t);
            return;
        }
        String error = o.optString("error", "");
        if (!error.isEmpty()) {
            if (o.optBoolean("register", false) && !retried) {
                retried = true;
                DeviceToken.clear(this);
                load();
                return;
            }
            if (replyStatus != null) replyStatus.setText(error);
            if (replySend != null) replySend.setEnabled(true);
            Ui.speak(error);
            return;
        }
        pendingReply = "";
        Ui.speak(getString(R.string.ticket_reply_filed, ref));
        load();
    }

    /** A new report with the text the person had typed into a ticket that closed under them. */
    private void fileNew() {
        Intent i = new Intent(this, ReportActivity.class);
        i.putExtra(ReportActivity.EXTRA_KIND, ticket == null ? "bug" : ticket.optString("kind", "bug"));
        i.putExtra(ReportActivity.EXTRA_SCREEN, getString(R.string.ticket_title) + ", " + ref);
        i.putExtra(ReportActivity.EXTRA_SUBJECT, ticket == null ? "" : ticket.optString("subject", ""));
        i.putExtra(ReportActivity.EXTRA_BODY, pendingReply);
        startActivity(i);
    }

    /** A labelled multi-line field, the same shape as the report screen's. */
    private EditText field(String label) {
        EditText e = new EditText(this);
        e.setHint(label);
        e.setContentDescription(label);
        e.setTextColor(Ui.FG);
        e.setHintTextColor(Ui.DIM);
        e.setTextSize(TypedValue.COMPLEX_UNIT_SP, 18);
        e.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_MULTI_LINE
                | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
        e.setMinLines(3);
        e.setGravity(Gravity.TOP | Gravity.START);
        body.addView(e, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        return e;
    }

    /** The door's own sentence when registration failed with one, else the app's line. */
    private String notRegistered() {
        String why = DeviceToken.lastError();
        return why.isEmpty() ? getString(R.string.reports_not_registered) : why;
    }

    private static JSONObject error(String message) {
        JSONObject o = new JSONObject();
        try {
            o.put("error", message);
        } catch (Exception ignored) {
        }
        return o;
    }

    private static JSONObject parse(String answer) {
        try {
            return new JSONObject(answer == null || answer.isEmpty() ? "{}" : answer);
        } catch (Exception e) {
            return error("The tracker's answer could not be read. Try again in a minute.");
        }
    }
}
