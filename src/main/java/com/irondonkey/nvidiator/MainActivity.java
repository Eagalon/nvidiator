// Nvidiator Android: the app's opening screen. Explains the safety steps before the screen
// reader is turned on, and opens Android's accessibility settings.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.util.ArrayList;
import java.util.List;

public class MainActivity extends Activity {
    private TextView status;
    private android.widget.Button updateButton;
    private LinearLayout column;
    /** The package older builds of this app used, and the original Nvidiator still uses. */
    static final String OLD_PACKAGE = "com.irondonkey.nvidiator";
    /** Set when the notice about an older Nvidiator was shown, so the startup speech says it too. */
    private String oldAppNotice;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        LinearLayout col = Ui.page(this, getString(R.string.app_name));
        column = col;
        Ui.text(this, col, getString(R.string.main_intro));
        maybeNoticeOldApp(col);
        status = Ui.text(this, col, "");
        Ui.heading(this, col, getString(R.string.safety_heading), 20);
        Ui.text(this, col, getString(R.string.safety_text));
        Ui.button(this, col, getString(R.string.open_a11y_settings), v ->
                startActivity(new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)));
        Ui.button(this, col, getString(R.string.tutorial_title), v -> startActivity(new Intent(this, TutorialActivity.class)));
        Ui.button(this, col, UiText.get(this, "menuSettings"), v -> startActivity(new Intent(this, SettingsActivity.class)));
        Ui.button(this, col, UiText.get(this, "menuPythonConsole"), v -> startActivity(new Intent(this, PythonConsoleActivity.class)));
        Ui.button(this, col, getString(R.string.switch_from_talkback), v -> {
            if (NvidiatorService.hasSecureSettings(this) && TalkBackSwitch.toNvidiator(this)) {
                status.setText(getString(R.string.switching));
            } else {
                status.setText(getString(R.string.talkback_switch_setup, getPackageName()));
            }
        });
        Ui.heading(this, col, getString(R.string.talkback_heading), 20);
        Ui.text(this, col, getString(R.string.talkback_switch_setup, getPackageName()));
        Ui.button(this, col, UiText.get(this, "menuAbout"), v -> startActivity(new Intent(this, AboutActivity.class)));
        Ui.heading(this, col, UiText.get(this, "menuHelp"), 20);
        Ui.button(this, col, getString(R.string.reports_title), v ->
                startActivity(new Intent(this, ReportsActivity.class)));
        Ui.button(this, col, getString(R.string.menu_report_bug), v -> openReport("bug"));
        Ui.button(this, col, getString(R.string.menu_send_feedback), v -> openReport("feedback"));
        Ui.button(this, col, getString(R.string.update_check), v -> startActivity(new Intent(this, UpdateActivity.class)));
        askAddOnPermissions();
        maybeShowChangelog();
        maybeCheckForUpdates();
        maybeSpeakStartup();
    }

    /** The two ways to tell the app something. Both land on the same screen, one field apart. */
    private void openReport(String kind) {
        Intent i = new Intent(this, ReportActivity.class);
        i.putExtra(ReportActivity.EXTRA_KIND, kind);
        i.putExtra(ReportActivity.EXTRA_SCREEN, getString(R.string.app_name) + ", main screen");
        startActivity(i);
    }

    /**
     * A check on launch, at most every six hours, so an update is noticed without nagging. It is
     * silent when there is nothing, and when there is something it adds one button to this screen
     * and says so. A version the person skipped is not shown again; the next one is.
     */
    private void maybeCheckForUpdates() {
        long last = 0, lastTry = 0;
        try {
            last = Long.parseLong(Prefs.s(this, Updater.LAST_CHECK, "0"));
            lastTry = Long.parseLong(Prefs.s(this, Updater.LAST_TRY, "0"));
        } catch (Exception ignored) {
        }
        if (!LaunchGate.shouldCheck(System.currentTimeMillis(), last, lastTry)) return;
        new Thread(() -> {
            org.json.JSONObject o = Updater.check(this);
            String state = o.optString("state", UpdateAnswer.UNREADABLE);
            // What the launch check actually got, said once, so a device test can tell a check
            // that ran from one that could not - and so a person reading a log can see why
            // nothing was offered.
            android.util.Log.i("NvidiatorLaunch", "LAUNCH-CHECK: asked, state=" + state);
            // Only a check that actually ran counts as one, which is the rule the update screen
            // already keeps (UpdateActivity). Recording it before the check meant a check that
            // could not run - the usual case when GitHub rate-limits the address - silenced the
            // next six hours, so the person saw nothing and nothing told them why.
            // The attempt is recorded whatever came of it, so a check that could not run is retried
            // in twenty minutes rather than on every launch. Only a check that really ran is
            // recorded as one, which is what keeps the six hours honest.
            Prefs.put(this, Updater.LAST_TRY, String.valueOf(System.currentTimeMillis()));
            if (LaunchGate.stampsRun(state)) {
                Prefs.put(this, Updater.LAST_CHECK, String.valueOf(System.currentTimeMillis()));
            }
            runOnUiThread(() -> showUpdate(o));
        }).start();
    }

    private void showUpdate(org.json.JSONObject o) {
        if (o == null || !o.optBoolean("available", false)) return;
        String version = o.optString("version", "");
        if (version.isEmpty() || Updater.dismissed(this, version)) return;
        if (updateButton == null) {
            updateButton = Ui.button(this, column, "", v ->
                    startActivity(new Intent(this, UpdateActivity.class)));
            updateButton.setVisibility(android.widget.Button.GONE);
        }
        updateButton.setText(getString(R.string.update_available_button, version));
        updateButton.setVisibility(android.widget.Button.VISIBLE);
        Ui.speak(getString(R.string.update_available_button, version));
    }

    /** When the app is updated, the changelog shows once. A first install shows nothing: there is
     *  no previous version to catch up on, and a brand-new user should not meet the whole changelog,
     *  including entries from before this app existed, stacked above two permission dialogs. */
    private void maybeShowChangelog() {
        String current;
        try { current = getPackageManager().getPackageInfo(getPackageName(), 0).versionName; }
        catch (Exception e) { return; }
        if (current == null) return;
        String previous = Prefs.s(this, "lastChangelog", "");
        Prefs.put(this, "lastChangelog", current);
        if (previous.isEmpty() || previous.equals(current)) return;
        new AlertDialog.Builder(this)
                .setTitle(getString(R.string.changelog_title, getString(R.string.app_version_label)))
                .setMessage(getString(R.string.changelog_text))
                .setPositiveButton(android.R.string.ok, null)
                .show();
    }

    /** Opening a .nvda-addon file from a file manager lands here: confirm and install it. */
    private void handleIncomingAddon(Intent i) {
        if (i == null || i.getData() == null) return;
        if (!Intent.ACTION_VIEW.equals(i.getAction())) return;
        android.net.Uri uri = i.getData();
        String name = uri.getLastPathSegment() == null ? "" : uri.getLastPathSegment();
        if (!name.toLowerCase(java.util.Locale.ROOT).endsWith(".nvda-addon")) {
            // Some file managers label everything octet-stream; only accept what looks right.
            return;
        }
        java.io.File f = new java.io.File(getCacheDir(), "incoming.nvda-addon");
        try (java.io.InputStream in = getContentResolver().openInputStream(uri);
             java.io.OutputStream out = new java.io.FileOutputStream(f)) {
            if (in == null) throw new java.io.IOException("no stream");
            byte[] buf = new byte[65536];
            int n;
            while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
        } catch (Exception e) {
            new AlertDialog.Builder(this).setTitle(t("installTitle")).setMessage(getString(R.string.addon_open_failed)).setPositiveButton(android.R.string.ok, null).show();
            return;
        }
        NvdaPy.ensure(this);
        org.json.JSONObject info;
        try { info = Addons.bundleInfo(f.getAbsolutePath()); }
        catch (Throwable e) {
            new AlertDialog.Builder(this).setTitle(t("installTitle")).setMessage(getString(R.string.addon_open_invalid)).setPositiveButton(android.R.string.ok, null).show();
            return;
        }
        String summary = info.optString("summary", name);
        String version = info.optString("version", "");
        new AlertDialog.Builder(this)
                .setTitle(t("installTitle"))
                .setMessage(getString(R.string.addon_open_confirm, summary, version))
                .setPositiveButton(t("yes"), (d, w) -> new Thread(() -> {
                    try {
                        String result = Addons.install(f.getAbsolutePath());
                        runOnUiThread(() -> new AlertDialog.Builder(this)
                                .setTitle(t("installTitle"))
                                .setMessage(getString(result.startsWith("error") ? R.string.addon_open_failed : R.string.addon_open_done))
                                .setPositiveButton(android.R.string.ok, null)
                                .show());
                        if (!result.startsWith("error") && NvidiatorService.get() != null) NvidiatorService.restartAddons();
                    } catch (Throwable e2) {
                        runOnUiThread(() -> new AlertDialog.Builder(this).setTitle(t("installTitle")).setMessage(getString(R.string.addon_open_failed)).setPositiveButton(android.R.string.ok, null).show());
                    }
                }).start())
                .setNegativeButton(t("no"), null)
                .show();
    }

    private String t(String k) { return UiText.get(this, k); }

    /** The permissions add-ons ask for (microphone, Bluetooth audio, notifications), once. */
    private void askAddOnPermissions() {
        if (Build.VERSION.SDK_INT < 23) return;
        String[] all = {Manifest.permission.RECORD_AUDIO,
                Manifest.permission.BLUETOOTH_CONNECT,
                Manifest.permission.POST_NOTIFICATIONS};
        List<String> need = new ArrayList<>();
        for (String p : all) {
            if (p.equals(Manifest.permission.POST_NOTIFICATIONS) && Build.VERSION.SDK_INT < 33) continue;
            if (p.equals(Manifest.permission.BLUETOOTH_CONNECT) && Build.VERSION.SDK_INT < 31) continue;
            if (checkSelfPermission(p) != PackageManager.PERMISSION_GRANTED) need.add(p);
        }
        if (need.isEmpty()) return;
        new AlertDialog.Builder(this)
                .setTitle(R.string.perm_title)
                .setMessage(R.string.perm_message)
                .setPositiveButton(R.string.perm_allow,
                        (d, w) -> requestPermissions(need.toArray(new String[0]), 42))
                .setNegativeButton(R.string.perm_later, null)
                .show();
    }

    @Override
    protected void onResume() {
        super.onResume();
        boolean on = NvidiatorService.get() != null;
        status.setText(getString(on ? R.string.status_on : R.string.status_off));
        if (StartupSpeech.shouldStop(readerRunning())) stopStartupSpeech();
    }

    @Override
    protected void onDestroy() {
        stopStartupSpeech();
        super.onDestroy();
    }

    // --- speaking before the reader is on ---------------------------------------------------
    //
    // Nothing in this app says anything until the accessibility service is running, and turning
    // that service on means walking Android Settings, which needs a screen reader. Someone with
    // no reader installed therefore cannot get in at all. While the service is off, the main
    // screen says one line with Android's own text-to-speech - what this screen is, and the first
    // thing to do - and stops as soon as the reader starts, so the two never talk over each other.
    // The pattern is the one BrailleImeService and the boot-screen voice already use.

    private android.speech.tts.TextToSpeech startupTts;
    private boolean startupSpoken;

    /** Whether the reader is running: enabled in Settings, or alive in this process. */
    private boolean readerRunning() {
        if (NvidiatorService.get() != null) return true;
        String enabled = android.provider.Settings.Secure.getString(getContentResolver(),
                android.provider.Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES);
        if (enabled == null) return false;
        String me = getPackageName() + "/" + NvidiatorService.class.getName();
        for (String part : enabled.split(":")) {
            if (part.trim().equalsIgnoreCase(me)) return true;
        }
        return false;
    }

    /**
     * Older builds of this app used com.irondonkey.nvidiator, and so does the original Nvidiator.
     * When one of those is still on the phone the person has two apps with the same name, and only
     * this one can update itself. So it is said once, with the package named, on this screen and in
     * the startup speech. Nothing is marked as seen when the older app is absent, so a person who
     * installs it later still hears about it.
     */
    private void maybeNoticeOldApp(LinearLayout col) {
        if (Prefs.b(this, Prefs.OLD_APP_NOTICE, false)) return;
        try {
            getPackageManager().getPackageInfo(OLD_PACKAGE, 0);
        } catch (Exception notInstalled) {
            return;
        }
        Prefs.put(this, Prefs.OLD_APP_NOTICE, true);
        oldAppNotice = getString(R.string.old_app_notice, OLD_PACKAGE);
        Ui.text(this, col, oldAppNotice);
    }

    private void maybeSpeakStartup() {
        if (!StartupSpeech.shouldSpeak(readerRunning(), true, Prefs.speakBeforeReader(this))) return;
        if (!StartupSpeech.shouldSpeakAgain(startupSpoken, readerRunning())) return;
        try {
            startupTts = new android.speech.tts.TextToSpeech(this, status -> {
                if (status != android.speech.tts.TextToSpeech.SUCCESS || startupTts == null) {
                    // No usable voice on this phone: the screen is silent, as it was before.
                    startupTts = null;
                    return;
                }
                if (!StartupSpeech.shouldSpeakAgain(startupSpoken, readerRunning())) return;
                startupSpoken = true;
                String line = StartupSpeech.line(getString(R.string.startup_speak_status),
                        getString(R.string.startup_speak_action));
                // The one thing this screen has to say that is not about the reader: another app
                // with this name is on the phone.
                if (oldAppNotice != null) line = line + " " + oldAppNotice;
                startupTts.speak(line, android.speech.tts.TextToSpeech.QUEUE_FLUSH, null, "startup");
            });
        } catch (Throwable t) {
            startupTts = null;
        }
    }

    private void stopStartupSpeech() {
        if (startupTts == null) return;
        try {
            startupTts.stop();
            startupTts.shutdown();
        } catch (Throwable ignored) {
        }
        startupTts = null;
    }
}
