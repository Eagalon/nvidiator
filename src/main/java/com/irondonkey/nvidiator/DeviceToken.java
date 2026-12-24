// Nvidiator Android: which phone this is, as far as the tracker is concerned.
// A report used to be filed with one shared key that every APK carries, so the tracker could not
// tell whose report it was and the app could not ask for "my reports". Now the app makes a random
// install id on first run, registers it once, and keeps the token the door answers with. Reports
// carry the token, and the token is what the ticket list is read with. Registering again with the
// same install id rotates the token, so it is done on install, after a 401, and never on a launch.
// The token is a secret: it is kept encrypted with a key the Android keystore holds and never
// printed, logged, or put in a URL.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.content.Context;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;
import android.util.Log;

import org.json.JSONObject;

import java.nio.charset.StandardCharsets;
import java.security.KeyStore;
import java.util.UUID;

import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

final class DeviceToken {
    private static final String TAG = "NvidiatorReports";

    /** This installation, made once and kept for its life. Not a device id and not identifying. */
    static final String INSTALL_ID = "installId";
    /** The token, encrypted with the keystore key below. Base64 of the IV and the ciphertext. */
    static final String TOKEN_ENC = "deviceTokenEnc";
    /** The token in the clear, only if the keystore is unusable on this phone. */
    static final String TOKEN_PLAIN = "deviceTokenPlain";
    /** The door's own number for this device, kept so a reply can say which device it came from. */
    static final String DEVICE = "deviceId";
    /** The references this app has filed, so a list that comes back empty can be told from a
     *  list that is empty because the token was revoked. */
    static final String FILED = "filedRefs";

    /** Why the last registration did not work, in the door's own words when it sent any. Shown to
     *  the person instead of a generic line, because "this device was removed; the owner has to
     *  allow it again" is something they can act on and "not registered" is not. */
    private static volatile String lastError = "";

    /** One registration at a time, and the second caller waits for the first's answer instead of
     *  starting its own. The app registers on install and again on the first call that needs a
     *  token; without this, both ran at once, both found no token, and both registered - two
     *  registrations milliseconds apart, the second rotating the token the first had just been
     *  given, and two counts against the door's five an hour for that install id. */
    private static final Object LOCK = new Object();

    private static final String KEYSTORE = "AndroidKeyStore";
    private static final String ALIAS = "nvidiator-device-token";
    private static final String TRANSFORM = "AES/GCM/NoPadding";
    private static final int IV_BYTES = 12;

    private DeviceToken() {}

    /** The install id, made on first use and kept. Never a serial, never an Android id. */
    static synchronized String installId(Context c) {
        String id = Prefs.s(c, INSTALL_ID, "");
        if (id != null && !id.isEmpty()) return id;
        id = UUID.randomUUID().toString();
        Prefs.put(c, INSTALL_ID, id);
        return id;
    }

    /** This phone's token, or "" when it has none (never registered, or the keystore lost it). */
    static String token(Context c) {
        String enc = Prefs.s(c, TOKEN_ENC, "");
        if (enc != null && !enc.isEmpty()) {
            String clear = decrypt(enc);
            if (clear != null && !clear.isEmpty()) return clear;
            // The key is gone (a restore, or the phone's lock screen was reset). The token cannot
            // be read again, so it is dropped and registering again replaces it.
            Prefs.put(c, TOKEN_ENC, "");
            return "";
        }
        String plain = Prefs.s(c, TOKEN_PLAIN, "");
        return plain == null ? "" : plain;
    }

    static void save(Context c, String token, int deviceId) {
        if (token == null || token.isEmpty()) return;
        String enc = encrypt(token);
        if (enc != null) {
            Prefs.put(c, TOKEN_ENC, enc);
            Prefs.put(c, TOKEN_PLAIN, "");
        } else {
            // No usable keystore: the token is still worth keeping in the app's private settings
            // rather than losing the person's ticket list. It is written down in docs/my-reports.md.
            Prefs.put(c, TOKEN_PLAIN, token);
            Prefs.put(c, TOKEN_ENC, "");
        }
        if (deviceId > 0) Prefs.put(c, DEVICE, deviceId);
    }

    static void clear(Context c) {
        Prefs.put(c, TOKEN_ENC, "");
        Prefs.put(c, TOKEN_PLAIN, "");
        Prefs.put(c, DEVICE, 0);
    }

    /** The token to use: the one kept, or a fresh one from registering. "" if that failed too.
     *  Blocks on the network, so call it off the main thread. One at a time: a caller that
     *  arrives while a registration is in flight waits for it and takes its answer. */
    static String ensure(Context c) {
        synchronized (LOCK) {
            String t = token(c);
            if (!t.isEmpty()) return t;
            return registerLocked(c);
        }
    }

