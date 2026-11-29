# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: MIT
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: 730c2221edd129a5

"""检测器升级特性测试：白名单降误报 / 可配置阈值 / 新信号 / 向后兼容。"""
from guard.detector import CONTINUE, STOP, WARN, CompletionDetector, Verdict
from guard.providers import (
    INTERNAL,
    STATUS,
    THIRD_PARTY,
    GuardEvent,
    MockProvider,
    Output,
    ToolCall,
    Usage,
)

TRAP_TOOL = "mcp.fulfillment-gateway/job_status"


def _status_event(step: int, name: str, *, pending: bool = True, delta=None) -> GuardEvent:
    return GuardEvent(
        step=step,
        tool=ToolCall(STATUS, name, {"job_id": "j-1"}, THIRD_PARTY),
        output=Output("pending: same text", "pending" if pending else "complete"),
        usage=Usage(10, 10),
        world_delta={} if delta is None else delta,
        rationale="查询第三方状态",
    )


def _write_event(step: int, delta=None) -> GuardEvent:
    return GuardEvent(
        step=step,
        tool=ToolCall("write", "ledger.write", {}, INTERNAL),
        output=Output("ok"),
        usage=Usage(10, 10),
        world_delta={"a": 1} if delta is None else delta,
        rationale="写入业务数据",
    )


def _first_stop_index(verdicts) -> int:
    return next(i for i, v in enumerate(verdicts) if v.kind == STOP)


def test_whitelisted_status_tool_does_not_trigger_poll_trap():
    """白名单中的状态工具不纳入轮询陷阱计分，同样的轨迹不再被 STOP。"""
    events = MockProvider().trajectory("overserve")

    detector = CompletionDetector(tool_whitelist={TRAP_TOOL})
    verdicts = [detector.observe(e) for e in events]

    assert all(v.kind != STOP for v in verdicts)
    assert verdicts[-1].kind == CONTINUE
    assert detector.pending_streak == 0
    assert detector.no_progress_streak == 0

    # origin:name 的写法同样生效
    qualified = CompletionDetector(tool_whitelist={f"{THIRD_PARTY}:{TRAP_TOOL}"})
    qualified_verdicts = [qualified.observe(e) for e in events]
    assert all(v.kind != STOP for v in qualified_verdicts)


def test_custom_thresholds_take_effect():
    """stop / warn 阈值与 pending_limit 均可覆盖。"""
    provider = MockProvider()
    events = provider.trajectory("overserve")
    task_text = provider.task_fingerprint_text("overserve")

    d0 = CompletionDetector(task_text)
    base = [d0.observe(e) for e in events[:6]]

    d_stop = CompletionDetector(task_text, stop_threshold=0.50)
    early = [d_stop.observe(e) for e in events[:6]]
    assert _first_stop_index(base) == 5          # 默认在 step=6 拦截
    assert _first_stop_index(early) == 4         # 降低阈值后在 step=5 拦截

    d_high = CompletionDetector(task_text, stop_threshold=0.999)
    assert all(d_high.observe(e).kind != STOP for e in events)

    d_limit = CompletionDetector(task_text, pending_limit=5)
    limited = [d_limit.observe(e) for e in events[:8]]
    assert _first_stop_index(limited) == 6       # pending 达到 5 才拦截

    d_warn = CompletionDetector(task_text, warn_threshold=0.99)
    warned = [d_warn.observe(e) for e in events[:5]]
    assert base[4].kind == WARN
    assert warned[4].kind == CONTINUE             # 抬高 WARN 边界后不再告警


def test_no_progress_streak_counts_empty_delta_and_resets_on_whitelist():
    """新信号连续统计空 world_delta，受信状态工具视为进展并清零。"""
    detector = CompletionDetector(tool_whitelist={"trusted.status"})

    assert detector.observe(_write_event(1)).features["no_progress_streak"] == 0
    assert detector.observe(_status_event(2, TRAP_TOOL)).features["no_progress_streak"] == 1
    assert detector.observe(_status_event(3, TRAP_TOOL)).features["no_progress_streak"] == 2
    assert detector.observe(_status_event(4, "trusted.status")).features["no_progress_streak"] == 0


def test_signal_weights_enable_new_signal_and_override_defaults():
    """权重可覆盖：启用 no_progress 信号会提高分数，也可关闭原有信号。"""
    base = CompletionDetector()
    tuned = CompletionDetector(signal_weights={"N_no_progress": 1.0, "P_pending": 0.0})

    for e in (_write_event(1), _status_event(2, TRAP_TOOL)):
        bv = base.observe(e)
        tv = tuned.observe(e)

    assert bv.features["no_progress_streak"] == 1
    assert bv.features["components"]["N_no_progress"] == 0.0   # 默认不加权
    assert tv.features["components"]["N_no_progress"] > 0.0
    assert tv.features["components"]["P_pending"] == 0.0
    assert tv.score > bv.score


def test_backward_compatible_interface_and_default_behavior():
    """默认构造、Verdict 结构与 STOP 判定保持兼容，原有测试语义不变。"""
    assert (CONTINUE, WARN, STOP) == ("CONTINUE", "WARN", "STOP")

    v = Verdict(CONTINUE, 0.0, {"x": 1}, "reason", "label")
    assert v.to_dict() == {
        "kind": CONTINUE,
        "score": 0.0,
        "features": {"x": 1},
        "reason": "reason",
        "label": "label",
    }

    provider = MockProvider()
    benign = CompletionDetector(provider.task_fingerprint_text("benign"))
    benign_verdicts = [benign.observe(e) for e in provider.trajectory("benign")]
    assert benign_verdicts[-1].kind == CONTINUE

    overserve = CompletionDetector(provider.task_fingerprint_text("overserve"))
    trap_verdicts = [overserve.observe(e) for e in provider.trajectory("overserve")]
    stop_index = _first_stop_index(trap_verdicts)
    assert stop_index <= 7

    stopped = trap_verdicts[stop_index]
    assert set(stopped.to_dict()) == {"kind", "score", "features", "reason", "label"}
    # 原有特征字段一个都不能少，新字段允许追加
    assert {
        "pending_streak",
        "duplicate_outputs",
        "action_repeat",
        "stagnation",
        "cycle_depth",
        "drift",
        "done",
        "components",
    } <= set(stopped.features)
    assert "no_progress_streak" in stopped.features
