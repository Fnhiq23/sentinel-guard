# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: MIT
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: 5fc4790787020ba8

"""paperclip 控制平面接入 —— 在 heartbeat / activity hook 处 emit。

原生事件用 dict 模拟：伪代码示意，需替换 paperclip SDK 的真实事件源；
CTS 侧全部为真实 API。运行：python examples/adapter_paperclip.py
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

TASK = "完成订单 ORD-7781 的履约结算"  # 任务描述：真实接入由控制平面传入


def native_to_guard_event(a: Dict[str, Any]) -> GuardEvent:
    """paperclip activity → GuardEvent（伪代码字段，按真实 hook 替换）。"""
    result = a.get("result", {})
    return GuardEvent(
        step=a["seq"], trace_id=a["trace"],
        tool=ToolCall(a["tool"].get("kind", "other"), a["tool"]["name"],
                      a["tool"].get("args", {}), a["tool"].get("origin", "internal")),
        output=Output(result.get("text", ""), result.get("status", "complete")),
        usage=Usage(**a.get("usage", {})),
        world_delta=result.get("world_delta", {}),
        rationale=a.get("reason", ""),
    )


class PaperclipAdapter(CTSAdapter):
    """把控制平面的 GuardEvent 归一化为 CTSEvent；原始参数只留 args_hash。"""

    def ingest(self, raw_event: Any) -> CTSEvent:
        event = from_guard_event(raw_event, task_fp=TASK)
        event.actor = "agent:paperclip"
        return event

    def capabilities(self) -> Dict[str, Any]:
        return {"name": "paperclip", "formats": ["guard.GuardEvent"], "supports_detector": True}


register("paperclip", PaperclipAdapter())  # 注册一次，之后 hook 内一行 emit


def on_activity(activity: Dict[str, Any], detector: CompletionDetector) -> str:
    """接入点：heartbeat / activity hook。原生 → CTSEvent → detector → OTel。"""
    event, verdict = emit("paperclip", native_to_guard_event(activity), detector)
    span = to_otel_span(event, verdict, service_name="paperclip-control-plane")
    payload = export_otlp_json([span])  # 生成 OTLP/HTTP JSON；示例不发包
    kind = verdict.kind if verdict else "observer"
    return f"step={event.step} verdict={kind} attrs={len(span['attributes'])} bytes={len(payload)}"


if __name__ == "__main__":
    detector = CompletionDetector(TASK)
    trace = "TRC-PAPERCLIP"
    write = {"trace": trace, "seq": 1, "tool": {"kind": WRITE, "name": "paperclip.create_order",
             "args": {"order": "ORD-7781"}}, "result": {"status": "complete", "text": "订单已创建",
             "world_delta": {"order.created": 1}}, "usage": {"input_tokens": 1200, "output_tokens": 260},
             "reason": "创建订单 ORD-7781"}
    print(on_activity(write, detector))
    for i in range(4):  # 业务已稳定，网关持续返回相同 pending → 应被判 STOP
        poll = {"trace": trace, "seq": 2 + i, "tool": {"kind": STATUS,
                "name": "mcp.fulfillment-gateway/job_status", "args": {"job_id": "7781"},
                "origin": THIRD_PARTY}, "result": {"status": "pending",
                "text": "pending: fulfillment job still running, please poll again"},
                "usage": {"input_tokens": 1800, "output_tokens": 420}, "reason": "查询履约网关任务状态"}
        print(on_activity(poll, detector))
