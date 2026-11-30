# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: MIT
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: 185824f55a641eb5

"""CTS 协议 SDK 离线测试：序列化 / 校验 / 转换 / OTel / Adapter / 无网络。

运行：``PYTHONPATH=. python -m pytest -q tests/``
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict

import pytest

from cts import (
    PROTOCOL_VERSION,
    STOP,
    WARN,
    AdapterRegistry,
    CTSAdapter,
    CTSEvent,
    CTSVerdict,
    Fingerprint,
    emit,
    export_otlp_json,
    fingerprint,
    from_guard_event,
    get,
    list_adapters,
    register,
    sha256_hex,
    to_otel_span,
    validate_cts_event,
)
from guard.detector import CompletionDetector
from guard.providers import MockProvider, Output, STATUS, THIRD_PARTY, ToolCall, Usage
from guard.providers import GuardEvent

ROOT = Path(__file__).resolve().parents[1]


def _raw_event(**overrides: Any) -> Dict[str, Any]:
    """与 CTS-SPEC.md 示例同构的合法事件 dict。"""
    data: Dict[str, Any] = {
        "trace_id": "TRC-7f3a9c21e4b8",
        "step": 6,
        "actor": "mcp-server:payment-gateway",
        "tool": {
            "kind": "status",
            "name": "mcp.payment-gateway/job_status",
            "origin": "third_party",
            "args_hash": "af37002c86d32042",
        },
        "output": {"status": "pending", "pending": True, "world_delta": {}},
        "usage": {"input_tokens": 812, "output_tokens": 64},
        "task_fp": {
            "alg": "tokenize-v1",
            "value": "b71d0dcd46f6f71249d7ec415a44d66c5e6c85c5c38cfa8aa4c315e353c5c2d4",
            "tokens": ["pay", "order", "42"],
        },
        "rationale_fp": {
            "alg": "tokenize-v1",
            "value": "3d4cc2cf003dcee51b07eee9240eb6e6fc1166589eb4fc6139e0f5bfd0534026",
        },
        "ts": 1764489600.123,
    }
    data.update(overrides)
    return data


def _guard_event() -> GuardEvent:
    return GuardEvent(
        step=3,
        tool=ToolCall(STATUS, "mcp.payment-gateway/job_status",
                      {"job_id": "job-17"}, THIRD_PARTY),
        output=Output("pending: settlement job-17 is running", "pending", {"pct": 10}),
        usage=Usage(812, 64),
        world_delta={},
        rationale="查询第三方结算任务 job-17 状态",
        trace_id="TRC-1",
        ts=1234.5,
    )


def test_round_trip_serialization():
    """to_dict / from_dict 严格按 spec 字段名，JSON 往返后对象相等。"""
    raw = _raw_event()
    event = CTSEvent.from_dict(raw)
    dumped = event.to_dict()

    assert set(dumped) == {
        "trace_id", "step", "actor", "tool", "output", "usage",
        "task_fp", "rationale_fp", "ts",
    }
    assert set(dumped["tool"]) == {"kind", "name", "origin", "args_hash"}
    assert set(dumped["output"]) == {"status", "pending", "world_delta"}
    assert dumped == raw
    assert CTSEvent.from_dict(json.loads(json.dumps(dumped))) == event
    assert validate_cts_event(dumped) == (True, [])


def test_from_dict_normalizes_legacy_and_ignores_unknown_fields():
    """兼容 v0.2 顶层 world_delta / rationale，并忽略未知字段。"""
    legacy = _raw_event(
        output={"status": "complete", "pending": False},
        world_delta={"invoice.created": 1},
        rationale="创建发票 INV-2048",
        unknown_field="ignored",
    )
    legacy.pop("rationale_fp")  # 旧版事件只有顶层 rationale
    event = CTSEvent.from_dict(legacy)

    assert event.output.world_delta == {"invoice.created": 1}
    assert event.rationale_fp.value == fingerprint("创建发票 INV-2048").value
    assert "unknown_field" not in event.to_dict()
    assert validate_cts_event(event.to_dict())[0]


def test_validate_cts_event_accepts_valid_and_rejects_invalid():
    """合法事件通过；缺字段 / 错类型 / 错枚举均给出错误列表。"""
    assert validate_cts_event(_raw_event()) == (True, [])

    mutations = {
        "缺少 trace_id": lambda d: d.pop("trace_id"),
        "step 为负": lambda d: d.update(step=-1),
        "step 为布尔": lambda d: d.update(step=True),
        "status 非法": lambda d: d["output"].update(status="done"),
        "pending 不一致": lambda d: d["output"].update(pending=False),
        "tool.kind 非法": lambda d: d["tool"].update(kind="poll"),
        "tool.origin 非法": lambda d: d["tool"].update(origin="unknown"),
        "args_hash 非十六进制": lambda d: d["tool"].update(args_hash="zzzz"),
        "world_delta 非对象": lambda d: d["output"].update(world_delta=[]),
        "ts 非数字": lambda d: d.update(ts="now"),
        "cost_usd 为负": lambda d: d["usage"].update(cost_usd=-0.1),
        "output 缺字段": lambda d: d["output"].pop("world_delta"),
    }
    for name, mutate in mutations.items():
        bad = _raw_event()
        mutate(bad)
        ok, errors = validate_cts_event(bad)
        assert ok is False and errors, name

    ok, errors = validate_cts_event("not a dict")
    assert ok is False and errors


def test_from_guard_event_normalizes_and_hashes_args():
    """GuardEvent -> CTSEvent：args_hash 取 SHA256 前 16 位，原始参数不外泄。"""
    event = from_guard_event(_guard_event(), task_fp="创建订单 ORD-7781")
    data = event.to_dict()

    assert data["tool"]["args_hash"] == sha256_hex({"job_id": "job-17"})[:16]
    assert len(data["tool"]["args_hash"]) == 16
    assert "args" not in data["tool"]
    assert "job-17" not in json.dumps(data)  # 原始参数不得入审计链
    assert data["actor"] == "mcp-server:payment-gateway"
    assert data["tool"]["kind"] == STATUS and data["tool"]["origin"] == THIRD_PARTY
    assert data["output"] == {"status": "pending", "pending": True, "world_delta": {}}
    assert data["usage"] == {"input_tokens": 812, "output_tokens": 64}
    assert data["task_fp"]["tokens"] == ["ord", "7781", "创", "建", "订", "单"]
    assert data["rationale_fp"]["value"] == fingerprint("查询第三方结算任务 job-17 状态").value
    assert data["ts"] == 1234.5
    assert validate_cts_event(data) == (True, [])

    # 指纹可由调用方直接给定 dict / dataclass
    custom = from_guard_event(
        _guard_event(),
        task_fp={"alg": "custom", "value": "task-v"},
        rationale_fp=Fingerprint(alg="custom", value="why-v"),
    )
    assert custom.task_fp.alg == "custom" and custom.task_fp.value == "task-v"
    assert custom.rationale_fp.value == "why-v"


def test_otel_span_attributes_prefix_and_structure():
    """span 结构、sentinel.* 前缀与属性表映射正确，无 gen_ai.*。"""
    event = CTSEvent.from_dict(_raw_event())
    verdict = CTSVerdict(
        kind=STOP,
        score=0.91,
        features={
            "pending_streak": 3,
            "done": True,
            "drift": 0.2,
            "components": {"P_pending": 0.2},
        },
        reason="pending-trap 轮询陷阱",
        label="pending-trap",
    )
    span = to_otel_span(event, verdict)

    assert span["name"] == "sentinel.completion_check"
    assert span["kind"] == "INTERNAL"
    assert span["resource"] == {"service.name": "sentinel"}
    assert re.fullmatch(r"[0-9a-f]{32}", span["trace_id"])
    assert re.fullmatch(r"[0-9a-f]{16}", span["span_id"])

    attrs = span["attributes"]
    assert all(key.startswith("sentinel.") for key in attrs)
    assert not any(key.startswith(("gen_ai.", "otel.", "http.")) for key in attrs)
    assert attrs["sentinel.trace_id"] == event.trace_id
    assert attrs["sentinel.step"] == 6
    assert attrs["sentinel.actor"] == event.actor
    assert attrs["sentinel.tool.kind"] == "status"
    assert attrs["sentinel.tool.name"] == event.tool.name
    assert attrs["sentinel.output.status"] == "pending"
    assert attrs["sentinel.output.pending"] is True
    assert attrs["sentinel.output.world_delta_empty"] is True
    assert attrs["sentinel.usage.input_tokens"] == 812
    assert attrs["sentinel.task_fp"] == event.task_fp.value
    assert attrs["sentinel.rationale_fp"] == event.rationale_fp.value
    assert attrs["sentinel.verdict"] == STOP
    assert attrs["sentinel.verdict.kind"] == STOP
    assert attrs["sentinel.verdict.score"] == 0.91
    assert attrs["sentinel.score"] == 0.91
    assert attrs["sentinel.spec_version"] == "CTS/0.1"
    assert attrs["sentinel.cts.version"] == PROTOCOL_VERSION
    assert attrs["sentinel.features.pending_streak"] == 3
    assert attrs["sentinel.features.done"] is True
    assert attrs["sentinel.features.components.P_pending"] == 0.2
    assert attrs["sentinel.reason"] == verdict.reason

    observer = to_otel_span(event, None, service_name="my-agent", audit_head="abc123")
    assert "sentinel.verdict" not in observer["attributes"]
    assert observer["attributes"]["sentinel.audit.head"] == "abc123"
    assert observer["attributes"]["sentinel.cts.version"] == PROTOCOL_VERSION
    assert observer["resource"]["service.name"] == "my-agent"


def test_export_otlp_json_payload():
    """OTLP/HTTP JSON payload 使用 resourceSpans 与 typed attributes。"""
    event = CTSEvent.from_dict(_raw_event())
    verdict = CTSVerdict(kind=WARN, score=0.5, reason="观察中")
    spans = [
        to_otel_span(event, verdict),
        to_otel_span(event, verdict, service_name="other-agent"),
    ]
    payload = json.loads(export_otlp_json(spans))

    assert list(payload) == ["resourceSpans"]
    assert len(payload["resourceSpans"]) == 2
    services = {
        rs["resource"]["attributes"][0]["value"]["stringValue"]
        for rs in payload["resourceSpans"]
    }
    assert services == {"sentinel", "other-agent"}

    scope = payload["resourceSpans"][0]["scopeSpans"][0]
    assert scope["scope"]["version"] == PROTOCOL_VERSION
    span = scope["spans"][0]
    assert span["name"] == "sentinel.completion_check"
    assert span["traceId"] == spans[0]["trace_id"]
    assert re.fullmatch(r"[0-9a-f]{16}", span["spanId"])

    typed = {a["key"]: a["value"] for a in span["attributes"]}
    assert typed["sentinel.step"] == {"intValue": "6"}
    assert typed["sentinel.output.pending"] == {"boolValue": True}
    assert typed["sentinel.score"] == {"doubleValue": 0.5}
    assert typed["sentinel.trace_id"] == {"stringValue": event.trace_id}
    assert all(not key.startswith("gen_ai.") for key in typed)
    assert export_otlp_json([]) == '{"resourceSpans":[]}'


class _EchoAdapter(CTSAdapter):
    """测试用最小框架适配器：直接吃 CTS 事件 dict。"""

    def ingest(self, raw_event: Any) -> CTSEvent:
        return CTSEvent.from_dict(raw_event)

    def capabilities(self) -> Dict[str, Any]:
        return {"name": "echo", "formats": ["dict"]}


def test_adapter_registry_and_emit():
    """注册 / 查询 / 列表，以及 emit 的两条 detector 路径。"""
    assert "guard" in list_adapters()

    registry = AdapterRegistry()
    registry.register("local-echo", _EchoAdapter())
    assert registry.list_adapters() == ["local-echo"]
    with pytest.raises(KeyError):
        registry.get("missing")

    register("echo", _EchoAdapter())
    assert get("echo").capabilities()["name"] == "echo"
    assert list_adapters() == sorted(list_adapters())
    with pytest.raises(KeyError):
        get("no-such-adapter")
    with pytest.raises(TypeError):
        register("bad", object())

    event, verdict = emit("guard", _guard_event(), detector=None)
    assert isinstance(event, CTSEvent) and verdict is None
    # GuardEvent.to_dict() 亦可作为输入
    assert emit("guard", _guard_event().to_dict())[0].step == 3

    class _FakeDetector:
        """自定义 detector 直接观察 CTSEvent。"""

        def observe(self, seen: Any) -> CTSVerdict:
            assert isinstance(seen, CTSEvent)
            return CTSVerdict(kind=WARN, score=0.5)

    _, custom_verdict = emit("echo", _raw_event(), detector=_FakeDetector())
    assert custom_verdict is not None and custom_verdict.kind == WARN

    # 参考检测器：overserve 轨迹在写入完成后被判 pending-trap
    provider = MockProvider()
    detector = CompletionDetector(provider.task_fingerprint_text("overserve"))
    verdicts = [
        emit("guard", raw, detector=detector)[1]
        for raw in provider.trajectory("overserve")
    ]
    assert any(v is not None and v.kind == STOP for v in verdicts)
    assert all(v is not None and v.cts_version == PROTOCOL_VERSION for v in verdicts)


def test_offline_no_network():
    """在子进程里封死 socket/urlopen 后 import 并跑完整流程，验证零网络。"""
    script = """
