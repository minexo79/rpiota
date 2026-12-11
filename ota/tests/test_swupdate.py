import io
import struct
import subprocess
import sys
import unittest

from . import helpers  # noqa: F401  （設定 sys.path）
from rpiota import swupdate


def message_v1(percent, steps=1):
    head = struct.pack("<IIIIQIII", 0x00010000, 2, 0, 0, 0, steps, 1, percent)
    return head.ljust(2416, b"\0")


def message_v2(percent, steps=1):
    head = struct.pack("<IIIQIII", 0x00020000, 2, 0, 0, steps, 1, percent)
    return head.ljust(2408, b"\0")


ACK = struct.pack("<I4s", 0x00020000, b"ACK\0")


class ProgressTest(unittest.TestCase):
    def percentages(self, data):
        return list(swupdate.percentages(io.BytesIO(data)))

    def test_api_2_with_ack(self):
        self.assertEqual(self.percentages(ACK + message_v2(10) + message_v2(100)), [10, 100])

    def test_api_1_without_ack(self):
        self.assertEqual(self.percentages(message_v1(10) + message_v1(100)), [10, 100])

    def test_skips_messages_without_steps(self):
        self.assertEqual(self.percentages(ACK + message_v2(0, steps=0) + message_v2(5)), [5])

    def test_stops_on_unknown_or_truncated_data(self):
        for data in (b"", b"abc", struct.pack("<I", 0x00090000) * 700,
                     ACK + message_v2(10)[:100]):
            with self.subTest(data[:8]):
                self.assertEqual(self.percentages(data), [])

    def test_percent_is_capped(self):
        self.assertEqual(self.percentages(ACK + message_v2(250)), [100])


class InstallTest(unittest.TestCase):
    # 用 Python 本身代替 swupdate：參數照樣傳進去
    def test_failure_raises(self):
        with self.assertRaises(subprocess.CalledProcessError):
            swupdate.install("x.swu", "stable,copy-b", lambda p: None,
                             command=[sys.executable, "-c", "raise SystemExit(1)"],
                             sockets=())

    def test_passes_image_and_selection(self):
        check = ("import sys; sys.exit(sys.argv[1:] != "
                 "['-i', 'x.swu', '-e', 'stable,copy-b'])")
        swupdate.install("x.swu", "stable,copy-b", lambda p: None,
                         command=[sys.executable, "-c", check], sockets=())


if __name__ == "__main__":
    unittest.main()
