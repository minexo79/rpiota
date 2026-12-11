"""更新包 .swu：打包（PC）與讀版本號（裝置）。雜湊與機型由 SWUpdate 檢查。

rootfs.ext4 ─ zstd ─> cpio（newc）：sw-description, rootfs.ext4.zst

用法：python3 -m rpiota.swu --rootfs rootfs.ext4 --version V --hardware 1.0 --out update-V.swu
"""
import argparse
import hashlib
import io
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

DESCRIPTION = "sw-description"
ROOTFS = "rootfs.ext4.zst"
TRAILER = "TRAILER!!!"
HEADER = 110
LIMIT = 64 * 1024
VERSION = re.compile(r"[A-Za-z0-9._+-]{1,64}")
HARDWARE = re.compile(r"[0-9]+\.[0-9]+")
VERSION_LINE = re.compile(r'^\s*version\s*=\s*"([^"]*)"\s*;', re.MULTILINE)
TEMPLATE = Path(__file__).resolve().parents[1] / "swu" / "sw-description.in"


def _pad(size):
    """cpio newc 的欄位都對齊到 4 bytes。"""
    return -size % 4


# 只讀第一個項目：
#
#   110 bytes 表頭 ─> 檔名（要是 sw-description）─> 內容 ─> version = "…";
#   任何一步對不上就回 None
def version_of(path):
    """更新包的版本號；讀不到就回 None。"""
    try:
        with open(path, "rb") as file:
            header = file.read(HEADER)
            if len(header) != HEADER or header[:6] not in (b"070701", b"070702"):
                return None
            size, name_size = int(header[54:62], 16), int(header[94:102], 16)
            if name_size != len(DESCRIPTION) + 1 or not 0 < size <= LIMIT:
                return None
            name = file.read(name_size + _pad(HEADER + name_size))
            data = file.read(size)
        if name[:name_size] != DESCRIPTION.encode() + b"\0" or len(data) != size:
            return None
        match = VERSION_LINE.search(data.decode("utf-8"))
    except (OSError, ValueError):
        return None
    if not match or not VERSION.fullmatch(match[1]):
        return None
    return match[1]


def _add(out, name, size, source):
    """寫入一個 cpio 項目。"""
    encoded = name.encode() + b"\0"
    # ino, mode, uid, gid, nlink, mtime, filesize, dev×2, rdev×2, namesize, check
    fields = (0, 0o100644, 0, 0, 1, 0, size, 0, 0, 0, 0, len(encoded), 0)
    out.write(b"070701" + b"".join(b"%08x" % value for value in fields))
    out.write(encoded + b"\0" * _pad(HEADER + len(encoded)))
    while chunk := source.read(1 << 20):
        out.write(chunk)
    out.write(b"\0" * _pad(size))


def pack(rootfs, out, *, version, hardware="1.0", template=TEMPLATE):
    if not VERSION.fullmatch(version):
        raise ValueError("version may only contain letters, digits and . _ + -, "
                         "up to 64 characters")
    if not HARDWARE.fullmatch(hardware):
        raise ValueError("hardware revision must look like 1.0")
    out = Path(out)
    with tempfile.TemporaryDirectory(dir=out.parent) as work:
        image = Path(work) / ROOTFS
        subprocess.run(["zstd", "-q", "-T0", str(rootfs), "-o", str(image)], check=True)
        digest = hashlib.sha256()
        with open(image, "rb") as stream:
            while chunk := stream.read(1 << 20):
                digest.update(chunk)
        text = Path(template).read_text(encoding="utf-8")
        for name, value in (("@VERSION@", version), ("@HARDWARE@", hardware),
                            ("@SHA256@", digest.hexdigest())):
            text = text.replace(name, value)
        description = text.encode("utf-8")
        temp = Path(work) / "package"
        with open(temp, "wb") as package, open(image, "rb") as stream:
            _add(package, DESCRIPTION, len(description), io.BytesIO(description))
            _add(package, ROOTFS, os.path.getsize(image), stream)
            _add(package, TRAILER, 0, io.BytesIO())
        temp.replace(out)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Build a SWUpdate package")
    parser.add_argument("--rootfs", type=Path, required=True, help="rootfs.ext4 from Buildroot")
    parser.add_argument("--version", required=True,
                        help="must match /etc/rpiota/version inside the image")
    parser.add_argument("--hardware", default="1.0",
                        help="board revision in /etc/hwrevision (cm4: 1.0, pi3a: 2.0)")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        pack(args.rootfs, args.out, version=args.version, hardware=args.hardware)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(f"packaging failed: {error}")
    print(args.out)


if __name__ == "__main__":
    main()
