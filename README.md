# Rpiota

繁體中文 | [English](README.en.md)

不依靠Raspberry Pi Connect，使用自製網頁服務上傳更新包，透過 SWUpdate 更新 Raspberry Pi 的系統。系統映像用 Buildroot 製作，以 U-Boot 做 A/B 切換與回滾。

> 尚未在實機上驗證。

## 檔案結構
```text
Rpiota/
├── buildroot/            映像編譯腳本與設定
├── docs/                 文件與截圖
├── ota/
│   ├── rpiota/           裝置端程式與打包工具
│   ├── web/              更新網頁
│   ├── swu/              更新包的安裝說明範本
│   ├── uboot/            開機腳本與 U-Boot 設定
│   ├── udev/             分割區名稱規則
│   ├── systemd/          更新服務的 units 與設定
│   └── tests/
└── README.md             專案簡介與文件連結
```

## 編譯映像

在 Linux 或 WSL2 上：

```bash
RPIOTA_VERSION=1.0.0 RPIOTA_SSH_PUBKEY=~/.ssh/id_ed25519.pub bash buildroot/build.sh
```

支援 CM4（預設）和 Raspberry Pi 3A+（`RPIOTA_BOARD=pi3a`），Wi-Fi 設定見 [用 Buildroot 編譯映像](docs/buildroot.md)。

## 網頁介面
![](docs/images/web.png)

## 連結

- [架構](docs/architecture.md)
- [用 Buildroot 編譯映像](docs/buildroot.md)
- [設計](docs/superpowers/specs/2026-12-11-swupdate-uboot-design.md)
- [SWUpdate](https://sbabic.github.io/swupdate/)

## 測試

需要 Python 3.13 與 PATH 上的 `zstd`：

```bash
python3 -m unittest discover -s ota/tests -t ota
```

Windows 上指令是 `python`。測試輸出中的錯誤堆疊來自故意製造失敗的案例，以最後一行 `OK` 為準。
