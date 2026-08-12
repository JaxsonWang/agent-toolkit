package dev.jaxson.adbcontrol.companion;

import org.json.JSONException;
import org.json.JSONObject;

final class JsonObject extends JSONObject {
    JsonObject() {}

    JsonObject(String json) throws JSONException {
        super(json);
    }

    @Override
    public JsonObject put(String name, boolean value) {
        return putValue(name, value);
    }

    @Override
    public JsonObject put(String name, int value) {
        return putValue(name, value);
    }

    @Override
    public JsonObject put(String name, long value) {
        return putValue(name, value);
    }

    @Override
    public JsonObject put(String name, Object value) {
        return putValue(name, value);
    }

    private JsonObject putValue(String name, Object value) {
        try {
            super.put(name, value);
            return this;
        } catch (JSONException exception) {
            throw new IllegalArgumentException("Invalid JSON value for " + name, exception);
        }
    }
}
