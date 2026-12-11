# 用 Buildroot 編譯映像

繁體中文 | [English](buildroot.en.md)

`buildroot/` 是一個 Buildroot external tree（鎖定 Buildroot 2025.02.20 LTS），編出映像和更新包。編譯時用 `RPIOTA_BOARD` 選機種：

| `RPIOTA_BOARD` | 機種 | 網路 | 硬體版本 |
|---|---|---|---|
| `cm4`（預設） | CM4（SD 卡） | 網路線；Wi-Fi 選用（需有無線模組的 CM4） | `1.0` |
| `pi3a` | Raspberry Pi 3 Model A+ | 只有 Wi-Fi | `2.0` |

各機種的更新包不能互裝，SWUpdate 會依硬體版本擋下來。

> **還沒有完整編譯過，也沒有上過實機。** 設定名稱對照過 Buildroot、U-Boot、SWUpdate 的原始碼。

## 需要的環境

Linux 或 WSL2，一般使用者（不要用 root），磁碟空間建議 20 GB 以上。第一次編譯要下載原始碼並建工具鏈，可能超過一小時。

Debian／Ubuntu：

```bash
sudo apt install build-essential git python3 zstd rsync bc cpio unzip file wget
```

專案要放在 Linux 檔案系統內、路徑不含空白（WSL 不要放在 `/mnt/...`）。

## 編譯

在專案根目錄：

```bash
RPIOTA_VERSION=1.0.0 RPIOTA_SSH_PUBKEY=~/.ssh/id_ed25519.pub bash buildroot/build.sh
```

3A+（Wi-Fi 必填）：

```bash
RPIOTA_BOARD=pi3a RPIOTA_WIFI_SSID='你的WiFi' RPIOTA_WIFI_PASSWORD='WiFi密碼' RPIOTA_VERSION=1.0.0 RPIOTA_SSH_PUBKEY=~/.ssh/id_ed25519.pub bash buildroot/build.sh
```

CM4 要開 Wi-Fi 就一樣加上 `RPIOTA_WIFI_SSID` 和 `RPIOTA_WIFI_PASSWORD`。

> **出更新包時也要帶 Wi-Fi 變數。** 更新會換掉整個系統，沒帶的話新版本沒有 Wi-Fi 設定，靠 Wi-Fi 連線的裝置更新後就連不上了。密碼會明文存在映像和更新包裡。

| 變數 | 說明 | 預設 |
|---|---|---|
| `RPIOTA_VERSION` | 版本號，英數字與 `. _ + -`，最長 64 字 | 必填 |
| `RPIOTA_BOARD` | `cm4` 或 `pi3a` | `cm4` |
| `RPIOTA_WIFI_SSID` | Wi-Fi 名稱 | `pi3a` 必填 |
| `RPIOTA_WIFI_PASSWORD` | WPA 密碼，8～63 字 | 有 SSID 就必填 |
| `RPIOTA_WIFI_COUNTRY` | 國碼 | `TW` |
| `RPIOTA_SSH_PUBKEY` | `root` 的 SSH 公鑰檔 | 兩者至少一個 |
| `RPIOTA_PASSWORD` | `root` 密碼（序列主控台登入需要）；會明文留在編譯目錄的 `.config` | 兩者至少一個 |
| `RPIOTA_BR_DIR` | Buildroot 原始碼 | `build/buildroot` |
| `RPIOTA_OUTPUT` | 編譯目錄 | `build/buildroot-output-<機種>` |

完成後：

- `build/rpiota-<機種>-<版本>.img.zst`：第一次燒到 SD 卡（4 GB 以上）。
- `build/update-<機種>-<版本>.swu`：之後用網頁 `http://rpiota.local:8080` 更新。

出新版本只要改 `RPIOTA_VERSION` 再跑一次。改了 `swupdate.fragment` 或 `uboot.fragment` 後，刪掉 `build/buildroot-output-<機種>` 重編。

## 用 GitHub Actions 編譯

