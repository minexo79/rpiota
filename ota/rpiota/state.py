"""更新狀態檔 state.json 與斷電安全的寫檔函式。

idle ──> verifying ──> writing ──> pending ──> committed / rolled_back
              └────────────┴──> failed
"""
import json
import os


def atomic_write(path, text):
    """寫暫存檔、fsync、rename，讓斷電後只會看到舊的或新的內容（ext4）。"""
    temp = path.with_name(path.name + ".tmp")
    with open(temp, "w", encoding="utf-8", newline="\n") as file:
        file.write(text)
        file.flush()
        os.fsync(file.fileno())
    try:
        os.chmod(temp, 0o644)
    except PermissionError:
        pass  # 檔案系統不支援改權限
    os.replace(temp, path)
    fsync_dir(path.parent)


def fsync_dir(path):
    """讓目錄內的改名、刪除在斷電後仍然有效（只有 POSIX 需要）。"""
    if os.name == "posix":
        directory = os.open(path, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)


def read(env):
    try:
        data = json.loads((env.ota_dir / "state.json").read_text(encoding="utf-8"))
        data["state"]
        return data
    except (OSError, ValueError, KeyError, TypeError):
        return {"state": "idle", "error": None, "target": None}


def write(env, state, *, error=None, target=None, slot=None, progress=None):
    data = {"state": state, "error": error, "target": target}
    if slot:
        data["slot"] = slot
    if progress:
        data["progress"] = progress
    atomic_write(env.ota_dir / "state.json", json.dumps(data))
