# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: MIT
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: f8ffd8102b9a4a91

"""CTS（Completion Truthiness Semantics）协议 SDK。

框架无关的“一行接入”入口::

    from cts import emit, to_otel_span, export_otlp_json
    event, verdict = emit("guard", raw_event, detector)
    span = to_otel_span(event, verdict)
    payload = export_otlp_json([span])

仅使用标准库；import 与构造对象均不发起网络请求。
"""
from __future__ import annotations

from .events import (
    ARGS_HASH_PREFIX_LEN,
    CONTINUE,
    ORIGINS,
    OUTPUT_STATUSES,
    PROTOCOL_VERSION,
    SPEC_VERSION,
    STOP,
    TOOL_KINDS,
    VERDICT_KINDS,
    WARN,
    CTSVerdict,
    CTSEvent,
    Fingerprint,
    OutputRef,
    ToolRef,
    UsageRef,
    canonical,
    fingerprint,
    from_guard_event,
    sha256_hex,
    tokenize,
    validate_cts_event,
)
from .otel import SPAN_NAME, export_otlp_json, to_otel_span
from .adapter import (
    DEFAULT_REGISTRY,
    AdapterRegistry,
    CTSAdapter,
    GuardEventAdapter,
    emit,
    get,
    list_adapters,
    register,
)

__all__ = [
    "PROTOCOL_VERSION",
    "SPEC_VERSION",
    "ARGS_HASH_PREFIX_LEN",
    "CONTINUE",
    "WARN",
    "STOP",
    "VERDICT_KINDS",
    "TOOL_KINDS",
    "ORIGINS",
    "OUTPUT_STATUSES",
    "CTSEvent",
    "CTSVerdict",
    "ToolRef",
    "OutputRef",
    "UsageRef",
    "Fingerprint",
    "canonical",
    "sha256_hex",
    "tokenize",
    "fingerprint",
    "from_guard_event",
    "validate_cts_event",
    "SPAN_NAME",
    "to_otel_span",
    "export_otlp_json",
    "CTSAdapter",
    "GuardEventAdapter",
    "AdapterRegistry",
    "DEFAULT_REGISTRY",
    "register",
    "get",
    "list_adapters",
    "emit",
]