不想在自己電腦編，可以讓 GitHub 編。目前只編 Pi 4（`cm4`，CM4 和 Pi 4 Model B 通用）。

1. 在 repo 的 `Settings` → `Secrets and variables` → `Actions` 新增 Secrets：

| Secret | 內容 |
|---|---|
| `RPIOTA_SSH_PUBKEY` | SSH 公鑰的內容（`id_ed25519.pub` 那一行）┐ 兩者至少一個 |
| `RPIOTA_PASSWORD` | `root` 密碼 ┘ |
| `RPIOTA_WIFI_SSID`、`RPIOTA_WIFI_PASSWORD` | 選填，要用 Wi-Fi 才加 |

2. 到 `Actions` → `Build Pi 4 image` → `Run workflow`，填版本號。
3. 跑完後在該次執行頁面下方的 `Artifacts` 下載，解開 zip 會有 `.img.zst`（燒 SD 卡）和 `.swu`（網頁更新）。

> 公開 repo 的 Artifacts，任何登入 GitHub 的人都能下載。映像裡有明文 Wi-Fi 密碼，公開 repo 不要設 Wi-Fi 和 `RPIOTA_PASSWORD`，只用 SSH 公鑰。

## 檔案

| 檔案 | 內容 |
|---|---|
| `.github/workflows/build-image.yml` | GitHub Actions 編譯流程 |
| `buildroot/build.sh` | 下載 Buildroot、編譯、打包 |
| `configs/rpiota_cm4_defconfig`、`rpiota_pi3a_defconfig` | 各機種的核心、套件 |
| `board/uboot.fragment` | U-Boot 環境位置、開機次數上限、watchdog |
| `board/swupdate.fragment` | 開啟 SWUpdate 的 U-Boot、雜湊、zstd、硬體版本檢查 |
| `board/post-build.sh` | 把 `ota/` 的更新服務裝進 rootfs |
| `board/post-image.sh`、`genimage.cfg.in` | 做出 `boot.scr`、U-Boot 環境和 SD 卡映像 |
| `board/config.txt`、`config_pi3a.txt`、`users.txt` | Pi 韌體設定、`rpiota` 使用者 |

## SD 卡配置

| 位置 | 內容 |
|---|---|
| raw `0x100000`、`0x120000`（各 `0x20000`） | U-Boot 環境，兩份 |
| p1（FAT，64 MB） | Pi 韌體、`u-boot.bin`、`boot.scr` |
| p2（ext4，512 MB） | system A |
| p3（ext4，512 MB） | system B |
| p4（ext4，512 MB，掛在 `/persistent`） | 上傳檔與更新狀態 |

更新後的 slot 有自己的一份 `/etc`，所以 SSH 主機金鑰會換新，連線時出現金鑰不符的警告是預期的。

## 實機檢查

接好序列主控台（ttyS0，115200），準備可重燒的 SD 卡。

| # | 做什麼 | 應該看到 |
|---|---|---|
| 1 | 燒映像開機 | U-Boot 印 `booting slot a`；網頁顯示版本 |
| 2 | `fw_printenv slot upgrade_available` | `a`、`0` |
| 3 | 上傳新版本、按 `Update` | 進度條前進、重開到 b、顯示 `Update succeeded.` |
| 4 | 再裝舊版本 | 回到 a，版本號退回 |
| 5 | 在 `ota/systemd/health.units` 加一個不存在的服務，編成更新包安裝（測完移除） | 約 3 分鐘後回舊版，health check failed |
| 6 | 做一個刪掉 `/boot/Image` 的更新包安裝 | U-Boot 回滾，顯示新版本開不起來 |
| 7 | 寫入中拔電源 | 拔電前的版本正常開機，顯示上次更新中斷 |
| 8 | 更新成功後立刻拔電源再開機 | 仍開新版本 |

除錯：

```bash
journalctl -u rpiota-apply -u rpiota-commit -b
```

```bash
cat /persistent/ota/state.json; fw_printenv slot upgrade_available bootcount
```
