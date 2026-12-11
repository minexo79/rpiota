# Building the image with Buildroot

[繁體中文](buildroot.md) | English

`buildroot/` is a Buildroot external tree (pinned to Buildroot 2025.02.20 LTS) that builds the image and the update bundle. Select the board at build time with `RPIOTA_BOARD`:

| `RPIOTA_BOARD` | Board | Network | Hardware revision |
|---|---|---|---|
| `cm4` (default) | CM4 (SD card) | Ethernet; Wi-Fi optional (requires a CM4 with the wireless module) | `1.0` |
| `pi3a` | Raspberry Pi 3 Model A+ | Wi-Fi only | `2.0` |

Update bundles are not interchangeable between boards; SWUpdate rejects them based on the hardware revision.

> **Not yet built end to end, and never run on real hardware.** Option names have been checked against the Buildroot, U-Boot and SWUpdate source code.

## Requirements

Linux or WSL2, a regular user (not root), and preferably 20 GB or more of disk space. The first build downloads the sources and builds the toolchain, which can take over an hour.

Debian / Ubuntu:

```bash
sudo apt install build-essential git python3 zstd rsync bc cpio unzip file wget
```

The project must live on a Linux filesystem, at a path without spaces (on WSL, not under `/mnt/...`).

## Building

From the project root:

```bash
RPIOTA_VERSION=1.0.0 RPIOTA_SSH_PUBKEY=~/.ssh/id_ed25519.pub bash buildroot/build.sh
```

3A+ (Wi-Fi required):

```bash
RPIOTA_BOARD=pi3a RPIOTA_WIFI_SSID='YourWiFi' RPIOTA_WIFI_PASSWORD='YourWiFiPassword' RPIOTA_VERSION=1.0.0 RPIOTA_SSH_PUBKEY=~/.ssh/id_ed25519.pub bash buildroot/build.sh
```

To enable Wi-Fi on a CM4, add `RPIOTA_WIFI_SSID` and `RPIOTA_WIFI_PASSWORD` the same way.

> **Pass the Wi-Fi variables when building update bundles too.** An update replaces the whole system, so without them the new version has no Wi-Fi settings, and a device that connects over Wi-Fi becomes unreachable after updating. The password is stored in plain text in both the image and the update bundle.

| Variable | Description | Default |
|---|---|---|
| `RPIOTA_VERSION` | Version number: letters, digits and `. _ + -`, up to 64 characters | required |
| `RPIOTA_BOARD` | `cm4` or `pi3a` | `cm4` |
| `RPIOTA_WIFI_SSID` | Wi-Fi network name | required for `pi3a` |
| `RPIOTA_WIFI_PASSWORD` | WPA password, 8–63 characters | required if an SSID is set |
| `RPIOTA_WIFI_COUNTRY` | Country code | `TW` |
| `RPIOTA_SSH_PUBKEY` | SSH public key file for `root` | at least one of these two |
| `RPIOTA_PASSWORD` | `root` password (needed to log in on the serial console); stored in plain text in `.config` in the build directory | at least one of these two |
| `RPIOTA_BR_DIR` | Buildroot source directory | `build/buildroot` |
| `RPIOTA_OUTPUT` | Build directory | `build/buildroot-output-<board>` |

When the build finishes:

- `build/rpiota-<board>-<version>.img.zst`: flash this to an SD card (4 GB or larger) the first time.
- `build/update-<board>-<version>.swu`: use this for later updates through the web page at `http://rpiota.local:8080`.

To release a new version, change `RPIOTA_VERSION` and run the build again. After changing `swupdate.fragment` or `uboot.fragment`, delete `build/buildroot-output-<board>` and rebuild.

## Building with GitHub Actions

If you'd rather not build on your own machine, GitHub can do it. Currently only the Pi 4 image is built (`cm4`, which works on both the CM4 and the Pi 4 Model B).

1. In the repo, go to `Settings` → `Secrets and variables` → `Actions` and add these Secrets:

| Secret | Content |
|---|---|
| `RPIOTA_SSH_PUBKEY` | Contents of your SSH public key (the line in `id_ed25519.pub`). Set this, `RPIOTA_PASSWORD`, or both |
| `RPIOTA_PASSWORD` | `root` password. Set this, `RPIOTA_SSH_PUBKEY`, or both |
| `RPIOTA_WIFI_SSID`, `RPIOTA_WIFI_PASSWORD` | Optional; add only if you need Wi-Fi |

2. Go to `Actions` → `Build Pi 4 image` → `Run workflow` and enter a version number.
3. When it finishes, download from `Artifacts` at the bottom of the run's page. The zip contains the `.img.zst` (for the SD card) and the `.swu` (for web updates).

> Artifacts of a public repo can be downloaded by anyone signed in to GitHub. The image contains the Wi-Fi password in plain text, so on a public repo don't set the Wi-Fi secrets or `RPIOTA_PASSWORD`; use only the SSH public key.

## Files

| File | Content |
|---|---|
| `.github/workflows/build-image.yml` | GitHub Actions build workflow |
| `buildroot/build.sh` | Downloads Buildroot, builds and packages |
| `configs/rpiota_cm4_defconfig`, `rpiota_pi3a_defconfig` | Kernel and packages for each board |
| `board/uboot.fragment` | U-Boot environment location, boot attempt limit, watchdog |
| `board/swupdate.fragment` | Enables SWUpdate's U-Boot, hash, zstd and hardware revision check support |
| `board/post-build.sh` | Installs the update services from `ota/` into the rootfs |
| `board/post-image.sh`, `genimage.cfg.in` | Produces `boot.scr`, the U-Boot environment and the SD card image |
| `board/config.txt`, `config_pi3a.txt`, `users.txt` | Pi firmware settings, the `rpiota` user |

## SD card layout

| Location | Content |
|---|---|
| raw `0x100000`, `0x120000` (`0x20000` each) | U-Boot environment, two copies |
| p1 (FAT, 64 MB) | Pi firmware, `u-boot.bin`, `boot.scr` |
| p2 (ext4, 512 MB) | system A |
| p3 (ext4, 512 MB) | system B |
| p4 (ext4, 512 MB, mounted at `/persistent`) | Uploaded files and update state |

Each slot has its own `/etc`, so the SSH host keys change after an update. A host key mismatch warning when you connect is expected.

## Hardware checklist

Connect a serial console (ttyS0, 115200) and have an SD card you can reflash.

| # | Do this | Expected result |
|---|---|---|
| 1 | Flash the image and boot | U-Boot prints `booting slot a`; the web page shows the version |
| 2 | `fw_printenv slot upgrade_available` | `a`, `0` |
| 3 | Upload a new version and press `Update` | The progress bar advances, the device reboots into b and shows `Update succeeded.` |
| 4 | Install the old version again | Back on a, with the older version number |
| 5 | Add a nonexistent service to `ota/systemd/health.units`, build it as an update bundle and install it (remove the entry after testing) | Returns to the old version after about 3 minutes, reporting a failed health check |
| 6 | Build an update bundle with `/boot/Image` deleted and install it | U-Boot rolls back; the page says the new version did not boot |
| 7 | Pull the power during the write | The version from before boots normally and reports that the previous update was interrupted |
| 8 | Pull the power right after a successful update, then boot | Still boots the new version |

Debugging:

```bash
journalctl -u rpiota-apply -u rpiota-commit -b
```

```bash
cat /persistent/ota/state.json; fw_printenv slot upgrade_available bootcount
```
