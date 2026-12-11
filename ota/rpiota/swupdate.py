"""呼叫 SWUpdate 安裝更新包，並從它的進度 socket 讀百分比。

swupdate -i pending.swu -e stable,copy-x
     └─ 進度 socket ─> percentages() ─> report(百分比)

進度只是顯示用：連不上或格式不認得，安裝照常進行。
訊息格式見 SWUpdate 的 include/progress_ipc.h。
"""
import os
import socket
import struct
import subprocess
import threading
import time

SOCKETS = ("/run/swupdate/swupdateprog", "/tmp/swupdateprog")
# API 主版本 ─> (訊息長度, nsteps 位置, cur_percent 位置)
FORMATS = {1: (2416, 24, 32), 2: (2408, 20, 28)}


def _read(stream, size):
    """讀滿 size bytes；提早結束回 None。"""
    data = b""
    while len(data) < size:
        chunk = stream.read(size - len(data))
        if not chunk:
            return None
        data += chunk
    return data


# 每則訊息開頭 4 bytes 是 API 版本。API 2 連線後會先送 8 bytes 的 ACK：
#
#   讀 8 bytes ─┬─ 後 4 bytes 是 "ACK\0" ──> 丟掉
#               └─ 不是 ──> 是第一則訊息的開頭，留著
def percentages(stream):
    """依序產生目前步驟的百分比；資料結束或格式不認得就停。"""
    head = _read(stream, 8)
    if head and head[4:] == b"ACK\0":
        head = _read(stream, 8)
    while head:
        layout = FORMATS.get(struct.unpack_from("<I", head)[0] >> 16)
        if not layout:
            return
        size, steps_at, percent_at = layout
        rest = _read(stream, size - len(head))
        if rest is None:
            return
        message = head + rest
        if struct.unpack_from("<I", message, steps_at)[0]:
            yield min(struct.unpack_from("<I", message, percent_at)[0], 100)
        head = _read(stream, 8)


def _connect(paths, process):
    """swupdate 啟動後才建立 socket，所以要重試；程式結束就放棄。"""
    while process.poll() is None:
        for path in paths:
            if not os.path.exists(path):
                continue
            client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            try:
                client.connect(path)
                return client
            except OSError:
                client.close()
        time.sleep(0.1)
    return None


def _follow(paths, process, report):
    if not paths:
        return
    client = _connect(paths, process)
    if client is None:
        return
    with client, client.makefile("rb") as stream:
        client.settimeout(None)
        for percent in percentages(stream):
            report(percent)


def install(image, selection, report, *, command=("swupdate",), sockets=SOCKETS):
    """安裝失敗丟 subprocess.CalledProcessError。"""
    args = [*command, "-i", str(image), "-e", selection]
    process = subprocess.Popen(args)

    def follow():
        try:
            _follow(sockets, process, report)
        except Exception:
            pass  # 進度讀不到不影響安裝

    watcher = threading.Thread(target=follow, daemon=True)
    watcher.start()
    code = process.wait()
    watcher.join(timeout=2)
    if code:
        raise subprocess.CalledProcessError(code, args)
