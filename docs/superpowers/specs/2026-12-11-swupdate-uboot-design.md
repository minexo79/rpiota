# SWUpdate ＋ U-Boot 更新服務設計

狀態：已核可（2026-12-11），程式已實作，尚未實機驗證。標「（代理決定）」的是我補上的選擇，可以推翻。

## 目的

系統映像改用 Buildroot 製作，更新改用 SWUpdate。這個 repo 只留更新服務：網頁、套用、開機確認，以及它們和映像之間的約定。

## 目標

- 在瀏覽器上傳 `.swu`、按 `Update`，寫到閒置 slot 後重開機。
- 新版本健康才保留，否則 U-Boot 自動開回舊版。
- 寫入中或切換時斷電，裝置仍開得起來。
- 可以安裝舊版與同版。
- 網頁外觀與操作不變。

## 不做

- ~~Buildroot 設定不放進這個 repo。~~ 2026-12-11 你要求加上，見 `buildroot/` 與 `docs/buildroot.md`。
- 簽章、登入。仍然只適合實驗網路。
- OTA 更新 U-Boot、Pi 韌體與 `config.txt`。要換這些得重燒 SD 卡。（代理決定）
- 相容舊的 `.ota` 格式，以及從舊映像直接升級。第一次要重燒。

## 做法比較

| 做法 | 取捨 | 結果 |
|---|---|---|
| Pi 韌體 tryboot | 沿用現有回滾邏輯；切換工具要自己寫 | 未採用 |
| U-Boot | SWUpdate 原生支援；要設定 U-Boot，回滾邏輯重寫 | **採用**（2026-12-11 你選定） |

網頁沿用自製的，不用 SWUpdate 內建的網頁伺服器。（代理決定）

## 映像要提供的東西

Buildroot 那邊必須符合以下約定。

**分割區**（代理決定）

| 分割區 | 內容 | 更新時 |
|---|---|---|
| boot（FAT） | Pi 韌體、`u-boot.bin`、`boot.scr` | 不動 |
| U-Boot 環境（raw，兩份） | 開哪個 slot | SWUpdate 與開機確認改寫 |
| rootfs A（ext4） | 系統，核心放在 `/boot/Image` | 閒置時整個覆寫 |
| rootfs B（ext4） | 同上 | 同上 |
| persistent（ext4，掛在 `/persistent`） | 上傳檔與更新狀態 | 保留 |

- 兩個 rootfs 用固定名稱讓 SWUpdate 找得到：`/dev/rpiota/system_a`、`/dev/rpiota/system_b`（映像用 udev 規則建立）。
- U-Boot 環境放 raw 分割區並開啟雙份（redundant），寫到一半斷電還有另一份。
- `/var` 在 rootfs 裡，更新時跟著換新，不需要另外重設。

**套件**：SWUpdate（含 U-Boot 支援與 zstd）、`libubootenv`（`fw_printenv`、`fw_setenv`）、Python 3、systemd（代理決定）、OpenSSH、Avahi。

**U-Boot 設定**：開啟 bootcount limit（計數存在環境變數）與硬體 watchdog。

**檔案**：`/etc/fw_env.config`、`/etc/hwrevision`（內容 `cm4 1.0`）、`/etc/rpiota/version`、`/etc/rpiota/health.units`。

## 開機與回滾

U-Boot 環境變數：

| 變數 | 意義 | 初始值 |
|---|---|---|
| `slot` | 要開 `a` 或 `b` | `a` |
| `upgrade_available` | `1` 代表新版本還沒確認 | `0` |
| `bootcount` | 未確認期間開機幾次（U-Boot 自己加） | `0` |
| `bootlimit` | 新版本可以試幾次 | `1` |

```
SWUpdate 寫完閒置 slot
  └─> slot=新的, upgrade_available=1, bootcount=0 ──> 重開機

U-Boot：bootcount > bootlimit？
  ├─ 否 ──> 開 slot 指的系統
  └─ 是 ──> slot 換回另一個, upgrade_available=0, bootcount=0 ──> 存檔 ──> 開舊系統

新系統開機確認
  ├─ 健康 ──> upgrade_available=0, bootcount=0（保留）
  └─ 逾時 ──> 重開機（bootcount 超過上限，回舊版）
```

- 開機腳本在核心參數帶上 `rpiota.slot=a|b`，服務靠它知道目前開在哪一邊；另帶 `panic=10`，核心當掉會自己重開。
- 載入核心失敗時，開機腳本直接重開機，讓 bootcount 累加後回滾。
- 開機腳本放在本 repo 的 `ota/uboot/boot.cmd`，由 Buildroot 編成 `boot.scr`。（代理決定）

## 更新包

`.swu` 內含 `sw-description` 與 `rootfs.ext4.zst`。`sw-description` 定義兩組安裝目標（寫 A、寫 B），各自帶 SHA-256、版本號、相容硬體 `1.0`，以及寫完後要設定的 U-Boot 變數。

打包用 `ota/swu/` 裡的範本和一支腳本：輸入 rootfs 映像與版本號，輸出 `update-<版本>.swu`。版本號要和映像內的 `/etc/rpiota/version` 相同。（代理決定）

## 服務怎麼改

| 檔案 | 改動 |
|---|---|
| `bundle.py`、`sparse.py` | 刪除，由 SWUpdate 取代 |
| `swu.py`（新） | 只讀 `.swu` 開頭的 `sw-description` 取版本號，給網頁顯示 |
| `apply.py` | 判斷閒置 slot，呼叫 `swupdate -i pending.swu -e stable,<目標>`，成功就重開機 |
| `commit.py` | 保留健康檢查；確認改成 `fw_setenv`，回滾判斷改看 `rpiota.slot` |
| `env.py` | 拿掉舊映像的路徑，改讀核心參數與呼叫 U-Boot 工具 |
| `web.py`、`web/` | 副檔名與錯誤訊息跟著改，版面不動 |
| `systemd/` | 檔名換成 `.swu`；拿掉 `/bootfs` 依賴 |

狀態值沿用：`idle`、`verifying`、`writing`、`pending`、`committed`、`failed`、`rolled_back`。進度條照舊顯示百分比，來源改為 SWUpdate 的進度介面。

錯誤代碼：雜湊、機型、容量這幾種檢查改由 SWUpdate 做。能從它的輸出可靠分辨就沿用 `bad_hash`、`wrong_device`、`too_large`，否則回 `write_failed`，詳情看 `journalctl -u rpiota-apply`。

`state=pending`（尚未確認）時拒絕新的更新，避免覆寫唯一確認過的版本。

`apply` 開始寫入前，先把目標 slot 記進狀態檔。SWUpdate 已經切換 `slot`、但還沒記成 `pending` 就斷電時，下次開機若 `upgrade_available=1` 且開在目標 slot，`commit` 照 `pending` 處理（做健康檢查），不當成寫入中斷。

## 驗證

- 本機單元測試：`swupdate`、`fw_printenv`、`fw_setenv`、`systemctl` 用假函式代替。涵蓋套用成功與失敗、確認、逾時、回滾、中斷。
- 實機（你做）：燒錄開機、更新到新版、裝舊版、健康檢查失敗回滾、新核心開不起來回滾、寫入中拔電源、確認後立刻拔電源。
- 單元測試**不涵蓋** U-Boot 腳本、`sw-description` 能否被 SWUpdate 接受、真實寫入。這些要到實機才知道。

## 留給實作

模組內部結構、打包腳本用什麼語言、進度介面的接法、Buildroot 端需要的設定清單寫在 `docs/` 哪個檔案。
