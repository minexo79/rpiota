import tempfile
import unittest

from .helpers import make_env
from rpiota import commit, state


class CommitTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.env = make_env(self.tmp.name)
        self.now = 0.0
        self.healthy = lambda unit: True
        self.broken = set()  # 會失敗的指令
        base = self.env.run

        def run(args):
            if args[0] in self.broken:
                raise OSError("broken")
            out = base(args)
            if args[:2] == ["systemctl", "is-active"] and not self.healthy(args[-1]):
                raise OSError("inactive")
            return out

        self.env.run = run
        # 剛更新完：開在 a，等待確認
        self.env.vars.update(slot="a", upgrade_available="1", bootcount="1")

    def sleep(self, seconds):
        self.now += seconds

    def kwargs(self):
        return {"timeout_s": 30, "interval_s": 5, "sleep": self.sleep,
                "clock": lambda: self.now}

    def pending(self, slot="a", error=None):
        state.write(self.env, "pending", error=error, target="2.0", slot=slot)

    def result(self):
        current = state.read(self.env)
        return current["state"], current["error"]

    def writes(self):
        return [call[1:] for call in self.env.calls if call[0] == "fw_setenv"]

    def test_healthy_system_is_confirmed(self):
        self.pending()
        self.assertEqual(commit.commit(self.env, **self.kwargs()), "committed")
        # 先清 bootcount：中途斷電時仍是「待確認」，下次開機重新檢查
        self.assertEqual(self.writes(), [["bootcount", "0"], ["upgrade_available", "0"]])
        self.assertEqual(self.result(), ("committed", None))

    def test_unhealthy_reboots_and_leaves_bootenv(self):
        self.healthy = lambda unit: unit != "web.service"
        self.pending()
        self.assertEqual(commit.commit(self.env, **self.kwargs()), "pending")
        self.assertEqual(self.writes(), [])
        self.assertEqual(self.env.calls[-1], ["reboot"])
        self.assertEqual(self.result(), ("pending", "health_failed"))

    def test_booted_old_slot(self):
        for error, expected in ((None, "rolled_back"), ("health_failed", "health_failed")):
            with self.subTest(error):
                self.pending("b", error)
                self.assertEqual(commit.commit(self.env, **self.kwargs()), "rolled_back")
                self.assertEqual(self.result(), ("rolled_back", expected))
                self.assertEqual(self.writes(), [])

    def test_interrupted_write(self):
        cases = (("verifying", None, "1"), ("writing", "b", "0"),
                 ("writing", "b", "1"), ("writing", "a", "0"))
        for previous, slot, available in cases:
            with self.subTest((previous, slot, available)):
                self.env.vars["upgrade_available"] = available
                state.write(self.env, previous, target="2.0", slot=slot)
                for file in (self.env.pending, self.env.part):
                    file.write_bytes(b"x")
                commit.commit(self.env, **self.kwargs())
                self.assertEqual(self.result(), ("failed", "interrupted"))
                self.assertFalse(self.env.pending.exists())
                self.assertFalse(self.env.part.exists())

    def test_switched_before_pending_was_recorded(self):
        # SWUpdate 切換 slot 後就斷電，開進新系統時狀態還是 writing
        state.write(self.env, "writing", target="2.0", slot="a")
        self.env.pending.write_bytes(b"x")
        self.assertEqual(commit.commit(self.env, **self.kwargs()), "committed")
        self.assertEqual(self.env.vars["upgrade_available"], "0")
        self.assertFalse(self.env.pending.exists())

    def test_already_confirmed_never_reboots(self):
        # fw_setenv 做完、狀態還沒寫就斷電。U-Boot 不會再回滾，重開只會無限循環
        self.env.vars["upgrade_available"] = "0"
        self.healthy = lambda unit: False
        self.pending()
        self.assertEqual(commit.main(self.env, **self.kwargs()), 0)
        self.assertEqual(self.result(), ("committed", None))
        self.assertNotIn(["reboot"], self.env.calls)

    def test_empty_or_missing_health_list_is_unhealthy(self):
        units = self.env.conf_dir / "health.units"
        for content in ("\n# 空的\n", None):
            with self.subTest(content):
                if content is None:
                    units.unlink()
                else:
                    units.write_text(content, encoding="utf-8")
                self.pending()
                self.assertEqual(commit.commit(self.env, **self.kwargs()), "pending")
                self.assertEqual(self.writes(), [])

    def test_flapping_unit_not_committed(self):
        checks = []

        def healthy(unit):
            checks.append(unit)
            return len(checks) % 4 in (1, 2)  # 一輪成功、一輪失敗

        self.healthy = healthy
        self.pending()
        self.assertEqual(commit.commit(self.env, **self.kwargs()), "pending")
        self.assertEqual(self.writes(), [])

    def test_idle_does_nothing(self):
        self.assertEqual(commit.commit(self.env, **self.kwargs()), "idle")
        self.assertEqual(self.env.calls, [])

    def test_commit_failure_is_reported_after_rollback(self):
        self.broken = {"fw_setenv"}
        self.pending()
        # 在新 slot 但確認不了 → 非零，讓 systemd 重開
        self.assertEqual(commit.main(self.env, **self.kwargs()), 1)
        self.assertEqual(self.result(), ("pending", "commit_failed"))
        self.env.cmdline.write_text("rpiota.slot=b\n")  # U-Boot 回滾
        self.assertEqual(commit.main(self.env, **self.kwargs()), 0)
        self.assertEqual(self.result(), ("rolled_back", "commit_failed"))

    def test_old_slot_never_exits_nonzero(self):
        self.pending("b")
        (self.env.ota_dir / "state.json.tmp").mkdir()
        self.assertEqual(commit.main(self.env, **self.kwargs()), 0)

    def test_still_reboots_if_reason_cannot_be_saved(self):
        self.broken = {"fw_printenv"}
        self.pending()
        (self.env.ota_dir / "state.json.tmp").mkdir()
        self.assertEqual(commit.main(self.env, **self.kwargs()), 1)

    def test_failed_reboot_keeps_health_failed(self):
        self.healthy = lambda unit: False
        self.broken = {"reboot"}
        self.pending()
        self.assertEqual(commit.main(self.env, **self.kwargs()), 1)
        self.assertEqual(self.result(), ("pending", "health_failed"))


if __name__ == "__main__":
    unittest.main()
