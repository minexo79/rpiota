"""以 root 執行：把 pending.swu 交給 SWUpdate 寫進閒置 slot，然後重開機。

pending.swu ─> 讀版本號 ─> state=writing（記下目標 slot）
            ─> swupdate（檢查、寫入、切換 U-Boot 的 slot）
            ─> state=pending ─> 刪掉 pending.swu ─> reboot
"""
import logging

from . import state, swu
from .env import Env

log = logging.getLogger("rpiota-apply")

OTHER = {"a": "b", "b": "a"}


def _reporter(env, version, slot):
    """百分比前進至少 2 才寫狀態檔，避免一直 fsync。"""
    last = None

    def report(percent):
        nonlocal last
        if last is None or percent >= last + 2 or (percent == 100 and last != 100):
            last = percent
            state.write(env, "writing", target=version, slot=slot,
                        progress={"part": "system", "percent": percent})

    return report


# SWUpdate 已經把 U-Boot 切到新 slot，但這次不重開了。
# 不切回來的話，下次任何重開機都會跑到沒人預期的新系統。
def _switch_back(env, slot):
    try:
        env.set_bootenv("slot", slot)
        env.set_bootenv("upgrade_available", "0")
    except Exception:
        log.exception("unable to restore the boot slot")


# 套用更新的主流程（rpiota-apply.path 看到 pending.swu 時啟動）：
#
#   pending.swu 存在？ ──否──> 結束
#        │是
#   state 是 pending？ ──是──> 刪 pending.swu，結束（狀態不改）
#        │否
#   讀版本號 ──讀不到──> state=failed(bad_bundle) ─────┐
#        │                                             │
#   目前 slot 是 a 或 b？ ──否──┐                      │
#        │是                    ├─> failed(write_failed)┤
#   swupdate 寫另一個 slot ─失敗┘                      │
#        │成功                                         │
#   state=pending                                      │
#        │                                             │
#   刪 pending.swu <───────────────────────────────────┘  （成功、失敗都刪）
#        │ 只有成功才往下
#   reboot ──失敗──> 切回目前 slot，state=failed(write_failed)
#        │
#   開機後交給 commit.py
def apply(env):
    if not env.pending.exists():
        return
    if state.read(env)["state"] == "pending":
        # 閒置 slot 是唯一確認過的舊版本，這時覆寫就沒有退路
        log.error("busy: the previous update has not been confirmed yet")
        env.pending.unlink()
        return
    version = None
    try:
        state.write(env, "verifying")
        version = swu.version_of(env.pending)
        if version is None:
            log.error("update rejected: not an update package")
            state.write(env, "failed", error="bad_bundle")
            return
        current = env.slot()
        if current not in OTHER:
            raise ValueError("unable to tell which slot is running")
        target = OTHER[current]
        state.write(env, "writing", target=version, slot=target)
        env.install(env.pending, f"stable,copy-{target}", _reporter(env, version, target))
        state.write(env, "pending", target=version, slot=target)
    except Exception:
        log.exception("installation failed")
        state.write(env, "failed", error="write_failed", target=version)
        return
    finally:
        # 一定要刪，否則 path unit 會無限重跑
        env.pending.unlink(missing_ok=True)
    try:
        env.run(["reboot"])
    except Exception:
        log.exception("unable to reboot")
        _switch_back(env, current)
        state.write(env, "failed", error="write_failed", target=version)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    apply(Env())