    /** Registers this installation and keeps the token. "" when it did not work, in which case
     *  the app still files reports through the shared key. Blocks: call off the main thread.
     *  Called for a 401 as well as on install, so it takes the same lock ensure() does. */
    static String register(Context c) {
        synchronized (LOCK) {
            return registerLocked(c);
        }
    }

    private static String registerLocked(Context c) {
        try {
            NvdaPy.ensure(c);
            String answer = PyNet.call("nvidiator.ticketClient", "registerJson",
                    BuildConfig.INGEST_ENDPOINT, BuildConfig.INGEST_KEY, installId(c));
            JSONObject o;
            try {
                o = new JSONObject(answer == null ? "{}" : answer);
            } catch (Exception e) {
                o = new JSONObject();
            }
            String token = o.optString("token", "");
            if (token.isEmpty()) {
                // Never the token in a log line, and there is none here to log: only the reason.
                lastError = o.optString("error", "");
                Log.w(TAG, "register failed: " + (lastError.isEmpty() ? "no answer" : lastError));
                return "";
            }
            lastError = "";
            save(c, token, o.optInt("device_id", 0));
            Log.i(TAG, "REGISTERED device=" + o.optInt("device_id", 0));
            return token;
        } catch (Throwable t) {
            Log.w(TAG, "register failed", t);
            lastError = "";
            return "";
        }
    }

    /** Why the last registration failed, or "" when it has not, or when the door said nothing. */
    static String lastError() {
        return lastError;
    }

    /** Remembers a reference this app filed, so "nothing filed yet" can be told from a revoked
     *  token that answers with an empty list. */
    static void noteFiled(Context c, String ref) {
        if (ref == null || ref.isEmpty()) return;
        java.util.Set<String> kept = Prefs.get(c).getStringSet(FILED, null);
        java.util.Set<String> refs = new java.util.LinkedHashSet<>(
                kept == null ? java.util.Collections.<String>emptySet() : kept);
        refs.add(ref);
        Prefs.get(c).edit().putStringSet(FILED, refs).apply();
    }

    static int filedCount(Context c) {
        java.util.Set<String> refs = Prefs.get(c).getStringSet(FILED, null);
        return refs == null ? 0 : refs.size();
    }

    // --- the keystore -----------------------------------------------------------------------

    private static SecretKey key() throws Exception {
        KeyStore ks = KeyStore.getInstance(KEYSTORE);
        ks.load(null);
        java.security.Key existing = ks.getKey(ALIAS, null);
        if (existing instanceof SecretKey) return (SecretKey) existing;
        KeyGenerator gen = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, KEYSTORE);
        gen.init(new KeyGenParameterSpec.Builder(ALIAS,
                KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setKeySize(256)
                .build());
        return gen.generateKey();
    }

    /** The token encrypted, as base64 of the IV followed by the ciphertext, or null. */
    private static String encrypt(String clear) {
        try {
            Cipher c = Cipher.getInstance(TRANSFORM);
            c.init(Cipher.ENCRYPT_MODE, key());
            byte[] iv = c.getIV();
            byte[] body = c.doFinal(clear.getBytes(StandardCharsets.UTF_8));
            byte[] all = new byte[iv.length + body.length];
            System.arraycopy(iv, 0, all, 0, iv.length);
            System.arraycopy(body, 0, all, iv.length, body.length);
            return Base64.encodeToString(all, Base64.NO_WRAP);
        } catch (Throwable t) {
            Log.w(TAG, "token could not be encrypted: " + t.getClass().getSimpleName());
            return null;
        }
    }

    private static String decrypt(String stored) {
        try {
            byte[] all = Base64.decode(stored, Base64.NO_WRAP);
            if (all.length <= IV_BYTES) return null;
            byte[] iv = new byte[IV_BYTES];
            System.arraycopy(all, 0, iv, 0, IV_BYTES);
            byte[] body = new byte[all.length - IV_BYTES];
            System.arraycopy(all, IV_BYTES, body, 0, body.length);
            Cipher c = Cipher.getInstance(TRANSFORM);
            c.init(Cipher.DECRYPT_MODE, key(), new GCMParameterSpec(128, iv));
            return new String(c.doFinal(body), StandardCharsets.UTF_8);
        } catch (Throwable t) {
            Log.w(TAG, "token could not be read back: " + t.getClass().getSimpleName());
            return null;
        }
    }
}
