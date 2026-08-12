package dev.jaxson.adbcontrol.companion;

import org.json.JSONObject;

final class NodeRequest {
    final String snapshotId;
    final String serviceSessionId;
    final long contentGeneration;
    final int index;

    private NodeRequest(
            String snapshotId,
            String serviceSessionId,
            long contentGeneration,
            int index) {
        this.snapshotId = snapshotId;
        this.serviceSessionId = serviceSessionId;
        this.contentGeneration = contentGeneration;
        this.index = index;
    }

    static NodeRequest from(JSONObject value) {
        return new NodeRequest(
                value.optString("snapshot_id", ""),
                value.optString("service_session_id", ""),
                value.optLong("content_generation", -1),
                value.optInt("index", -1));
    }
}
