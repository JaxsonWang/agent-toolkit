package dev.jaxson.adbcontrol.companion;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.net.Uri;
import android.os.Binder;
import android.os.Bundle;

public final class PairingProvider extends ContentProvider {
    private static final int ROOT_UID = 0;
    private static final int SHELL_UID = 2000;

    @Override
    public boolean onCreate() {
        Context context = getContext();
        if (context != null) {
            CompanionServer.start(context);
        }
        return true;
    }

    @Override
    public Bundle call(String method, String arg, Bundle extras) {
        Bundle result = new Bundle();
        int caller = Binder.getCallingUid();
        if (caller != SHELL_UID && caller != ROOT_UID) {
            result.putBoolean("paired", false);
            result.putString("code", "CALLER_NOT_ADB_SHELL");
            return result;
        }
        if (!"pair".equals(method)) {
            result.putBoolean("paired", false);
            result.putString("code", "UNKNOWN_METHOD");
            return result;
        }
        Context context = getContext();
        boolean paired = context != null && AuthStore.pair(context, arg);
        result.putBoolean("paired", paired);
        result.putString("code", paired ? "PAIRED" : "PAIRING_REJECTED");
        return result;
    }

    @Override
    public Cursor query(
            Uri uri,
            String[] projection,
            String selection,
            String[] selectionArgs,
            String sortOrder) {
        return null;
    }

    @Override
    public String getType(Uri uri) {
        return null;
    }

    @Override
    public Uri insert(Uri uri, ContentValues values) {
        return null;
    }

    @Override
    public int delete(Uri uri, String selection, String[] selectionArgs) {
        return 0;
    }

    @Override
    public int update(Uri uri, ContentValues values, String selection, String[] selectionArgs) {
        return 0;
    }
}
