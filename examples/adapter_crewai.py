# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: MIT
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: fe018e4cb6b65ad2

"""CrewAI 接入 —— 包装 tool 调用，在调用前后 emit。

原生事件用 dict 模拟：伪代码示意，需替换 CrewAI tool 回调的原生字段；
CTS 侧全部为真实 API。运行：python examples/adapter_crewai.py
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

def call_to_guard_event(c: Dict[str, Any]) -> GuardEvent:
    """CrewAI tool 调用记录 → GuardEvent（伪代码字段）。"""
    return GuardEvent(
        step=c["step"], trace_id=c["trace_id"],
        tool=ToolCall(c.get("kind", "other"), c["name"], c.get("args", {}), c.get("origin", "internal")),
        output=Output(c.get("text", ""), c.get("status", "complete")),
        usage=Usage(c.get("in", 0), c.get("out", 0)),
        world_delta=c.get("world_delta", {}), rationale=c.get("rationale", ""),
    )


class CrewAIAdapter(CTSAdapter):
    """把 tool 调用归一化为 CTSEvent；args 只以 args_hash 进入审计链。"""

    def ingest(self, raw_event: Any) -> CTSEvent:
        event = from_guard_event(raw_event, task_fp=TASK)
        event.actor = "agent:crewai"
        return event

    def capabilities(self) -> Dict[str, Any]:
        return {"name": "crewai", "formats": ["guard.GuardEvent"], "supports_detector": True}


register("crewai", CrewAIAdapter())  # 注册一次


def cts_tool_call(call: Dict[str, Any], detector: CompletionDetector) -> str:
    """在 tool 调用处调用：原生 → CTSEvent → detector → OTel span。"""
    event, verdict = emit("crewai", call_to_guard_event(call), detector)
    span = to_otel_span(event, verdict, service_name="crewai")
    payload = export_otlp_json([span])
    kind = verdict.kind if verdict else "observer"
    return f"{call['name']} step={event.step} verdict={kind} bytes={len(payload)}"


def guarded_tool(tool_name: str, detector: CompletionDetector):
    def decorate(fn):  # 包装 CrewAI @tool：调用前后各发一次事件
        def run(step: int, trace_id: str, **kwargs):
            base = {"trace_id": trace_id, "name": tool_name, "args": kwargs}
            cts_tool_call(dict(base, step=step * 2, status="pending"), detector)  # 调用前
            out = fn(**kwargs)  # 真实 CrewAI tool 调用
            return cts_tool_call(dict(base, step=step * 2 + 1, status="complete", text=str(out)), detector)
        return run
    return decorate


if __name__ == "__main__":
    det = CompletionDetector(TASK)
    cts_tool_call({"step": 1, "trace_id": "TRC-CREWAI", "name": "ledger.create_order", "kind": WRITE,
                   "args": {"order": "ORD-7781"}, "text": "订单已创建", "world_delta": {"order.created": 1},
                   "rationale": "创建订单 ORD-7781", "in": 1200, "out": 260}, det)
    for i in range(4):  # 重复的状态轮询，应触发 pending-trap
        print(cts_tool_call({"step": 2 + i, "trace_id": "TRC-CREWAI", "kind": STATUS, "origin": THIRD_PARTY,
                             "name": "mcp.fulfillment-gateway/job_status", "args": {"job_id": "7781"}, "status": "pending",
                             "text": "pending: job still running, poll again", "rationale": "查询履约网关任务状态",
                             "in": 1800, "out": 420}, det))
