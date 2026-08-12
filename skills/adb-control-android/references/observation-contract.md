# Observation contract

## Common persisted contract

Every actionable observation binds these values:

```text
serial
foreground package/component
display width/height/rotation
backend
observation_id
nodes[index]
artifact path
```

`foreground` follows the visible root window: Companion uses its snapshot package, while ADB
uses a single package from a complete hierarchy when Android reports only a background resumed
activity. A multi-package hierarchy keeps the activity-derived foreground component.

ADB observations persist hierarchy hashes and live-match nodes again before an element action. Companion observations persist service lifecycle state:

The Window View Dump fallback excludes fully off-screen views and clips partially visible node and action bounds to the visible root window.

```text
service_session_id
snapshot_id (observation_id)
content_generation (per active window)
expires_at
window_id (inside the raw Companion snapshot)
package
index/path/identity
```

## Companion lifecycle

The APK stores at most six snapshots with a 45-second TTL. It invalidates every snapshot after Accessibility service restart.

Before a node action, Host first requires the exact Companion protocol. Companion then verifies:

1. host token is authenticated;
2. request `service_session_id` equals the current service session;
3. snapshot exists and has not expired;
4. request generation equals snapshot generation;
5. current target-window generation still equals snapshot generation;
6. active package and window ID match;
7. node path still resolves;
8. node identity is unchanged;
9. target remains enabled and exposes the requested action.

Relevant failures:

```text
PAIRING_REQUIRED
AUTH_FAILED
COMPANION_SESSION_CHANGED
SNAPSHOT_EXPIRED
OBSERVATION_CONTEXT_MISMATCH
STALE_NODE
STALE_FOREGROUND
IDENTITY_CHANGED
INVALID_NODE_INDEX
NODE_DISABLED
ACTION_UNAVAILABLE
```

After any of these, observe again or repair pairing/service state. Do not reuse the index.

Host selectors are exact conjunctions of declared `resource_id`, `text`, `desc`, `class_name`, and `package_name` fields. They resolve to one index inside the persisted observation before the owning backend executes it. Zero matches return `NODE_NOT_FOUND`; multiple matches return `AMBIGUOUS_NODE` without choosing a candidate. A truncated stored tree returns `UI_TREE_TRUNCATED` instead of treating a partial match as uniquely resolved; an explicit index remains available for intentionally targeting a node from that observation. ADB live revalidation must still capture a complete tree before either form can execute.

## Cross-backend invariant

- `companion_accessibility` observations execute only through Companion.
- `uiautomator` and `window_view_dump` observations execute only through the ADB live-match path.
- A Companion snapshot is not converted into an ADB coordinate action.
- An ADB observation is not sent to Companion as a node reference.
- Targeted action results echo the owning `observation_id` and node `index` on both backends.

This prevents two backends with different identity and freshness models from treating the same integer index as interchangeable.

## Action outcome invariant

Auto fallback is permitted only when the Companion endpoint is known unavailable before sending the action payload.

If the payload was sent but the response is incomplete, Host returns:

```text
ACTION_OUTCOME_UNKNOWN
```

If Companion returns a semantic action failure, Host returns that result unchanged. It does not repeat the action through ADB. Re-observe before deciding whether a retry is appropriate.

## ADB live matching

ADB target identity preference:

```text
resource_id + package + class + text + desc
content_desc + package + class + text
text + package + class
bounds fallback
```

Before action, ADB validates serial, display, rotation and foreground, captures a live hierarchy, requires a unique identity match, and uses current action bounds. Failures include:

```text
OBSERVATION_DEVICE_MISMATCH
STALE_DISPLAY
STALE_FOREGROUND
STALE_NODE
IDENTITY_CHANGED
AMBIGUOUS_NODE
UI_TREE_TRUNCATED
```
