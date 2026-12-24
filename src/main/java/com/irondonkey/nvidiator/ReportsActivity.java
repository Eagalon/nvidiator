// Nvidiator Android: My reports - the tickets this phone filed, and where they stand.
// A report used to end at the reference on the screen. Now the app knows which tickets are its
// own (it files them with this phone's token), so a person can come back and see the status of
// each one and open it to read the thread.
// The list is buttons, one per ticket, because that is what a screen reader reads best: the
// reference, the subject, the status and how many replies, in one line, newest first.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.util.Log;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

public class ReportsActivity extends Activity {
    private static final String TAG = "NvidiatorReports";

    private LinearLayout list;
    private TextView status;
    private Button again;
    private boolean loading;
    private boolean loaded;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        LinearLayout col = Ui.page(this, getString(R.string.reports_title));
        Ui.text(this, col, getString(R.string.reports_intro));
        status = Ui.text(this, col, "");
        list = new LinearLayout(this);
        list.setOrientation(LinearLayout.VERTICAL);
        col.addView(list, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));
        again = Ui.button(this, col, getString(R.string.reports_check_again), v -> load(false));
        Ui.button(this, col, UiText.get(this, "close"), v -> finish());
        load(false);
    }

    @Override
    protected void onResume() {
        super.onResume();
        // Coming back from a ticket: its status may have changed while it was open.
        if (loaded && !loading) load(false);
    }

    /** Reads this phone's tickets. `second` is true on the second attempt after the door said the
     *  token is not recognised, so a rotated token cannot loop. */
    private void load(boolean second) {
        loading = true;
        this.again.setEnabled(false);
        list.removeAllViews();
        status.setText(getString(R.string.reports_loading));
        new Thread(() -> {
            String token = DeviceToken.ensure(this);
            JSONObject answer;
            if (token.isEmpty()) {
                answer = new JSONObject();
                try {
                    // The door's own sentence when it gave one: a device the owner removed has
                    // something the person can act on, and a generic line would hide it.
                    String why = DeviceToken.lastError();
                    answer.put("error", why.isEmpty() ? getString(R.string.reports_not_registered) : why);
                } catch (Exception ignored) {
                }
            } else {
                answer = parse(PyNet.call("nvidiator.ticketClient", "ticketsJson",
                        BuildConfig.INGEST_ENDPOINT, token));
            }
            final JSONObject result = answer;
            runOnUiThread(() -> show(result, second));
        }).start();
    }

    private void show(JSONObject o, boolean second) {
        loading = false;
        loaded = true;
        again.setEnabled(true);
        String error = o.optString("error", "");
        boolean needRegister = o.optBoolean("register", false);
        int count = o.optInt("count", -1);
        // An empty list on a phone that has filed reports means the token is gone, not that the
        // reports are: the door says so by answering with nothing rather than an error.
        boolean lost = count == 0 && DeviceToken.filedCount(this) > 0;
        if (!second && (needRegister || lost)) {
            Log.i(TAG, "device token refused or lost, registering again");
            DeviceToken.clear(this);
            load(true);
            return;
        }
        if (!error.isEmpty()) {
            status.setText(error);
            Ui.speak(error);
            return;
        }
        if (count <= 0) {
            status.setText(ReportText.emptyLine());
            Ui.speak(ReportText.emptyLine());
            return;
        }
        status.setText(ReportText.summaryLine(count));
        Ui.speak(ReportText.summaryLine(count));
        JSONArray tickets = o.optJSONArray("tickets");
        if (tickets == null) return;
        for (int i = 0; i < tickets.length(); i++) {
            JSONObject t = tickets.optJSONObject(i);
            if (t == null) continue;
            final String ref = t.optString("ref", "");
            String label = ReportText.ticketLabel(ref, t.optString("subject", ""),
                    t.optString("status", ""), t.optInt("replies", 0));
            Ui.button(this, list, label, v -> open(ref));
        }
    }

    private void open(String ref) {
        if (ref == null || ref.isEmpty()) return;
        Intent i = new Intent(this, TicketActivity.class);
        i.putExtra(TicketActivity.EXTRA_REF, ref);
        startActivity(i);
    }

    private static JSONObject parse(String answer) {
        try {
            return new JSONObject(answer == null || answer.isEmpty() ? "{}" : answer);
        } catch (Exception e) {
            return new JSONObject();
        }
    }
}
