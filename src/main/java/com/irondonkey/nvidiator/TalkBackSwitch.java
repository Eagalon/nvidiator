// Nvidiator Android: swapping between Nvidiator and TalkBack.
// Needs the WRITE_SECURE_SETTINGS permission, which only adb can grant:
//   adb shell pm grant com.irondonkey.nvidiator android.permission.WRITE_SECURE_SETTINGS
// Without it, Nvidiator turns itself off and the user turns TalkBack on with the shortcut.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.accessibilityservice.AccessibilityServiceInfo;
import android.content.ComponentName;
import android.content.Context;
import android.provider.Settings;
import android.util.Log;
import android.view.accessibility.AccessibilityManager;

import java.util.ArrayList;
import java.util.List;

public final class TalkBackSwitch {
    private TalkBackSwitch() {}

    private static List<String> installed(Context c) {
        List<String> out = new ArrayList<>();
        AccessibilityManager am = (AccessibilityManager) c.getSystemService(Context.ACCESSIBILITY_SERVICE);
        if (am == null) return out;
        for (AccessibilityServiceInfo s : am.getInstalledAccessibilityServiceList()) out.add(full(s.getId()));
        return out;
    }

    /** "pkg/.Service" and "pkg/pkg.Service" are the same service: always the long form here. */
    private static String full(String id) {
        ComponentName cn = id == null ? null : ComponentName.unflattenFromString(id);
        return cn == null ? id : cn.flattenToString();
    }

    private static List<String> enabled(Context c) {
        List<String> out = new ArrayList<>();
        for (String s : split(NvidiatorService.enabledServices(c))) out.add(full(s));
        return out;
    }

    private static List<String> split(String s) {
        List<String> out = new ArrayList<>();
        if (s == null) return out;
        for (String p : s.split(":")) if (!p.trim().isEmpty()) out.add(p.trim());
        return out;
    }

    private static boolean write(Context c, List<String> out) {
        if (!NvidiatorService.hasSecureSettings(c)) return false;
        try {
            Settings.Secure.putString(c.getContentResolver(), Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES, String.join(":", out));
            Settings.Secure.putInt(c.getContentResolver(), Settings.Secure.ACCESSIBILITY_ENABLED, 1);
            return true;
        } catch (Exception e) {
            Log.e("Nvidiator", "swap", e);
            return false;
        }
    }

    /** Turns Nvidiator off and TalkBack on. */
    public static boolean toTalkBack(Context c) {
        String back = ReaderSwitch.back(Prefs.s(c, Prefs.LAST_TALKBACK, null), installed(c));
        if (back == null) return false;
        List<String> out = enabled(c);
        out.remove(NvidiatorService.self(c).flattenToString());
        if (!out.contains(back)) out.add(back);
        return write(c, out);
    }

    /** Turns TalkBack off and Nvidiator on. */
    public static boolean toNvidiator(Context c) {
        List<String> on = enabled(c);
        for (String s : on) {
            if (ReaderSwitch.isTalkBack(s)) Prefs.get(c).edit().putString(Prefs.LAST_TALKBACK, s).apply();
        }
        return write(c, ReaderSwitch.toSelf(on, NvidiatorService.self(c).flattenToString()));
    }
}
