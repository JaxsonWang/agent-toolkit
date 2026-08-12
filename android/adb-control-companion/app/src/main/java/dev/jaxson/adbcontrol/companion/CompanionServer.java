package dev.jaxson.adbcontrol.companion;

import android.content.Context;
import android.net.LocalServerSocket;
import android.net.LocalSocket;
import android.util.Log;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.Iterator;
import java.util.LinkedHashSet;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.SynchronousQueue;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import org.json.JSONObject;

final class CompanionServer {
    private static final String TAG = "AdbControlCompanion";
    private static final String CLIENT_FAILURE_LOG_MESSAGE =
            "Companion RPC client failed before a complete response.";
    static final int PROTOCOL_VERSION = 1;
    static final String SOCKET_NAME = "adb-control-companion-v1";
    private static final int MAX_RECENT_REQUEST_IDS = 256;
    private static final int MAX_REQUEST_BYTES = 2 * 1024 * 1024;
    private static final AtomicBoolean STARTED = new AtomicBoolean(false);
    private static final ExecutorService CLIENTS =
            new ThreadPoolExecutor(
                    1, 1, 0L, TimeUnit.MILLISECONDS, new SynchronousQueue<>());
    private static final LinkedHashSet<String> RECENT_REQUEST_IDS = new LinkedHashSet<>();

    private CompanionServer() {}

    static void start(Context context) {
        if (!STARTED.compareAndSet(false, true)) {
            return;
        }
        Context application = context.getApplicationContext();
        Thread server = new Thread(() -> acceptLoop(application), "companion-rpc-server");
        server.setDaemon(true);
        server.start();
    }

    private static void acceptLoop(Context context) {
        try (LocalServerSocket server = new LocalServerSocket(SOCKET_NAME)) {
            while (!Thread.currentThread().isInterrupted()) {
                LocalSocket socket = server.accept();
                try {
                    CLIENTS.execute(() -> handleClient(context, socket));
                } catch (RejectedExecutionException failure) {
                    try {
                        socket.close();
                    } catch (IOException closeFailure) {
                        Log.e(TAG, "Failed to close a rejected Companion client.", closeFailure);
                    }
                }
            }
        } catch (IOException failure) {
            Log.e(TAG, "Companion local socket server stopped.", failure);
            STARTED.set(false);
        }
    }

    private static void handleClient(Context context, LocalSocket socket) {
        try (LocalSocket connection = socket) {
            JSONObject request =
                    new JsonObject(
                            new String(
                                    readLine(connection.getInputStream()),
                                    StandardCharsets.UTF_8));
            JSONObject response = dispatchAuthenticated(context, request);
            connection
                    .getOutputStream()
                    .write((response.toString() + "\n").getBytes(StandardCharsets.UTF_8));
            connection.getOutputStream().flush();
        } catch (Exception failure) {
            Log.e(TAG, clientFailureLogMessage(failure));
        }
    }

    private static JSONObject dispatchAuthenticated(Context context, JSONObject request) {
        int version = request.optInt("protocol_version", 0);
        String requestId = request.optString("request_id", "");
        JsonObject envelope =
                new JsonObject()
                        .put("protocol_version", PROTOCOL_VERSION)
                        .put("request_id", requestId);
        if (version != PROTOCOL_VERSION || requestId.isEmpty()) {
            return envelope
                    .put("ok", false)
                    .put("code", "PROTOCOL_MISMATCH")
                    .put("message", "Unsupported protocol version or missing request_id.");
        }
        if (!AuthStore.authorize(context, request.optString("host_token", ""))) {
            return envelope
                    .put("ok", false)
                    .put(
                            "code",
                            AuthStore.hasPairedHost(context)
                                    ? "AUTH_FAILED"
                                    : "PAIRING_REQUIRED")
                    .put("message", "Pair this Host through the ADB shell-only Provider.");
        }
        if (!RECENT_REQUEST_IDS.add(requestId)) {
            return envelope
                    .put("ok", false)
                    .put("code", "REPLAYED_REQUEST")
                    .put("message", "request_id was already used.");
        }
        while (RECENT_REQUEST_IDS.size() > MAX_RECENT_REQUEST_IDS) {
            RECENT_REQUEST_IDS.remove(RECENT_REQUEST_IDS.iterator().next());
        }

        JSONObject result =
                RpcDispatcher.dispatch(
                        context,
                        request.optString("operation", ""),
                        request.optJSONObject("params") == null
                                ? new JSONObject()
                                : request.optJSONObject("params"));
        if (result.optBoolean("ok")) {
            return envelope.put("ok", true).put("result", result);
        }
        envelope
                .put("ok", false)
                .put("code", result.optString("code", "COMPANION_ACTION_FAILED"))
                .put("message", result.optString("message", "Companion action failed."));
        JSONObject details = failureDetails(result);
        if (details.length() > 0) {
            envelope.put("details", details);
        }
        return envelope;
    }

    static String clientFailureLogMessage(Exception failure) {
        return CLIENT_FAILURE_LOG_MESSAGE + " " + failure.getClass().getSimpleName();
    }

    static JSONObject failureDetails(JSONObject result) {
        JsonObject details = new JsonObject();
        JSONObject existing = result.optJSONObject("details");
        if (existing != null) {
            Iterator<String> keys = existing.keys();
            while (keys.hasNext()) {
                String key = keys.next();
                details.put(key, existing.opt(key));
            }
        }
        Iterator<String> keys = result.keys();
        while (keys.hasNext()) {
            String key = keys.next();
            if (!"ok".equals(key)
                    && !"code".equals(key)
                    && !"message".equals(key)
                    && !"details".equals(key)) {
                details.put(key, result.opt(key));
            }
        }
        return details;
    }

    static byte[] readLine(InputStream input) throws IOException {
        ByteArrayOutputStream output = new ByteArrayOutputStream();
        byte[] buffer = new byte[8192];
        while (true) {
            int count = input.read(buffer);
            if (count < 0) {
                throw new IOException("socket closed before newline");
            }
            for (int index = 0; index < count; index++) {
                if (buffer[index] == '\n') {
                    if (output.size() + index > MAX_REQUEST_BYTES) {
                        throw new IOException("request exceeds protocol limit");
                    }
                    output.write(buffer, 0, index);
                    return output.toByteArray();
                }
            }
            if (output.size() + count > MAX_REQUEST_BYTES) {
                throw new IOException("request exceeds protocol limit");
            }
            output.write(buffer, 0, count);
        }
    }
}
