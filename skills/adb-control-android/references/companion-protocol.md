# Companion protocol

## Transport

The APK listens only on the Android local abstract socket:

```text
adb-control-companion-v1
```

The socket name is a stable transport endpoint. The request envelope carries the independently versioned RPC contract.

Host creates a temporary ADB forward:

```bash
adb -s SERIAL forward tcp:0 localabstract:adb-control-companion-v1
```

It sends one newline-delimited JSON request, reads one newline-delimited JSON response, then removes the forward. Maximum request is 2 MiB; maximum host response acceptance is 32 MiB.

## Pairing

Installation generates a random 256-bit-class host token and stores it in an owner-only Host file. The token is provisioned through:

```text
content://dev.jaxson.adbcontrol.companion.pairing
method=pair
```

`PairingProvider` accepts calls only when `Binder.getCallingUid()` is Android shell UID 2000 or root UID 0. RPC does not implement first-connect pairing. An unpaired server returns `PAIRING_REQUIRED`; a mismatched token returns `AUTH_FAILED`.

The APK UI can reset the paired host. Run `pair-companion` afterward.

## Request

```json
{
  "protocol_version": 2,
  "request_id": "REQUEST_ID",
  "host_token": "TOKEN",
  "operation": "observe",
  "params": {
    "include_screenshot": false,
    "max_nodes": 120
  }
}
```

## Handshake result

```json
{
  "ok": true,
  "protocol_version": 2,
  "request_id": "REQUEST_ID",
  "result": {
    "ok": true,
    "protocol_version": 2,
    "companion_version": "0.3.2",
    "service_session_id": "SESSION_ID",
    "capabilities": {
      "accessibility": true,
      "gestures": true,
      "screenshot": true,
      "clipboard": true,
      "ime": false,
      "root": false,
      "root_supported": true
    }
  }
}
```

`root` remains false in normal capability discovery because no automatic `su` probe occurs.
`root_supported` reports that the APK exposes the fixed typed Root operations documented in
[root-policy.md](root-policy.md).

Protocol versions are exact action contracts. A Host using protocol `2` receives `PROTOCOL_MISMATCH` from a protocol `1` APK before authentication or action dispatch. Because the endpoint returned a response, Host does not repeat the operation through ADB.

## Failure result

Failure envelopes keep `code` and `message` at the top level. Operation evidence such as scroll anchors, wait attempts, Root identity, clipboard restoration, and input limits is returned under `details` instead of being discarded.

## Security boundaries

- No externally listening TCP socket.
- No broadcast-based command transport.
- No token or input-text logging.
- Request/result association through `request_id`.
- A bounded replay cache rejects a reused `request_id` with `REPLAYED_REQUEST`.
- Exact protocol version validation.
- No arbitrary shell or Root RPC.
- Host removes every temporary ADB forward.
- Resetting pairing requires APK UI access, then shell-UID pairing again.
