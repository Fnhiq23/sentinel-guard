# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: MIT
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: 418013d5392204eb

"""框架无关 Adapter 抽象与注册机制。

任意 Agent 框架（paperclip / crewai / autogen / langgraph / mcp）只要实现
:class:`CTSAdapter` 的两个方法并注册名称，即可通过 :func:`emit` 一行接入：

    from cts import emit
    event, verdict = emit("guard", raw_event, detector)

本模块仅做本地数据转换；import、注册与 emit 均不发起网络请求。
"""
from __future__ import annotations

import time
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Mapping, Optional, Tuple

from guard.detector import CompletionDetector
from guard.providers import GuardEvent, Output, ToolCall, Usage

from .events import CTSEvent, CTSVerdict, SPEC_VERSION, from_guard_event


# --------------------------------------------------------------------------- #
# Adapter 抽象
# --------------------------------------------------------------------------- #
class CTSAdapter(ABC):
    """把某个框架的原始事件归一化为 CTSEvent 的适配器。"""

    @abstractmethod
    def ingest(self, raw_event: Any) -> CTSEvent:
        """把框架原始事件转成标准 CTS 事件。"""

    @abstractmethod
    def capabilities(self) -> Dict[str, Any]:
        """声明适配器能力，供控制平面发现与选择。"""


class GuardEventAdapter(CTSAdapter):
    """包装现有 guard.providers.GuardEvent 的参考适配器。"""

    def ingest(self, raw_event: Any) -> CTSEvent:
        if isinstance(raw_event, GuardEvent):
            return from_guard_event(raw_event)
        if isinstance(raw_event, Mapping):
            return from_guard_event(_guard_event_from_dict(raw_event))
        raise TypeError(
            "GuardEventAdapter.ingest 需要 GuardEvent 实例或 GuardEvent.to_dict() 的 dict"
        )

    def capabilities(self) -> Dict[str, Any]:
        return {
            "name": "guard",
            "formats": ["guard.GuardEvent", "dict"],
            "spec_version": SPEC_VERSION,
            "supports_args": True,
            "supports_detector": True,
        }


# --------------------------------------------------------------------------- #
# 注册机制
# --------------------------------------------------------------------------- #
class AdapterRegistry:
    """线程使用方自行同步的轻量注册表；默认已注册 ``guard``。"""

    def __init__(self) -> None:
        self._adapters: Dict[str, CTSAdapter] = {}

    def register(self, name: str, adapter: CTSAdapter) -> CTSAdapter:
        """注册（同名覆盖）一个适配器，便于框架按需替换实现。"""
        if not isinstance(name, str) or not name.strip():
            raise ValueError("adapter 名称必须是非空字符串")
        if not isinstance(adapter, CTSAdapter):
            raise TypeError("adapter 必须是 CTSAdapter 子类实例")
        self._adapters[name.strip()] = adapter
        return adapter

    def get(self, name: str) -> CTSAdapter:
        try:
            return self._adapters[name]
        except KeyError:
            raise KeyError(
                f"未注册的 CTS adapter: {name!r}；已注册: {self.list_adapters()}"
            ) from None

    def list_adapters(self) -> List[str]:
        """返回按名称排序的已注册适配器列表。"""
        return sorted(self._adapters)


DEFAULT_REGISTRY = AdapterRegistry()
DEFAULT_REGISTRY.register("guard", GuardEventAdapter())


def register(name: str, adapter: CTSAdapter) -> CTSAdapter:
    """在默认注册表中注册适配器；框架可用它暴露自己的 ingest 实现。"""
    return DEFAULT_REGISTRY.register(name, adapter)


def get(name: str) -> CTSAdapter:
    """从默认注册表取适配器；名称不存在时抛 KeyError。"""
    return DEFAULT_REGISTRY.get(name)


def list_adapters() -> List[str]:
    """列出默认注册表中所有适配器名称。"""
    return DEFAULT_REGISTRY.list_adapters()


