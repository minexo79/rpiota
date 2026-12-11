"""裝置上的路徑與外部指令；測試與本機試跑時換掉。

Env ──> state / apply / commit / web / hwinfo
"""
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from . import swupdate

SLOT = re.compile(r"(?:^|\s)rpiota\.slot=([ab])(?=\s|$)")


def run_command(args):
    """執行外部指令並回傳 stdout，非零結束就丟例外。"""
    return subprocess.run(args, check=True, capture_output=True, text=True).stdout


@dataclass
class Env:
    ota_dir: Path = Path("/persistent/ota")
    conf_dir: Path = Path("/etc/rpiota")
    cmdline: Path = Path("/proc/cmdline")
    run: Callable = run_command
    install: Callable = swupdate.install
    model: Path = Path("/proc/device-tree/model")
    compatible: Path = Path("/proc/device-tree/compatible")
    meminfo: Path = Path("/proc/meminfo")

    @property
    def incoming(self):
        return self.ota_dir / "incoming"

    @property
    def part(self):
        """上傳中的檔案。"""
        return self.incoming / "upload.part"

    @property
    def upload(self):
        """已上傳完成；網頁接著送出套用要求，改名成 pending.swu。"""
        return self.incoming / "upload.swu"

    @property
    def pending(self):
        """已要求套用；systemd path unit 監看這個檔案。"""
        return self.incoming / "pending.swu"

    def conf(self, name):
        return (self.conf_dir / name).read_text(encoding="utf-8").strip()

    def version(self):
        try:
            return self.conf("version") or "unknown"
        except OSError:
            return "unknown"

    def slot(self):
        """目前開機的 slot（開機腳本寫在核心參數）：a、b，判斷不出來回 ?。"""
        try:
            match = SLOT.search(self.cmdline.read_text(encoding="utf-8"))
        except OSError:
            return "?"
        return match[1] if match else "?"

    def bootenv(self, name):
        """讀 U-Boot 環境變數。"""
        return self.run(["fw_printenv", "-n", name]).strip()

    def set_bootenv(self, name, value):
        self.run(["fw_setenv", name, value])
