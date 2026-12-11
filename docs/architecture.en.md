# Architecture

[繁體中文](architecture.md) | English

Choose a `.swu` file in the browser and press `Update`. The Pi (CM4) uses SWUpdate to write the new system to the idle slot, then reboots. The new system is kept only if it passes the health check; otherwise U-Boot boots the old version again.

> **For lab networks only.** There are no signatures and no login: anyone who can reach port 8080 can install any system image on the device.

## Components

```mermaid
flowchart LR
    BROWSER["Browser"] -->|"upload, update, check status"| WEB
    subgraph PI["Raspberry Pi"]
        WEB["web :8080<br/>non-root"] -->|"pending.swu"| APPLY["apply<br/>root"]
        APPLY --> SWU["swupdate"]
        SWU -->|"writes"| SLOT["idle system A / B"]
        SWU -->|"slot, upgrade_available=1"| ENV["U-Boot environment"]
        ENV --> UBOOT["U-Boot<br/>boot.scr"]
        UBOOT -->|"boots"| COMMIT["commit<br/>health check"]
        COMMIT -->|"pass: upgrade_available=0"| ENV
    end
```

| Component | Runs as | Job |
|---|---|---|
| `web.py` + `web/` | non-root | Update web page: hardware info, version, file picker, progress bar and message window |
| `apply.py` | root | Picks the idle slot, calls SWUpdate, reboots |
| `swupdate.py` | root | Runs `swupdate` and reads its progress |
| `commit.py` | root | After boot, keeps the new system only if the services are healthy; otherwise reboots so U-Boot rolls back |
| `swu.py` | PC and device | Packages update files, reads version numbers |
| `uboot/boot.cmd` | at boot | Boots according to `slot`; if the new system fails its one trial, switches back |

## An update, step by step

1. Press `Choose File` to select a `.swu`, then press `Update`.
2. The page uploads the file (`upload.swu`), which is then renamed to `pending.swu` automatically, and systemd starts `apply`.
3. SWUpdate checks the hardware revision and hashes and writes the idle slot. Only on success does it point U-Boot's `slot` at it, then the device reboots.
4. The new system boots and `commit` checks the services listed in `health.units`. If they pass, the new system is kept; on failure or after a 180-second timeout, the device reboots and U-Boot switches back to the old version.

## Error codes

| Code | Cause | What to do |
|---|---|---|
| `bad_bundle` | Not an update bundle, or the upload is incomplete | Rebuild the bundle and upload it again |
| `write_failed` | SWUpdate rejected it or the write failed (hash, hardware revision, capacity) | Check `journalctl -u rpiota-apply` |
| `interrupted` | Power was lost during the write | Upload again |
| `health_failed` | A service in the new version did not start | Check the services listed in `health.units` |
| `commit_failed` | The new version booted, but confirming it failed | Check the `rpiota-commit` logs and `/etc/fw_env.config` |
| `rolled_back` | The new version could not boot | Connect a serial console to investigate |
| `no_space` | Not enough space on `persistent` | Free up some space |
