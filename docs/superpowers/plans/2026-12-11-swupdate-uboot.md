# SWUpdate ＋ U-Boot Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. 本次由代理在同一個 session 內依序實作。

**Goal:** 更新服務改用 SWUpdate 寫入閒置 slot，由 U-Boot bootcount 回滾。

**Architecture:** 網頁收 `.swu` → `apply` 呼叫 `swupdate` → 重開機 → U-Boot 依環境變數開機 → `commit` 健康檢查後用 `fw_setenv` 確認。

**Tech Stack:** Python 3.13 標準函式庫、SWUpdate、U-Boot、libubootenv、systemd。

**Spec:** `docs/superpowers/specs/2026-12-11-swupdate-uboot-design.md`

## Global Constraints

- 只用 Python 標準函式庫。
- U-Boot 變數：`slot`、`upgrade_available`、`bootcount`、`bootlimit=1`。
- 選擇字串 `stable,copy-a`／`stable,copy-b`；裝置 `/dev/rpiota/system_a`、`system_b`；硬體 `cm4 1.0`。
- 狀態值不變：`idle verifying writing pending committed failed rolled_back`。
- 不 commit（使用者沒有要求）。
- 測試指令（PowerShell，repo 根目錄）：`$env:PATH="C:\Users\minex\miniforge3;C:\Users\minex\miniforge3\Library\bin;$env:PATH"; python -m unittest discover -s ota/tests -t ota`

## Review Focus

- 確認過程中斷電（`upgrade_available` 已清、狀態還是 `pending`）：直接記 `committed`，不可因健康檢查失敗無限重開。
- 切換 slot 後、記 `pending` 前斷電：開在新 slot 時照樣做健康檢查。
- 安裝成功但重開機指令失敗：U-Boot 變數改回目前的 slot。
- 讀不到目前 slot：什麼都不寫。
- 進度 socket 不存在或格式不認得：更新照常完成，只是沒有百分比。

---

### Task 1: 讀寫 `.swu`，網頁改用它

**Files:** Create `ota/rpiota/swu.py`、`ota/swu/sw-description.in`、`ota/tests/test_swu.py`；Modify `ota/rpiota/web.py`、`env.py`、`web/index.html`、`web/app.js`、`tests/helpers.py`、`tests/test_web.py`；Delete `bundle.py`、`sparse.py` 與其測試。

**Interfaces:**
- `swu.version_of(path) -> str | None`
- `swu.pack(rootfs, out, *, version, template=TEMPLATE) -> None`；CLI `python3 -m rpiota.swu --rootfs R --version V --out F`
- `Env(ota_dir, conf_dir, cmdline, run, install, model, compatible, meminfo)`；`env.slot() -> "a"|"b"|"?"`、`env.bootenv(name) -> str`、`env.set_bootenv(name, value)`；`env.upload`／`env.pending` 為 `upload.swu`／`pending.swu`

- [ ] 測試：pack 後 `version_of` 得到版本；cpio 第一項是 `sw-description`、第二項是 `rootfs.ext4.zst`，範本內的 sha256 等於該項內容；垃圾檔、截斷檔、版本含引號回 `None`／拒絕打包。
- [ ] 實作 cpio newc（`070701`）讀寫。
- [ ] 網頁測試改用 `.swu`，跑過。

### Task 2: SWUpdate 呼叫與進度

**Files:** Create `ota/rpiota/swupdate.py`、`ota/tests/test_swupdate.py`

**Interfaces:**
- `swupdate.percentages(stream) -> Iterator[int]`：stream 有 `read(n)`。
- `swupdate.install(image, selection, report, *, command=("swupdate",), sockets=SOCKETS) -> None`，非零結束丟 `subprocess.CalledProcessError`。

進度格式（取自 SWUpdate `include/progress_ipc.h`）：
- API 2（master）：連線後先收 8 bytes ack（uint32 版本 + `ACK\0`）；訊息 2408 bytes、packed，`nsteps` 在 offset 20、`cur_percent` 在 28。
- API 1（2023.12）：沒有 ack；訊息 2416 bytes，`nsteps` 在 24、`cur_percent` 在 32。
- 版本在前 4 bytes，major = `(v >> 16) & 0xFFFF`。little-endian。
- socket：`/run/swupdate/swupdateprog`、`/tmp/swupdateprog`。

- [ ] 測試：兩種格式各解出百分比；`nsteps=0` 略過；不認得的版本與截斷資料就停止、不丟例外。
- [ ] 實作。

### Task 3: apply 與 commit

**Files:** Modify `apply.py`、`commit.py`、`state.py`、`tests/test_apply.py`、`tests/test_commit.py`、`tests/test_state.py`；`ota/systemd/*`

**Interfaces:** `state.write(env, state, *, error=None, target=None, slot=None, progress=None)`

- [ ] apply 測試：成功（呼叫 `stable,copy-b`、`pending` 帶 `slot="b"`、`reboot`）；開在 b 時寫 a；進度寫進狀態；壞檔 `bad_bundle`；slot 讀不到或安裝失敗 `write_failed` 且不重開；重開失敗把 `slot` 改回、`upgrade_available=0`；`pending` 中忽略新包。
- [ ] commit 測試：健康→先 `bootcount=0` 再 `upgrade_available=0`→`committed`；不健康→重開、變數不動；開在舊 slot→`rolled_back`；寫入中斷→`interrupted`；已切換的 `writing`→健康檢查；`upgrade_available=0` 的 `pending`→`committed`；`fw_setenv` 失敗→結束碼 1。
- [ ] 實作，移除 `state.overwrite`。
- [ ] systemd：`pending.swu`；commit 拿掉 `/bootfs`。

### Task 4: 映像端檔案與文件

**Files:** Create `ota/uboot/boot.cmd`、`ota/uboot/uboot.env`、`ota/udev/99-rpiota.rules`、`ota/uboot/fw_env.config`、`docs/buildroot.md`；Modify `README.md`、`docs/architecture.md`

- 分割區：p1 boot、p2 system A、p3 system B、p4 persistent；環境在 raw offset `0x100000`、`0x120000`，大小 `0x20000`，p1 從 4 MiB 開始。
- 回滾寫在 `boot.cmd`；`uboot.env` 設 `altbootcmd=run bootcmd`，超過上限時仍跑同一支腳本。
- [ ] 寫檔；`docs/buildroot.md` 列出要開的套件、U-Boot 選項、檔案放哪裡、打包指令、實機檢查表。
- [ ] 全部測試通過；搜尋確認沒有舊名稱殘留。
