// Nvidiator Android: About and License.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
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
        Ui.button(this, col, getString(R.string.update_check), v -> startActivity(new Intent(this, UpdateActivity.class)));
        Ui.button(this, col, UiText.get(this, "close"), v -> finish());
    }
}
