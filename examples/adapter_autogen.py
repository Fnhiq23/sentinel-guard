# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: MIT
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: a8c79a0635fa68fc

"""AutoGen 接入 —— 在事件 hook 处 emit。

原生事件用 dict 模拟：伪代码示意，需替换 AutoGen 事件 hook 的真实 payload；
CTS 侧全部为真实 API。运行：python examples/adapter_autogen.py
"""
from __future__ import annotations

import pathlib
import sys
from typing import Any, Dict

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from cts import (  # noqa: E402
    CTSEvent, CTSAdapter, emit, export_otlp_json, from_guard_event,
    register, to_otel_span,
)
from guard.detector import CompletionDetector  # noqa: E402
from guard.providers import (  # noqa: E402
    GuardEvent, Output, STATUS, THIRD_PARTY, ToolCall, Usage, WRITE,
)

TASK = "完成订单 ORD-7781 的履约结算"


def hook_to_guard_event(e: Dict[str, Any]) -> GuardEvent:
    """AutoGen 事件 hook payload → GuardEvent（伪代码字段）。"""
    p = e.get("payload", {})
    out = p.get("output", {})
    return GuardEvent(
        step=e["step"], trace_id=e["trace_id"],
        tool=ToolCall(p.get("kind", "other"), p.get("tool", ""), p.get("args", {}),
                      p.get("origin", "internal")),
        output=Output(out.get("text", ""), out.get("status", "complete")),
        usage=Usage(p.get("in", 0), p.get("out", 0)),
        world_delta=out.get("world_delta", {}), rationale=p.get("rationale", ""),
    )


class AutoGenAdapter(CTSAdapter):
    """把 hook 事件归一化为 CTSEvent；仅携带工具参数摘要。"""

    def ingest(self, raw_event: Any) -> CTSEvent:
        event = from_guard_event(raw_event, task_fp=TASK)
        event.actor = "agent:autogen"
        return event

    def capabilities(self) -> Dict[str, Any]:
        return {"name": "autogen", "formats": ["guard.GuardEvent"], "supports_detector": True}


register("autogen", AutoGenAdapter())  # 注册一次


def on_event(event: Dict[str, Any], detector: CompletionDetector) -> str:
    """接入点：注册到 AutoGen 的 event hook；原生 → CTS → 判定 → OTel。"""
    evt, verdict = emit("autogen", hook_to_guard_event(event), detector)
    span = to_otel_span(evt, verdict, service_name="autogen")
    payload = export_otlp_json([span])
    kind = verdict.kind if verdict else "observer"
    return f"{event['type']} step={evt.step} verdict={kind} bytes={len(payload)}"


if __name__ == "__main__":
    det = CompletionDetector(TASK)
    tid = "TRC-AUTOGEN"
    print(on_event({"type": "ToolCallEvent", "step": 1, "trace_id": tid, "payload": {
        "kind": WRITE, "tool": "ledger.create_order", "args": {"order": "ORD-7781"},
        "output": {"status": "complete", "text": "订单已创建", "world_delta": {"order.created": 1}},
        "rationale": "创建订单 ORD-7781", "in": 1200, "out": 260}}, det))
    for i in range(4):  # 原生 hook 持续投递相同的 pending 状态
        print(on_event({"type": "ToolCallEvent", "step": 2 + i, "trace_id": tid, "payload": {
            "kind": STATUS, "tool": "mcp.fulfillment-gateway/job_status",
            "origin": THIRD_PARTY, "args": {"job_id": "7781"},
            "output": {"status": "pending", "text": "pending: job still running, poll again"},
            "rationale": "查询履约网关任务状态", "in": 1800, "out": 420}}, det))
