import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from .helpers import make_env, make_swu
from rpiota import apply, state


class ApplyTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.env = make_env(self.dir / "device")

    def stage(self):
        make_swu(self.dir).replace(self.env.pending)

    def result(self):
        current = state.read(self.env)
        return current["state"], current["error"]

    def test_success_installs_other_slot_and_reboots(self):
        for active, other in (("a", "b"), ("b", "a")):
            with self.subTest(active):
                state.write(self.env, "idle")
                self.env.cmdline.write_text(f"rw rpiota.slot={active}\n")
                self.stage()
                apply.apply(self.env)
                self.assertEqual(self.env.installs[-1], ("pending.swu", f"stable,copy-{other}"))
                current = state.read(self.env)
                self.assertEqual((current["state"], current["target"], current["slot"]),
                                 ("pending", "2.0", other))
                self.assertEqual(self.env.calls[-1], ["reboot"])
                self.assertFalse(self.env.pending.exists())

    def test_records_target_slot_while_writing(self):
        # 切換 slot 後、記 pending 前斷電時，commit 靠這個欄位認出新系統
        seen = []

        def install(image, selection, report):
            report(40)
            seen.append(state.read(self.env))

        self.env.install = install
        self.stage()
        apply.apply(self.env)
        self.assertEqual(seen, [{"state": "writing", "error": None, "target": "2.0",
                                 "slot": "b", "progress": {"part": "system", "percent": 40}}])
        self.assertNotIn("progress", state.read(self.env))

    def test_progress_is_not_written_for_every_percent(self):
        seen, write = [], state.write

        def spy(env, name, **kwargs):
            if kwargs.get("progress"):
                seen.append(kwargs["progress"]["percent"])
            write(env, name, **kwargs)

        def install(image, selection, report):
            for percent in range(101):
                report(percent)

        self.env.install = install
        self.stage()
        with mock.patch.object(state, "write", spy):
            apply.apply(self.env)
        self.assertEqual(seen, list(range(0, 101, 2)))

    def assert_failed(self, code):
        self.assertEqual(self.result(), ("failed", code))
        self.assertNotIn(["reboot"], self.env.calls)
        self.assertFalse(self.env.pending.exists())

    def test_not_a_package(self):
        self.env.pending.write_bytes(b"junk")
        apply.apply(self.env)
        self.assert_failed("bad_bundle")
        self.assertEqual(self.env.installs, [])

    def test_unknown_slot_installs_nothing(self):
        for cmdline in ("rw\n", "rpiota.slot=c\n", "rpiota.slot=ab\n"):
            with self.subTest(cmdline):
                self.env.cmdline.write_text(cmdline)
                self.stage()
                apply.apply(self.env)
                self.assert_failed("write_failed")
                self.assertEqual(self.env.installs, [])

    def test_install_failure(self):
        def install(*args):
            raise subprocess.CalledProcessError(1, "swupdate")

        self.env.install = install
        self.stage()
        apply.apply(self.env)
        self.assert_failed("write_failed")

    def test_reboot_failure_switches_back(self):
        base = self.env.run

        def run(args):
            if args == ["reboot"]:
                raise OSError("no reboot")
            return base(args)

        self.env.run = run
        self.env.vars.update(slot="b", upgrade_available="1")  # SWUpdate 已經切過去
        self.stage()
        apply.apply(self.env)
        self.assertEqual(self.result(), ("failed", "write_failed"))
        self.assertEqual((self.env.vars["slot"], self.env.vars["upgrade_available"]),
                         ("a", "0"))

    def test_busy_while_pending(self):
        state.write(self.env, "pending", target="1.5", slot="b")
        self.stage()
        apply.apply(self.env)
        self.assertEqual(state.read(self.env)["target"], "1.5")
        self.assertEqual(self.env.installs, [])
        self.assertEqual(self.env.calls, [])
        self.assertFalse(self.env.pending.exists())

    def test_nothing_to_do(self):
        apply.apply(self.env)
        self.assertEqual(state.read(self.env)["state"], "idle")


if __name__ == "__main__":
    unittest.main()
