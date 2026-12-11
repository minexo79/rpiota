# 架構

繁體中文 | [English](architecture.en.md)

在瀏覽器選 `.swu`、按 `Update`，Pi（CM4）用 SWUpdate 把新系統寫到閒置的 slot 後重開機。健康檢查通過才保留，否則 U-Boot 開回舊版。

> **只適合實驗網路。** 沒有簽章、沒有登入，連得到 port 8080 的人都能把任意系統映像裝到裝置上。

## 元件

```mermaid
flowchart LR
    BROWSER["瀏覽器"] -->|"上傳、更新、查狀態"| WEB
    subgraph PI["Raspberry Pi"]
        WEB["web :8080<br/>非 root"] -->|"pending.swu"| APPLY["apply<br/>root"]
        APPLY --> SWU["swupdate"]
        SWU -->|"寫入"| SLOT["閒置的 system A / B"]
        SWU -->|"slot、upgrade_available=1"| ENV["U-Boot 環境"]
        ENV --> UBOOT["U-Boot<br/>boot.scr"]
        UBOOT -->|"開機"| COMMIT["commit<br/>健康檢查"]
        COMMIT -->|"通過：upgrade_available=0"| ENV
    end
```

| 元件 | 身分 | 工作 |
|---|---|---|
| `web.py` + `web/` | 非 root | 更新網頁：硬體資訊、版本、選檔、進度條與訊息窗 |
| `apply.py` | root | 選閒置 slot、呼叫 SWUpdate、重開機 |
| `swupdate.py` | root | 執行 `swupdate` 並讀它的進度 |
| `commit.py` | root | 開機後確認服務正常才保留，否則重開讓 U-Boot 回滾 |
| `swu.py` | PC 與裝置 | 打包更新檔、讀版本號 |
| `uboot/boot.cmd` | 開機時 | 依 `slot` 開機；新系統試一次失敗就換回來 |

## 一次更新

1. 按 `Choose File` 選 `.swu`，再按 `Update`。
2. 頁面上傳檔案（`upload.swu`），接著自動改名為 `pending.swu`，systemd 啟動 `apply`。
3. SWUpdate 檢查硬體版本與雜湊、寫入閒置 slot，成功才把 U-Boot 的 `slot` 指過去，然後重開機。
4. 新系統開機，`commit` 檢查 `health.units` 裡的服務。通過就保留；失敗或 180 秒逾時就重開，U-Boot 換回舊版。

## 錯誤代碼

| 代碼 | 原因 | 處理 |
|---|---|---|
| `bad_bundle` | 不是更新包，或上傳不完整 | 重新打包、重新上傳 |
| `write_failed` | SWUpdate 拒絕或寫入失敗（雜湊、硬體版本、容量） | 看 `journalctl -u rpiota-apply` |
| `interrupted` | 寫入中斷電 | 重新上傳 |
| `health_failed` | 新版本服務沒起來 | 看 `health.units` 內的服務 |
| `commit_failed` | 新版本已開機，但確認時出錯 | 看 `rpiota-commit` 的紀錄、檢查 `/etc/fw_env.config` |
| `rolled_back` | 新版本無法開機 | 接序列主控台查看 |
| `no_space` | `persistent` 空間不足 | 清出空間 |
