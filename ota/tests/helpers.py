"""測試共用工具：產生更新包與指向暫存目錄的 Env。

make_swu() ──> make_env() ──> 各測試
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from rpiota import env as env_mod, swu  # noqa: E402


def make_swu(directory, version="2.0", name="update.swu", **options):
    directory = Path(directory)
    rootfs = directory / "rootfs.ext4"
    rootfs.write_bytes(os.urandom(32 * 1024))
    out = directory / name
    swu.pack(rootfs, out, version=version, **options)
    return out


def make_env(directory):
    """目前開在 slot a。U-Boot 變數放在 env.vars，SWUpdate 用假函式。"""
    root = Path(directory)
    calls, installs = [], []
    variables = {"slot": "a", "upgrade_available": "0", "bootcount": "0"}

    def run(args):
        calls.append(list(args))
        if args[0] == "fw_printenv":
            return variables[args[-1]] + "\n"
        if args[0] == "fw_setenv":
            variables[args[1]] = args[2]
        return ""

    def install(image, selection, report):
        installs.append((Path(image).name, selection))
        report(0)
        report(100)

    env = env_mod.Env(
        ota_dir=root / "ota", conf_dir=root / "conf", cmdline=root / "cmdline",
        run=run, install=install,
        model=root / "model", compatible=root / "compatible",
        meminfo=root / "meminfo")
    env.incoming.mkdir(parents=True)
    env.conf_dir.mkdir()
    (env.conf_dir / "version").write_text("1.0\n")
    (env.conf_dir / "health.units").write_text("ssh.service\nweb.service\n")
    env.cmdline.write_text("root=/dev/mmcblk0p2 rootwait rpiota.slot=a panic=10\n")
    env.calls, env.installs, env.vars = calls, installs, variables
    return env
