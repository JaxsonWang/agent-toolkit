# Optional Root policy

## Policies

```text
disabled  Never start su; default.
allowed   Explicit typed Root operations may start su.
```

A plain `root-status` is host-only policy inspection and starts no `su` process. `root-status --probe` and every other typed Root operation are explicit authorization boundaries and may show a Root Manager dialog.

The Companion APK exposes the same explicit probe, bounded diagnostics, and Accessibility enablement on its main screen. Opening the APK never starts `su`.

## Typed operations

```text
root_status
root_diagnostics
root_force_stop
root_enable_accessibility
```

There is no general command string in the Host CLI or RPC protocol.

`root_diagnostics` is bounded to 64 KiB and fixed commands for:

```text
id
id -Z
getenforce
Android release/security patch
/proc/version
```

`root_force_stop` validates `[A-Za-z0-9_.]+`, passes only that package to `am force-stop`, and rejects the Companion package itself.

`root_enable_accessibility` reads the current secure enabled-service list, merges only the Companion component, writes the merged list, enables Accessibility globally, and returns previous/current evidence plus rollback guidance.

## Evidence

Root success requires command exit 0 and `uid=0`. Report the SELinux domain from `id -Z` independently. UID 0 does not prove:

- permissive SELinux;
- system_server identity;
- boot-chain or verified-boot modification capability;
- access through every OEM policy;
- ability to capture `FLAG_SECURE` windows.

## Non-Root semantic path

Root does not replace Accessibility for node actions, cursor state, Unicode, selection-aware insertion, clipboard semantics, or scroll events. Those remain Companion Accessibility responsibilities.
