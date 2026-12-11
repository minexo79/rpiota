import hashlib
import tempfile
import unittest
from pathlib import Path

from .helpers import make_swu
from rpiota import swu


def entries(path):
    """拆開 cpio newc，回傳 [(名稱, 內容)]。"""
    data, offset, found = path.read_bytes(), 0, []
    while True:
        header = data[offset:offset + 110]
        assert header[:6] == b"070701"
        size, name_size = int(header[54:62], 16), int(header[94:102], 16)
        name = data[offset + 110:offset + 110 + name_size - 1].decode()
        start = offset + (110 + name_size + 3) // 4 * 4
        if name == "TRAILER!!!":
            return found
        found.append((name, data[start:start + size]))
        offset = start + (size + 3) // 4 * 4


class SwuTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def test_version_roundtrip(self):
        self.assertEqual(swu.version_of(make_swu(self.dir, version="2.1+b3")), "2.1+b3")

    def test_package_layout(self):
        found = entries(make_swu(self.dir))
        self.assertEqual([name for name, _ in found], ["sw-description", "rootfs.ext4.zst"])
        description, image = found[0][1].decode(), found[1][1]
        self.assertEqual(description.count(hashlib.sha256(image).hexdigest()), 2)
        for text in ("copy-a", "copy-b", "/dev/rpiota/system_a", "/dev/rpiota/system_b",
                     'hardware-compatibility: [ "1.0" ]', "upgrade_available"):
            self.assertIn(text, description)
        self.assertNotIn("@", description)

    def test_hardware_revision(self):
        # 兩種板子的 rootfs 不能互裝，靠硬體版本分開
        description = entries(make_swu(self.dir, hardware="2.0"))[0][1].decode()
        self.assertIn('hardware-compatibility: [ "2.0" ]', description)

    def test_rejects_bad_hardware_revision(self):
        for hardware in ("", "2", '1.0" ]', "a.b"):
            with self.subTest(hardware), self.assertRaises(ValueError):
                make_swu(self.dir, hardware=hardware)

    def test_unreadable_packages(self):
        good = make_swu(self.dir).read_bytes()
        path = self.dir / "bad"
        for data in (b"", b"junk" * 1000, good[:50], good[:200],
                     good.replace(b"sw-description", b"sw-descriptioX", 1),
                     good[:54] + b"zzzzzzzz" + good[62:],
                     good[:54] + b"7fffffff" + good[62:]):
            with self.subTest(data[:20]):
                path.write_bytes(data)
                self.assertIsNone(swu.version_of(path))
        self.assertIsNone(swu.version_of(self.dir / "missing"))

    def test_rejects_bad_version(self):
        for version in ('1";', "", "a b", "x" * 65):
            with self.subTest(version), self.assertRaises(ValueError):
                make_swu(self.dir, version=version)


if __name__ == "__main__":
    unittest.main()
