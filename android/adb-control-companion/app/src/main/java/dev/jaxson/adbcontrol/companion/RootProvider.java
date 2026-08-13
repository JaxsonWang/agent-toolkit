package dev.jaxson.adbcontrol.companion;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.TimeUnit;
import java.util.regex.Pattern;
import org.json.JSONObject;

final class RootProvider {
    private static final String ACCESSIBILITY_COMPONENT =
            "dev.jaxson.adbcontrol.companion/"
                    + "dev.jaxson.adbcontrol.companion.ControlAccessibilityService";
    private static final String SHORT_ACCESSIBILITY_COMPONENT =
            "dev.jaxson.adbcontrol.companion/.ControlAccessibilityService";
    private static final int MAX_OUTPUT_BYTES = 64 * 1024;
    private static final Pattern PACKAGE_NAME = Pattern.compile("[A-Za-z0-9_.]+");

    JSONObject probe() {
        CommandResult result =
                runRoot(withIdentity("id -Z 2>/dev/null; getenforce 2>/dev/null"));
        boolean uidZero = isUidZero(result.output);
        boolean available = commandSucceeded(result.exitCode, result.timedOut, result.output);
        return new JsonObject()
                .put("ok", available)
                .put("available", available)
                .put("uid_zero", uidZero)
                .put("exit_code", result.exitCode)
                .put("timed_out", result.timedOut)
                .put("identity", result.output)
                .put("code", available ? JSONObject.NULL : "ROOT_UNAVAILABLE")
                .put(
                        "message",
                        available ? JSONObject.NULL : "Root authorization was not established.")
                .put("note", "UID 0 and the SELinux context are separate evidence.");
    }

    JSONObject diagnostics() {
        return resultJson(
                        runRoot(
                                withIdentity(
                                        "id -Z 2>/dev/null; getenforce 2>/dev/null; "
                                                + "getprop ro.build.version.release; "
                                                + "getprop ro.build.version.security_patch; "
                                                + "cat /proc/version 2>/dev/null")))
                .put("operation", "bounded_diagnostics");
    }

    JSONObject forceStop(String packageName) {
        if (packageName == null || !PACKAGE_NAME.matcher(packageName).matches()) {
            return failure("INVALID_PACKAGE", "Invalid Android package name.");
        }
        return resultJson(runRoot(withIdentity("am force-stop " + packageName)))
                .put("operation", "force_stop")
                .put("package", packageName)
                .put("rollback", JSONObject.NULL);
    }

    JSONObject enableAccessibility() {
        return resultJson(runRoot(withIdentity(enableAccessibilityCommand())))
                .put("operation", "enable_companion_accessibility")
                .put("component", ACCESSIBILITY_COMPONENT)
                .put("rollback", "Restore the previous enabled_accessibility_services value.");
    }

    static String enableAccessibilityCommand() {
        return "current=$(settings get secure enabled_accessibility_services); "
                        + "case \":$current:\" in "
                        + "*\":"
                        + ACCESSIBILITY_COMPONENT
                        + ":\"*|*\":"
                        + SHORT_ACCESSIBILITY_COMPONENT
                        + ":\"*) next=\"$current\" ;; "
                        + "\":null:\"|\"::\") next=\""
                        + ACCESSIBILITY_COMPONENT
                        + "\" ;; "
                        + "*) next=\"$current:"
                        + ACCESSIBILITY_COMPONENT
                        + "\" ;; esac; "
                        + "settings put secure enabled_accessibility_services \"$next\" && "
                        + "settings put secure accessibility_enabled 1 && "
                        + "printf 'previous=%s\\ncurrent=%s\\n' \"$current\" \"$next\"";
    }

    private JsonObject resultJson(CommandResult result) {
        boolean uidZero = isUidZero(result.output);
        boolean success = commandSucceeded(result.exitCode, result.timedOut, result.output);
        return new JsonObject()
                .put("ok", success)
                .put("uid_zero", uidZero)
                .put("exit_code", result.exitCode)
                .put("timed_out", result.timedOut)
                .put("output", result.output)
                .put("code", success ? JSONObject.NULL : "ROOT_UNAVAILABLE")
                .put("message", success ? JSONObject.NULL : "Typed Root operation failed.");
    }

    static String withIdentity(String command) {
        return "id; " + command;
    }

    static boolean isUidZero(String output) {
        return output.startsWith("uid=0(") || output.startsWith("uid=0 ");
    }

    static boolean commandSucceeded(int exitCode, boolean timedOut, String output) {
        return exitCode == 0 && !timedOut && isUidZero(output);
    }

    private CommandResult runRoot(String command) {
        Process process = null;
        try {
            process = new ProcessBuilder("su", "-c", command).redirectErrorStream(true).start();
            boolean completed = process.waitFor(10, TimeUnit.SECONDS);
            if (!completed) {
                process.destroyForcibly();
                return new CommandResult(-1, true, readBounded(process.getInputStream()));
            }
            return new CommandResult(
                    process.exitValue(), false, readBounded(process.getInputStream()));
        } catch (IOException exception) {
            return new CommandResult(-1, false, exception.getClass().getSimpleName());
        } catch (InterruptedException exception) {
            Thread.currentThread().interrupt();
            return new CommandResult(-1, true, "interrupted");
        } finally {
            if (process != null) {
                process.destroy();
            }
        }
    }

    private static String readBounded(InputStream input) throws IOException {
        ByteArrayOutputStream output = new ByteArrayOutputStream();
        byte[] buffer = new byte[4096];
        int remaining = MAX_OUTPUT_BYTES;
        while (remaining > 0) {
            int count = input.read(buffer, 0, Math.min(buffer.length, remaining));
            if (count < 0) {
                break;
            }
            output.write(buffer, 0, count);
            remaining -= count;
        }
        return output.toString(StandardCharsets.UTF_8.name());
    }

    private static JsonObject failure(String code, String message) {
        return new JsonObject().put("ok", false).put("code", code).put("message", message);
    }

    private static final class CommandResult {
        final int exitCode;
        final boolean timedOut;
        final String output;

        CommandResult(int exitCode, boolean timedOut, String output) {
            this.exitCode = exitCode;
            this.timedOut = timedOut;
            this.output = output;
        }
    }
}
