// Nvidiator Android: About and License.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.widget.Button;
import android.widget.LinearLayout;

import java.io.BufferedReader;
import java.io.InputStreamReader;

public class AboutActivity extends Activity {
    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        boolean license = getIntent().getBooleanExtra("license", false);
        if (getIntent().getBooleanExtra("changelog", false)) {
            // NVDA's Help, What's new: the changes in this version.
            LinearLayout col = Ui.page(this, getString(R.string.changelog_title, getString(R.string.app_version_label)));
            Ui.text(this, col, getString(R.string.changelog_text));
            Ui.button(this, col, UiText.get(this, "close"), v -> finish());
            return;
        }
        if (license) {
            LinearLayout col = Ui.page(this, UiText.get(this, "menuLicense"));
            StringBuilder sb = new StringBuilder();
            try (BufferedReader r = new BufferedReader(new InputStreamReader(getAssets().open("COPYING.txt"), "UTF-8"))) {
                String line;
                while ((line = r.readLine()) != null) sb.append(line).append('\n');
            } catch (Exception e) {
                sb.append("GNU General Public License, version 2");
            }
            Ui.text(this, col, sb.toString());
            Ui.button(this, col, UiText.get(this, "close"), v -> finish());
            return;
        }
        LinearLayout col = Ui.page(this, getString(R.string.app_name));
        Ui.text(this, col, getString(R.string.about_text, getString(R.string.app_version_label)));
        String py = NvdaPy.ready() ? getString(R.string.about_python_ok, NvdaPy.locale()) : getString(R.string.about_python_not_started);
        Ui.text(this, col, py);
        // Which update path this install follows, and the way to check it by hand.
        Ui.text(this, col, getString(R.string.update_channel_line, Updater.channelName(this, Updater.channel())));
        // What the channel costs. Said here as well as in the release announcement, because this is
        // the screen someone reads when they wonder which build they are on and how they would
        // leave it.
        Ui.text(this, col, getString(R.string.about_channel_switch));

        // The addresses, as buttons rather than a URL to retype: a blind person cannot check a link
        // by looking at it, so the one place the app points at itself is one tap and a name.
        Ui.heading(this, col, getString(R.string.about_links_heading), 20);
        link(col, R.string.about_open_releases, AboutLinks.RELEASES);
        link(col, R.string.about_open_telegram, AboutLinks.TELEGRAM);
        link(col, R.string.about_open_source, AboutLinks.SOURCE);

        // The rest of what this screen can answer, in the order someone asks it: what changed, what
        // the licence is, and whether this build is current.
        Ui.heading(this, col, getString(R.string.about_more_heading), 20);
        Ui.button(this, col, UiText.get(this, "menuWhatsNew"), v ->
                startActivity(new Intent(this, AboutActivity.class).putExtra("changelog", true)));
        Ui.button(this, col, UiText.get(this, "menuLicense"), v ->
                startActivity(new Intent(this, AboutActivity.class).putExtra("license", true)));
        Ui.button(this, col, getString(R.string.update_check), v -> startActivity(new Intent(this, UpdateActivity.class)));
        Ui.button(this, col, UiText.get(this, "close"), v -> finish());
    }

    /** One address, as a button that says where it goes. */
    private void link(LinearLayout col, int labelId, String url) {
        String label = getString(labelId);
        Button button = Ui.button(this, col, label, v -> open(label, url));
        // The address in the description: TalkBack reads it, and someone who wants it on a
        // computer can write it down without opening anything.
        button.setContentDescription(label + ", " + url);
    }

    /** Open one of the app's own addresses, saying where it is going before it goes. */
    private void open(String label, String url) {
        if (!AboutLinks.openable(url)) {
            // A constant in this app is wrong. Saying so beats a tap that does nothing, and beats
            // handing an address this app did not mean to another app.
            showAddress(label, url, getString(R.string.about_link_bad));
            return;
        }
        // Speaking first matters: the next voice the person hears belongs to another app, and
        // without a word from here it sounds as if the screen closed itself.
        Ui.speak(getString(R.string.about_link_opening, label));
        try {
            Intent i = new Intent(Intent.ACTION_VIEW, Uri.parse(url));
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(i);
        } catch (Throwable t) {
            // No browser, or nothing on this phone claims the address.
            showAddress(label, url, getString(R.string.about_link_failed));
        }
    }

    /** Read the address out, and offer to copy it, when it cannot be opened. */
    private void showAddress(String label, String url, String why) {
        new AlertDialog.Builder(this)
                .setTitle(label)
                .setMessage(why + "\n\n" + url)
                .setPositiveButton(getString(R.string.about_link_copy), (d, w) -> {
                    ClipboardManager cm = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
                    if (cm != null) cm.setPrimaryClip(ClipData.newPlainText(label, url));
                    Ui.speak(getString(R.string.about_link_copied));
                })
                .setNegativeButton(UiText.get(this, "close"), null)
                .show();
    }
}