# --------------------------------------------------------------------------- #
# 一行接入
# --------------------------------------------------------------------------- #
def _guard_event_from_dict(data: Mapping[str, Any]) -> GuardEvent:
    """把 GuardEvent.to_dict() 的结构重建为 GuardEvent。"""
    tool_raw = data.get("tool")
    output_raw = data.get("output")
    usage_raw = data.get("usage")
    tool_raw = tool_raw if isinstance(tool_raw, Mapping) else {}
    output_raw = output_raw if isinstance(output_raw, Mapping) else {}
    usage_raw = usage_raw if isinstance(usage_raw, Mapping) else {}

    rationale = data.get("rationale")
    if rationale is None:
        fp = data.get("rationale_fp")
        rationale = fp.get("value", "") if isinstance(fp, Mapping) else ""
    world_delta = data.get("world_delta")
    if world_delta is None:
        world_delta = output_raw.get("world_delta")

    return GuardEvent(
        step=int(data.get("step") or 0),
        tool=ToolCall(
            kind=str(tool_raw.get("kind") or "other"),
            name=str(tool_raw.get("name") or ""),
            args=dict(tool_raw.get("args") or {}),
            origin=str(tool_raw.get("origin") or "internal"),
        ),
        output=Output(
            text=str(output_raw.get("text") or ""),
            status=str(output_raw.get("status") or "complete"),
            data=dict(output_raw.get("data") or {}),
        ),
        usage=Usage(
            input_tokens=int(usage_raw.get("input_tokens") or 0),
            output_tokens=int(usage_raw.get("output_tokens") or 0),
        ),
        world_delta=dict(world_delta) if isinstance(world_delta, Mapping) else {},
        rationale=str(rationale or ""),
        trace_id=str(data.get("trace_id") or ""),
        pending_streak=int(data.get("pending_streak") or 0),
        ts=float(data.get("ts") or time.time()),
    )


def _as_guard_event(event: CTSEvent, raw_event: Any) -> GuardEvent:
    """CompletionDetector.observe 需要 GuardEvent；尽量保留可观测的原始信号。"""
    if isinstance(raw_event, GuardEvent):
        return raw_event

    args: Dict[str, Any] = {}
    text = ""
    rationale = event.rationale_fp.value or ""
    if isinstance(raw_event, Mapping):
        tool_raw = raw_event.get("tool")
        output_raw = raw_event.get("output")
        if isinstance(tool_raw, Mapping) and isinstance(tool_raw.get("args"), Mapping):
            args = dict(tool_raw["args"])
        if isinstance(output_raw, Mapping):
            text = str(output_raw.get("text") or "")
        raw_rationale = raw_event.get("rationale")
        if isinstance(raw_rationale, str) and raw_rationale:
            rationale = raw_rationale

    return GuardEvent(
        step=event.step,
        tool=ToolCall(
            kind=event.tool.kind,
            name=event.tool.name,
            args=args,
            origin=event.tool.origin,
        ),
        output=Output(text=text, status=event.output.status),
        usage=Usage(
            input_tokens=event.usage.input_tokens,
            output_tokens=event.usage.output_tokens,
        ),
        world_delta=dict(event.output.world_delta),
        rationale=rationale,
        trace_id=event.trace_id,
        ts=event.ts,
    )


def emit(
    adapter_name: str,
    raw_event: Any,
    detector: Optional[CompletionDetector] = None,
) -> Tuple[CTSEvent, Optional[CTSVerdict]]:
    """ingest -> 可选 detector.observe -> 返回 (CTSEvent, CTSVerdict | None)。

    detector 为参考实现 CompletionDetector 时，把 CTSEvent 还原成 GuardEvent
    再观察，以保留 output.text / rationale 等计分信号；自定义 detector 若接受
    CTSEvent，则直接传入。
    """
    event = get(adapter_name).ingest(raw_event)
    if detector is None:
        return event, None

    if isinstance(detector, CompletionDetector):
        observed: Any = _as_guard_event(event, raw_event)
    else:
        observed = event
    verdict = CTSVerdict.from_guard_verdict(detector.observe(observed))
    return event, verdict
