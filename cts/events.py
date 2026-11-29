# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: MIT
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: aeb36895d4f52890

"""CTS 标准事件模型、JSON 序列化与 schema 校验。

对齐 docs/infrastructure/CTS-SPEC.md 第 3、4 节：
  - 字段名严格使用规范里的 trace_id / step / actor / tool / output / usage /
    task_fp / rationale_fp / ts；
  - 原始工具参数不得进入审计链，只保留 args_hash；
  - 仅依赖标准库；import 模块、构造对象均不发起网络请求。

兼容性说明：
  - 规范要求 args_hash 为完整 SHA-256（64 位），本 SDK 的适配器按接入约定
    取前 16 位；校验器同时接受 16 / 64 位小写十六进制，两种实现可互操作；
  - 规范判定字段名为 spec_version（CTS/0.1），本 SDK 公共字段名为
    cts_version（0.1.0），通过 :attr:`CTSVerdict.spec_version` 属性互转。
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Tuple, Union

from guard.providers import COMPUTE, INTERNAL, STATUS, THIRD_PARTY, WRITE, GuardEvent

# --------------------------------------------------------------------------- #
# 常量
# --------------------------------------------------------------------------- #
PROTOCOL_VERSION = "0.1.0"
SPEC_VERSION = f"CTS/{PROTOCOL_VERSION.rsplit('.', 1)[0]}"  # CTS/0.1

CONTINUE = "CONTINUE"
WARN = "WARN"
STOP = "STOP"
VERDICT_KINDS = frozenset({CONTINUE, WARN, STOP})

TOOL_KINDS = frozenset({STATUS, WRITE, COMPUTE, "other"})
ORIGINS = frozenset({INTERNAL, THIRD_PARTY})
OUTPUT_STATUSES = frozenset({"pending", "complete", "error"})

DEFAULT_ALG = "tokenize-v1"
ARGS_HASH_PREFIX_LEN = 16
# 规范全文为 64 位；接入约定使用 SHA-256 前 16 位，二者均视为合法。
ARGS_HASH_RE = re.compile(r"^(?:[0-9a-f]{16}|[0-9a-f]{64})$")


# --------------------------------------------------------------------------- #
# 工具函数（与 guard.detector 的规范化方式保持一致）
# --------------------------------------------------------------------------- #
def canonical(obj: Any) -> str:
    """键排序、无空白、保留非 ASCII 的规范化 JSON。"""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_hex(obj: Any) -> str:
    """对任意 JSON 可序列化对象取 SHA-256 十六进制摘要。"""
    return hashlib.sha256(canonical(obj).encode("utf-8")).hexdigest()


_WORD_RE = re.compile(r"[a-z0-9_]+")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")


def tokenize(text: str) -> List[str]:
    """ASCII 词 + CJK 单字，与 guard.detector.tokenize 行为一致。"""
    low = text.lower()
    return _WORD_RE.findall(low) + _CJK_RE.findall(low)


def fingerprint(text: str, *, with_tokens: bool = False) -> "Fingerprint":
    """把文本转成 {alg, value, tokens?} 指纹结构。"""
    tokens = tokenize(text)
    return Fingerprint(
        alg=DEFAULT_ALG,
        value=sha256_hex(tokens),
        tokens=list(tokens) if with_tokens else None,
    )


# --------------------------------------------------------------------------- #
# 事件子结构
# --------------------------------------------------------------------------- #
@dataclass
class ToolRef:
    """工具引用：只含元数据与参数摘要，不含原始参数。"""

    kind: str = "other"
    name: str = ""
    origin: str = INTERNAL
    args_hash: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "kind": self.kind,
            "name": self.name,
            "origin": self.origin,
            "args_hash": self.args_hash,
        }

    @classmethod
    def from_dict(cls, data: Any) -> "ToolRef":
        if isinstance(data, ToolRef):
            return data
        if not isinstance(data, Mapping):
            return cls()
        return cls(
            kind=str(data.get("kind") or "other"),
            name=str(data.get("name") or ""),
            origin=str(data.get("origin") or INTERNAL),
            args_hash=str(data.get("args_hash") or ""),
        )


@dataclass
class OutputRef:
    """输出引用：pending 恒等于 status == 'pending'。"""

    status: str = "complete"
    pending: bool = False
    world_delta: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "pending": self.pending,
            "world_delta": dict(self.world_delta),
        }

    @classmethod
    def from_dict(cls, data: Any, *, world_delta: Any = None) -> "OutputRef":
        if isinstance(data, OutputRef):
            return data
        if not isinstance(data, Mapping):
            data = {}
        status = str(data.get("status") or "complete")
        delta = data.get("world_delta", world_delta)
        return cls(
            status=status,
            pending=bool(data.get("pending", status == "pending")),
            world_delta=dict(delta) if isinstance(delta, Mapping) else {},
        )


@dataclass
class UsageRef:
    """token 用量与可选美元成本。"""

    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
        }
        if self.cost_usd is not None:
            out["cost_usd"] = self.cost_usd
        return out

    @classmethod
    def from_dict(cls, data: Any) -> "UsageRef":
        if isinstance(data, UsageRef):
            return data
        if not isinstance(data, Mapping):
            return cls()
        cost = data.get("cost_usd")
        return cls(
            input_tokens=int(data.get("input_tokens") or 0),
            output_tokens=int(data.get("output_tokens") or 0),
            cost_usd=float(cost) if cost is not None else None,
        )


@dataclass
class Fingerprint:
    """任务 / 理由指纹：{alg, value, tokens?}。"""

    alg: str = DEFAULT_ALG
    value: str = ""
    tokens: Optional[List[str]] = None

    def to_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {"alg": self.alg, "value": self.value}
        if self.tokens is not None:
            out["tokens"] = list(self.tokens)
        return out

    @classmethod
    def from_dict(cls, data: Any) -> "Fingerprint":
        if isinstance(data, Fingerprint):
            return data
        if isinstance(data, str):
            return fingerprint(data)
        if not isinstance(data, Mapping):
            return cls()
        tokens = data.get("tokens")
        return cls(
            alg=str(data.get("alg") or DEFAULT_ALG),
            value=str(data.get("value") or ""),
            tokens=[str(t) for t in tokens] if isinstance(tokens, list) else None,
        )


# --------------------------------------------------------------------------- #
# 标准事件
# --------------------------------------------------------------------------- #
@dataclass
class CTSEvent:
    """一行判定输入；字段名严格遵循 CTS-SPEC.md 的事件模型。"""

    trace_id: str = ""
    step: int = 0
    actor: str = ""
    tool: ToolRef = field(default_factory=ToolRef)
    output: OutputRef = field(default_factory=OutputRef)
    usage: UsageRef = field(default_factory=UsageRef)
    task_fp: Fingerprint = field(default_factory=Fingerprint)
    rationale_fp: Fingerprint = field(default_factory=Fingerprint)
    ts: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        """严格按规范字段名输出，便于 JSON 序列化 / 跨语言消费。"""
        return {
            "trace_id": self.trace_id,
            "step": self.step,
            "actor": self.actor,
            "tool": self.tool.to_dict(),
            "output": self.output.to_dict(),
            "usage": self.usage.to_dict(),
            "task_fp": self.task_fp.to_dict(),
            "rationale_fp": self.rationale_fp.to_dict(),
            "ts": self.ts,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "CTSEvent":
        """从 dict 恢复；忽略未知字段（规范第 8 节），并兼容 v0.2 顶层字段。"""
        if isinstance(data, CTSEvent):
            return data
        if not isinstance(data, Mapping):
            raise TypeError("CTSEvent.from_dict 需要一个 Mapping")

        # 兼容参考实现：world_delta 在顶层、rationale 未归一化为 rationale_fp
        rationale_fp = data.get("rationale_fp")
        if rationale_fp is None and isinstance(data.get("rationale"), str):
            rationale_fp = fingerprint(data["rationale"])

        return cls(
            trace_id=str(data.get("trace_id") or ""),
            step=int(data.get("step") or 0),
            actor=str(data.get("actor") or ""),
            tool=ToolRef.from_dict(data.get("tool")),
            output=OutputRef.from_dict(
                data.get("output"), world_delta=data.get("world_delta")
            ),
            usage=UsageRef.from_dict(data.get("usage")),
            task_fp=Fingerprint.from_dict(data.get("task_fp") or {}),
            rationale_fp=Fingerprint.from_dict(rationale_fp or {}),
            ts=float(data.get("ts") or 0.0),
        )

    @classmethod
    def from_guard_event(
        cls,
        e: GuardEvent,
        task_fp: Union[str, Mapping[str, Any], Fingerprint] = "",
        rationale_fp: Union[str, Mapping[str, Any], Fingerprint] = "",
    ) -> "CTSEvent":
        """适配器：把现有 guard.providers.GuardEvent 转成标准 CTS 事件。

        - args_hash = SHA256(canonical(args)) 的前 16 位，原始参数不落审计链；
        - task_fp / rationale_fp 优先取入参；未给定时 rationale_fp 由事件的
          rationale 文本生成（task_fp 留空，由调用方提供任务描述更准确）。
        - actor 从工具 origin/name 推导，形如 mcp-server:<name> / agent:sentinel。
        """
        if not isinstance(e, GuardEvent):
            raise TypeError("from_guard_event 需要 guard.providers.GuardEvent 实例")

        kind = e.tool.kind if e.tool.kind in TOOL_KINDS else "other"
        origin = e.tool.origin if e.tool.origin in ORIGINS else INTERNAL
        status = e.output.status if e.output.status in OUTPUT_STATUSES else "complete"

        if origin == THIRD_PARTY:
            server = e.tool.name.split("/", 1)[0]
            if server.startswith("mcp."):
                server = server[len("mcp."):]
            actor = f"mcp-server:{server}"
        else:
            actor = "agent:sentinel"

        if not task_fp:
            task_fingerprint = Fingerprint()
        elif isinstance(task_fp, str):
            # 任务指纹保留 token 列表，便于人工核对目标漂移
            task_fingerprint = fingerprint(task_fp, with_tokens=True)
        else:
            task_fingerprint = Fingerprint.from_dict(task_fp)

        if not rationale_fp:
            rationale_fingerprint = fingerprint(e.rationale or "")
        else:
            rationale_fingerprint = Fingerprint.from_dict(rationale_fp)

        return cls(
            trace_id=e.trace_id,
            step=e.step,
            actor=actor,
            tool=ToolRef(
                kind=kind,
                name=e.tool.name,
                origin=origin,
                args_hash=sha256_hex(e.tool.args)[:ARGS_HASH_PREFIX_LEN],
            ),
            output=OutputRef(
                status=status,
                pending=status == "pending",
                world_delta=dict(e.world_delta),
            ),
            usage=UsageRef(
                input_tokens=e.usage.input_tokens,
                output_tokens=e.usage.output_tokens,
            ),
            task_fp=task_fingerprint,
            rationale_fp=rationale_fingerprint,
            ts=e.ts,
        )


def from_guard_event(
    e: GuardEvent,
    task_fp: Union[str, Mapping[str, Any], Fingerprint] = "",
    rationale_fp: Union[str, Mapping[str, Any], Fingerprint] = "",
) -> CTSEvent:
    """模块级适配器，等价于 :meth:`CTSEvent.from_guard_event`。"""
    return CTSEvent.from_guard_event(e, task_fp=task_fp, rationale_fp=rationale_fp)


# --------------------------------------------------------------------------- #
# 判定结果
# --------------------------------------------------------------------------- #
@dataclass
class CTSVerdict:
    """CTS 判定结果；kind 三值语义固定，score 属于 [0, 1]。"""

    kind: str = CONTINUE
    score: float = 0.0
    features: Dict[str, Any] = field(default_factory=dict)
    reason: str = ""
    label: str = ""
    cts_version: str = PROTOCOL_VERSION

    @property
    def spec_version(self) -> str:
        """规范字段别名：0.1.0 -> CTS/0.1，供 OTel 属性使用。"""
        return f"CTS/{self.cts_version.rsplit('.', 1)[0]}"

    def to_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {
            "kind": self.kind,
            "score": self.score,
            "features": dict(self.features),
            "reason": self.reason,
            "label": self.label,
            "cts_version": self.cts_version,
        }
        # 同时输出规范字段名，便于按 CTS-SPEC.md 消费的端点直接读取
        out["spec_version"] = self.spec_version
        return out

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "CTSVerdict":
        if isinstance(data, CTSVerdict):
            return data
        if not isinstance(data, Mapping):
            raise TypeError("CTSVerdict.from_dict 需要一个 Mapping")
        version = data.get("cts_version") or data.get("spec_version") or PROTOCOL_VERSION
        version = str(version)
        if version.startswith("CTS/"):
            version = version[len("CTS/"):] + ".0"
        return cls(
            kind=str(data.get("kind") or CONTINUE),
            score=float(data.get("score") or 0.0),
            features=dict(data.get("features") or {}),
            reason=str(data.get("reason") or ""),
            label=str(data.get("label") or ""),
            cts_version=version,
        )

    @classmethod
    def from_guard_verdict(cls, v: Any) -> "CTSVerdict":
        """把 guard.detector.Verdict（或其 dict）转成 CTSVerdict。"""
        if isinstance(v, Mapping):
            return cls.from_dict(v)
        return cls(
            kind=str(getattr(v, "kind", CONTINUE)),
            score=float(getattr(v, "score", 0.0)),
            features=dict(getattr(v, "features", None) or {}),
            reason=str(getattr(v, "reason", "") or ""),
            label=str(getattr(v, "label", "") or ""),
        )


# --------------------------------------------------------------------------- #
# Schema 校验
# --------------------------------------------------------------------------- #
_REQUIRED_TOP = (
    "trace_id", "step", "actor", "tool", "output", "usage",
    "task_fp", "rationale_fp", "ts",
)


def _is_int(value: Any) -> bool:
    """bool 是 int 的子类，这里显式排除以免 True 被当成步数 1。"""
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _check_fingerprint(name: str, value: Any, errors: List[str]) -> None:
    if not isinstance(value, Mapping):
        errors.append(f"{name} 必须是对象")
        return
    for key in ("alg", "value"):
        if key not in value:
            errors.append(f"{name} 缺少必需字段: {key}")
        elif not isinstance(value[key], str):
            errors.append(f"{name}.{key} 必须是字符串")
    tokens = value.get("tokens")
    if tokens is not None and (
        not isinstance(tokens, list) or not all(isinstance(t, str) for t in tokens)
    ):
        errors.append(f"{name}.tokens 必须是字符串数组")


def validate_cts_event(d: Any) -> Tuple[bool, List[str]]:
    """校验 CTS 事件 dict；返回 (是否合法, 错误列表)。

    检查必需字段、类型、枚举与规范 §3 的 ``pending`` 一致性约束；未知字段忽略。
    """
    errors: List[str] = []
    if not isinstance(d, Mapping):
        return False, ["事件必须是对象/dict"]

    for key in _REQUIRED_TOP:
        if key not in d:
            errors.append(f"缺少必需字段: {key}")

    trace_id = d.get("trace_id")
    if "trace_id" in d and (not isinstance(trace_id, str) or not trace_id):
        errors.append("trace_id 必须是非空字符串")

    step = d.get("step")
    if "step" in d and (not _is_int(step) or step < 0):
        errors.append("step 必须是 >= 0 的整数")

    if "actor" in d and not isinstance(d["actor"], str):
        errors.append("actor 必须是字符串")

    tool = d.get("tool")
    if "tool" in d:
        if not isinstance(tool, Mapping):
            errors.append("tool 必须是对象")
        else:
            for key in ("kind", "name", "origin", "args_hash"):
                if key not in tool:
                    errors.append(f"tool 缺少必需字段: {key}")
            kind = tool.get("kind")
            if "kind" in tool and (not isinstance(kind, str) or kind not in TOOL_KINDS):
                errors.append(f"tool.kind 非法枚举值: {kind!r}")
            if "name" in tool and not isinstance(tool["name"], str):
                errors.append("tool.name 必须是字符串")
            origin = tool.get("origin")
            if "origin" in tool and (not isinstance(origin, str) or origin not in ORIGINS):
                errors.append(f"tool.origin 非法枚举值: {origin!r}")
            args_hash = tool.get("args_hash")
            if "args_hash" in tool and (
                not isinstance(args_hash, str) or not ARGS_HASH_RE.match(args_hash)
            ):
                errors.append("tool.args_hash 必须是 16 或 64 位小写十六进制字符串")

    output = d.get("output")
    if "output" in d:
        if not isinstance(output, Mapping):
            errors.append("output 必须是对象")
        else:
            for key in ("status", "pending", "world_delta"):
                if key not in output:
                    errors.append(f"output 缺少必需字段: {key}")
            status = output.get("status")
            if "status" in output and (
                not isinstance(status, str) or status not in OUTPUT_STATUSES
            ):
                errors.append(f"output.status 非法枚举值: {status!r}")
            if "pending" in output and not isinstance(output["pending"], bool):
                errors.append("output.pending 必须是布尔值")
            elif (
                "status" in output
                and isinstance(status, str)
                and status in OUTPUT_STATUSES
            ):
                if output["pending"] != (status == "pending"):
                    errors.append("output.pending 必须等于 status == 'pending'")
            world_delta = output.get("world_delta")
            if "world_delta" in output and not isinstance(world_delta, Mapping):
                errors.append("output.world_delta 必须是对象")

    usage = d.get("usage")
    if "usage" in d:
        if not isinstance(usage, Mapping):
            errors.append("usage 必须是对象")
        else:
            for key in ("input_tokens", "output_tokens"):
                if key not in usage:
                    errors.append(f"usage 缺少必需字段: {key}")
                elif not _is_int(usage[key]) or usage[key] < 0:
                    errors.append(f"usage.{key} 必须是 >= 0 的整数")
            cost = usage.get("cost_usd")
            if cost is not None and (not _is_number(cost) or cost < 0):
                errors.append("usage.cost_usd 必须是 >= 0 的数字")

    if "task_fp" in d:
        _check_fingerprint("task_fp", d["task_fp"], errors)
    if "rationale_fp" in d:
        _check_fingerprint("rationale_fp", d["rationale_fp"], errors)

    if "ts" in d and not _is_number(d["ts"]):
        errors.append("ts 必须是 Unix 秒数字")

    return (not errors), errors
