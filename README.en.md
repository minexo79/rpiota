# Rpiota

[繁體中文](README.md) | English

Update a Raspberry Pi's system with SWUpdate by uploading an update bundle to a self-hosted web service, without relying on Raspberry Pi Connect. The system image is built with Buildroot, and U-Boot handles A/B switching and rollback.

> Not yet verified on real hardware.

## Project layout
```text
Rpiota/
├── buildroot/            Image build script and configuration
├── docs/                 Documentation and screenshots
├── ota/
│   ├── rpiota/           On-device code and packaging tool
│   ├── web/              Update web page
│   ├── swu/              Template for the update bundle's install description
│   ├── uboot/            Boot script and U-Boot configuration
│   ├── udev/             Partition naming rules
│   ├── systemd/          Units and settings for the update services
│   └── tests/
└── README.md             Project overview and documentation links
```

## Building the image

On Linux or WSL2:

```bash
RPIOTA_VERSION=1.0.0 RPIOTA_SSH_PUBKEY=~/.ssh/id_ed25519.pub bash buildroot/build.sh
```

CM4 (default) and Raspberry Pi 3A+ (`RPIOTA_BOARD=pi3a`) are supported. For Wi-Fi settings, see [Building the image with Buildroot](docs/buildroot.en.md).

## Web interface
![](docs/images/web.png)

## Links

- [Architecture](docs/architecture.en.md)
- [Building the image with Buildroot](docs/buildroot.en.md)
- [Design](docs/superpowers/specs/2026-12-11-swupdate-uboot-design.md) (in Chinese)
- [SWUpdate](https://sbabic.github.io/swupdate/)

## Tests

Requires Python 3.13 and `zstd` on your PATH:

```bash
python3 -m unittest discover -s ota/tests -t ota
```

On Windows the command is `python`. The tracebacks in the test output come from cases that fail on purpose; go by the final `OK` line.