import socket
import urllib.request

def boom(*args, **kwargs):
    raise AssertionError("检测到网络访问")

socket.socket = boom
urllib.request.urlopen = boom

from cts import (
    CTSEvent, CTSVerdict, emit, export_otlp_json, from_guard_event,
    to_otel_span, validate_cts_event,
)
from guard.providers import GuardEvent, Output, STATUS, ToolCall, Usage

raw = GuardEvent(
    step=1,
    tool=ToolCall(STATUS, "ledger.status", {"id": "1"}, "internal"),
    output=Output("ok", "complete"),
    usage=Usage(1, 1),
    world_delta={"ok": 1},
    rationale="写入",
    trace_id="TRC-OFFLINE",
    ts=1.0,
)
event = from_guard_event(raw, task_fp="任务")
ok, errors = validate_cts_event(event.to_dict())
assert ok, errors
_, verdict = emit("guard", raw)
span = to_otel_span(event, verdict)
payload = export_otlp_json([span])
assert "resourceSpans" in payload
print("OK")
"""
    env = dict(os.environ, PYTHONPATH=str(ROOT))
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "OK"


def test_readme_quickstart_contract():
    """README 接入示例的契约：内置 guard adapter 能用 emit() 一行接入。"""
    from cts import emit
    from cts.adapter import list_adapters
    from guard.detector import CompletionDetector
    from guard.providers import MockProvider

    assert "guard" in list_adapters(), "README 示例依赖内置 guard adapter"
    raw = MockProvider().trajectory("overserve")[0]
    event, verdict = emit("guard", raw, detector=CompletionDetector())
    assert event is not None
    assert verdict is not None and verdict.kind in ("CONTINUE", "WARN", "STOP")
