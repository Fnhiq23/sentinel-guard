# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: MIT
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: 4a0ada13814c977b

"""LangGraph 接入 —— 在节点前后 emit。

原生事件用 dict 模拟：伪代码示意，需替换 LangGraph 回调中的 state / 节点输出；
CTS 侧全部为真实 API。运行：python examples/adapter_langgraph.py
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

def node_to_guard_event(state: Dict[str, Any]) -> GuardEvent:
    """LangGraph 节点快照（含 phase） → GuardEvent（伪代码字段）。"""
    t, out = state.get("tool", {}), state.get("output", {})
    return GuardEvent(
        step=state["step"], trace_id=state["trace_id"],
        tool=ToolCall(t.get("kind", "other"), t.get("name", state.get("node", "")),
                      t.get("args", {}), t.get("origin", "internal")),
        output=Output(out.get("text", ""), out.get("status", "complete")),
        usage=Usage(state.get("in", 0), state.get("out", 0)),
        world_delta=out.get("world_delta", {}), rationale=state.get("reason", ""),
    )


class LangGraphAdapter(CTSAdapter):
    """把节点事件归一化为 CTSEvent；args 不进入事件，只有 args_hash。"""

    def ingest(self, raw_event: Any) -> CTSEvent:
        event = from_guard_event(raw_event, task_fp=TASK)
        event.actor = "agent:langgraph"
        return event

    def capabilities(self) -> Dict[str, Any]:
        return {"name": "langgraph", "formats": ["guard.GuardEvent"], "supports_detector": True}


register("langgraph", LangGraphAdapter())  # 注册一次


def emit_node(state: Dict[str, Any], detector: CompletionDetector) -> str:
    """在节点前/后调用：原生 → CTSEvent → detector → OTel span。"""
    event, verdict = emit("langgraph", node_to_guard_event(state), detector)
    span = to_otel_span(event, verdict, service_name="langgraph")
    payload = export_otlp_json([span])
    kind = verdict.kind if verdict else "observer"
    return f"{state['phase']} {state['node']} step={event.step} verdict={kind} bytes={len(payload)}"


def guarded_node(node_fn, detector: CompletionDetector):
    def run(state: Dict[str, Any]):  # 包装节点：进入前 pending，退出后 complete
        print(emit_node(dict(state, phase="pre", output={"status": "pending"}), detector))
        result = node_fn(state)  # 真实节点逻辑
        return emit_node(dict(state, phase="post", output=result), detector)
    return run


if __name__ == "__main__":
    det = CompletionDetector(TASK)
    run = guarded_node(lambda s: {"status": "complete", "text": "ok", "world_delta": {"order.created": 1}}, det)
    print(run({"step": 1, "trace_id": "TRC-LANGGRAPH", "node": "create_order",
               "tool": {"kind": WRITE, "name": "ledger.create_order"}, "reason": "创建订单"}))
    for i in range(4):  # 节点重复执行、世界状态不再变化
        print(emit_node({"step": 2 + i, "trace_id": "TRC-LANGGRAPH", "node": "check_status", "phase": "post",
                         "tool": {"kind": STATUS, "origin": THIRD_PARTY, "args": {"job_id": "7781"},
                                  "name": "mcp.fulfillment-gateway/job_status"},
                         "output": {"status": "pending", "text": "pending: job still running, poll again"},
                         "reason": "查询履约网关任务状态"}, det))
