# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: MIT
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: 4ac633ed1af28c66

"""OTel span 导出器：纯标准库实现，不依赖 opentelemetry-sdk。

- :func:`to_otel_span` 把一条 CTS 事件 + 判定映射成 span dict；
- :func:`export_otlp_json` 把多个 span 打包成 OTLP/HTTP JSON payload，
  可直接 POST 给 OTel Collector（``application/json``）。

属性命名严格遵循 docs/infrastructure/CTS-SPEC.md 第 5 节：统一 ``sentinel.*``
前缀，禁止使用 ``gen_ai.*`` 及 ``otel.*`` / ``http.*`` 等保留命名空间。
本模块只生成数据，不发送任何网络请求。
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Dict, Iterable, List, Mapping, Optional

from .events import CTSEvent, CTSVerdict, PROTOCOL_VERSION, SPEC_VERSION

SPAN_NAME = "sentinel.completion_check"
SCOPE_NAME = "sentinel-cts"
ATTR_PREFIX = "sentinel."
_HEX32_RE = re.compile(r"^[0-9a-fA-F]{32}$")


# --------------------------------------------------------------------------- #
# 内部工具
# --------------------------------------------------------------------------- #
def _hash_id(text: str, length: int) -> str:
    """由业务 trace_id 确定性地生成合法的 OTel 十六进制 id。"""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:length]


def _span_ids(event: CTSEvent) -> tuple[str, str]:
    """顶层 traceId/spanId 用 OTel 格式；原始 trace_id 仍写入 sentinel.trace_id。"""
    raw = event.trace_id or "sentinel"
    trace_id = raw if _HEX32_RE.match(raw) else _hash_id(raw, 32)
    span_id = _hash_id(f"{raw}|{event.step}|{SPAN_NAME}", 16)
    return trace_id.lower(), span_id.lower()


def _scalar_attributes(features: Mapping[str, Any]) -> Dict[str, Any]:
    """展开 verdict.features；嵌套对象（如 components）再展开一层。"""
    attrs: Dict[str, Any] = {}
    for name, value in features.items():
        key = f"{ATTR_PREFIX}features.{name}"
        if isinstance(value, Mapping):
            for sub_name, sub_value in value.items():
                if isinstance(sub_value, (int, float, bool)):
                    attrs[f"{key}.{sub_name}"] = sub_value
        else:
            attrs[key] = value
    return attrs


def _otlp_value(value: Any) -> Dict[str, Any]:
    """把 Python 值转成 OTLP JSON 的 typed value（bool 必须先于 int 判断）。"""
    if isinstance(value, bool):
        return {"boolValue": value}
    if isinstance(value, int):
        return {"intValue": str(value)}
    if isinstance(value, float):
        return {"doubleValue": value}
    return {"stringValue": str(value)}


def _otlp_attributes(attrs: Mapping[str, Any]) -> List[Dict[str, Any]]:
    return [
        {"key": key, "value": _otlp_value(value)}
        for key, value in sorted(attrs.items())
    ]


# --------------------------------------------------------------------------- #
# 公共 API
# --------------------------------------------------------------------------- #
def to_otel_span(
    event: CTSEvent,
    verdict: Optional[CTSVerdict] = None,
    service_name: str = "sentinel",
    *,
    audit_head: str = "",
) -> Dict[str, Any]:
    """生成 span dict。

    ``attributes`` 为便于断言与消费的普通 dict；交给 :func:`export_otlp_json`
    时自动转成 OTLP typed attribute 列表。verdict 为 None（observer 模式）时
    省略判定相关属性；audit_head 非空时写入 ``sentinel.audit.head``。
    """
    trace_id, span_id = _span_ids(event)
    nano = int(event.ts * 1_000_000_000)

    attrs: Dict[str, Any] = {
        "sentinel.spec_version": verdict.spec_version if verdict else SPEC_VERSION,
        "sentinel.trace_id": event.trace_id,
        "sentinel.step": event.step,
        "sentinel.actor": event.actor,
        "sentinel.tool.kind": event.tool.kind,
        "sentinel.tool.name": event.tool.name,
        "sentinel.tool.origin": event.tool.origin,
        "sentinel.tool.args_hash": event.tool.args_hash,
        "sentinel.output.status": event.output.status,
        "sentinel.output.pending": event.output.pending,
        "sentinel.output.world_delta_empty": not bool(event.output.world_delta),
        "sentinel.usage.input_tokens": event.usage.input_tokens,
        "sentinel.usage.output_tokens": event.usage.output_tokens,
        "sentinel.task_fp": event.task_fp.value,
        "sentinel.rationale_fp": event.rationale_fp.value,
        # 接入方约定名：与 sentinel.spec_version 指向同一协议版本
        "sentinel.cts.version": verdict.cts_version if verdict else PROTOCOL_VERSION,
    }

    if verdict is not None:
        attrs.update({
            "sentinel.verdict": verdict.kind,
            "sentinel.score": verdict.score,
            # 接入方约定的 verdict.kind / verdict.score 写法
            "sentinel.verdict.kind": verdict.kind,
            "sentinel.verdict.score": verdict.score,
            "sentinel.reason": verdict.reason,
        })
        attrs.update(_scalar_attributes(verdict.features))

    if audit_head:
        attrs["sentinel.audit.head"] = audit_head

    return {
        "name": SPAN_NAME,
        "kind": "INTERNAL",
        "trace_id": trace_id,
        "span_id": span_id,
        "start_time_unix_nano": str(nano),
        "end_time_unix_nano": str(nano),
        "attributes": attrs,
        "resource": {"service.name": service_name},
    }


def export_otlp_json(spans: Iterable[Mapping[str, Any]]) -> str:
    """把若干 span 打包成 OTLP/HTTP JSON 字符串（resourceSpans 结构）。

    相同 service.name 的 span 归入同一 resourceSpans；不写入任何密钥、
    原始工具参数或网络地址。
    """
    groups: Dict[str, List[Dict[str, Any]]] = {}
    for span in spans:
        resource = span.get("resource") or {}
        service = str(resource.get("service.name", "sentinel")) if isinstance(resource, Mapping) else "sentinel"
        otlp_span: Dict[str, Any] = {
            "traceId": str(span.get("trace_id", "")),
            "spanId": str(span.get("span_id", "")),
            "name": str(span.get("name", SPAN_NAME)),
            "kind": str(span.get("kind", "INTERNAL")),
            "startTimeUnixNano": str(span.get("start_time_unix_nano", "0")),
            "endTimeUnixNano": str(span.get("end_time_unix_nano", "0")),
            "attributes": _otlp_attributes(span.get("attributes") or {}),
        }
        groups.setdefault(service, []).append(otlp_span)

    resource_spans: List[Dict[str, Any]] = []
    for service, items in groups.items():
        resource_spans.append({
            "resource": {
                "attributes": [
                    {"key": "service.name", "value": {"stringValue": service}}
                ]
            },
            "scopeSpans": [{
                "scope": {"name": SCOPE_NAME, "version": PROTOCOL_VERSION},
                "spans": items,
            }],
        })

    payload = {"resourceSpans": resource_spans}
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
