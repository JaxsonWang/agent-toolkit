package dev.jaxson.adbcontrol.companion;

import android.content.Context;
import android.content.SharedPreferences;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;

final class AuthStore {
    private static final String KEY_TOKEN = "token";
    private static final String PREFS = "paired_host";

    private AuthStore() {}

    static synchronized boolean authorize(Context context, String token) {
        if (!valid(token)) {
            return false;
        }
        String existing = preferences(context).getString(KEY_TOKEN, "");
        return existing != null
                && !existing.isEmpty()
                && MessageDigest.isEqual(
                        existing.getBytes(StandardCharsets.UTF_8),
                        token.getBytes(StandardCharsets.UTF_8));
    }

    static synchronized boolean pair(Context context, String token) {
        if (!valid(token)) {
            return false;
        }
        String existing = preferences(context).getString(KEY_TOKEN, "");
        if (existing != null && !existing.isEmpty()) {
            return MessageDigest.isEqual(
                    existing.getBytes(StandardCharsets.UTF_8),
                    token.getBytes(StandardCharsets.UTF_8));
        }
        return preferences(context).edit().putString(KEY_TOKEN, token).commit();
    }

    static synchronized void reset(Context context) {
        preferences(context).edit().clear().apply();
    }

    static boolean hasPairedHost(Context context) {
        String token = preferences(context).getString(KEY_TOKEN, "");
        return token != null && !token.isEmpty();
    }

    private static SharedPreferences preferences(Context context) {
        return context.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    static boolean valid(String token) {
        return token != null && token.length() >= 32 && token.length() <= 256;
    }
}
