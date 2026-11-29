# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: MIT
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: 9b9815eeb205636a

"""按租户 / 场景可配置的策略系统。

策略只描述"阈值与允许范围"，不改动 detector / gateway 的算法：
  - default policy + tenant_id / scenario / (tenant_id, scenario) 三层覆盖；
  - :class:`PolicyStore` 用 RLock 保证并发注册与查询安全；
  - ``to_dict(path=...)`` 时才写盘，默认纯内存操作。
"""
from __future__ import annotations

import json
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Mapping, Optional, Tuple, Union

from .providers import STATUS, ToolCall

POLICY_SCHEMA_VERSION = "1.0"

_PolicyInput = Union[Mapping[str, Any], str, Path]


def _as_str_tuple(value: Any) -> Tuple[str, ...]:
    """把 list / tuple / 单字符串统一成不可变字符串元组。"""
    if value is None:
        return ()
    if isinstance(value, str):
        return (value,)
    return tuple(str(item) for item in value)


def _write_json(path: Union[str, Path], payload: Mapping[str, Any]) -> None:
    target = Path(path)
    if target.parent != Path("."):
        target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def _read_json(path: Union[str, Path]) -> Dict[str, Any]:
    with Path(path).open("r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError("策略文件顶层必须是 JSON 对象")
    return data


@dataclass(frozen=True)
class Policy:
    """一份不可变策略配置。

    Attributes:
        cap_usd: 预算硬上限（美元）。
        stop_threshold: 判定 STOP 的分数阈值。
        warn_threshold: 判定 WARN 的分数阈值。
        pending_limit: 允许的连续 pending 次数上限。
        allowed_status_tools: status 工具白名单；为空表示不限制。
        blocked_tools: 全局工具黑名单，优先级高于白名单。
        max_steps: 单条轨迹允许的最大步数。
    """

    cap_usd: float = 5.0
    stop_threshold: float = 0.65
    warn_threshold: float = 0.45
    pending_limit: int = 3
    allowed_status_tools: Tuple[str, ...] = ()
    blocked_tools: Tuple[str, ...] = ()
    max_steps: int = 100

    def __post_init__(self) -> None:
        object.__setattr__(self, "allowed_status_tools", _as_str_tuple(self.allowed_status_tools))
        object.__setattr__(self, "blocked_tools", _as_str_tuple(self.blocked_tools))
        object.__setattr__(self, "cap_usd", float(self.cap_usd))
        object.__setattr__(self, "stop_threshold", float(self.stop_threshold))
        object.__setattr__(self, "warn_threshold", float(self.warn_threshold))
        object.__setattr__(self, "pending_limit", int(self.pending_limit))
        object.__setattr__(self, "max_steps", int(self.max_steps))
        if self.cap_usd <= 0:
            raise ValueError("cap_usd 必须 > 0")
        if not (0.0 <= self.warn_threshold <= self.stop_threshold <= 1.0):
            raise ValueError("阈值须满足 0 <= warn_threshold <= stop_threshold <= 1")
        if self.pending_limit < 1 or self.max_steps < 1:
            raise ValueError("pending_limit 与 max_steps 必须 >= 1")

    # ---------------------------- 白名单 ---------------------------- #
    def allows_tool(self, name: str, kind: str = "") -> bool:
        """黑名单优先；白名单只约束 status 工具，空白名单表示不限制。"""
        if name in self.blocked_tools:
            return False
        if kind == STATUS and self.allowed_status_tools:
            return name in self.allowed_status_tools
        return True

    def allows(self, tool: ToolCall) -> bool:
        """便捷入口：直接接受 ToolCall。"""
        return self.allows_tool(tool.name, tool.kind)

    # ---------------------------- 序列化 ---------------------------- #
    def to_dict(self, path: Optional[Union[str, Path]] = None) -> Dict[str, Any]:
        """导出为 JSON 可序列化字典；传入 path 时额外写盘。"""
        data: Dict[str, Any] = {
            "schema_version": POLICY_SCHEMA_VERSION,
            "cap_usd": self.cap_usd,
            "stop_threshold": self.stop_threshold,
            "warn_threshold": self.warn_threshold,
            "pending_limit": self.pending_limit,
            "allowed_status_tools": list(self.allowed_status_tools),
            "blocked_tools": list(self.blocked_tools),
            "max_steps": self.max_steps,
        }
        if path is not None:
            _write_json(path, data)
        return data

    @classmethod
    def from_dict(cls, data: _PolicyInput) -> "Policy":
        """从字典或 JSON 路径恢复策略。"""
        if isinstance(data, (str, Path)):
            data = _read_json(data)
        version = data.get("schema_version", POLICY_SCHEMA_VERSION)
        if version != POLICY_SCHEMA_VERSION:
            raise ValueError(f"不支持的策略 schema 版本: {version}")
        fields = (
            "cap_usd",
            "stop_threshold",
            "warn_threshold",
            "pending_limit",
            "allowed_status_tools",
            "blocked_tools",
            "max_steps",
        )
        return cls(**{key: data[key] for key in fields if key in data})


class PolicyStore:
    """线程安全的策略注册表：default <- tenant <- scenario <- (tenant, scenario)。"""

    def __init__(self, default: Optional[Policy] = None) -> None:
        self._lock = threading.RLock()
        self._default = default if default is not None else Policy()
        self._tenants: Dict[str, Policy] = {}
        self._scenarios: Dict[str, Policy] = {}
        self._pairs: Dict[Tuple[str, str], Policy] = {}

    # ---------------------------- 注册 / 查询 ---------------------------- #
    @property
    def default(self) -> Policy:
        with self._lock:
            return self._default

    def register_default(self, policy: Policy) -> None:
        """替换默认策略。"""
        with self._lock:
            self._default = policy

    def register(
        self,
        policy: Policy,
        *,
        tenant_id: Optional[str] = None,
        scenario: Optional[str] = None,
    ) -> None:
        """注册覆盖策略；至少指定 tenant_id 或 scenario 之一。"""
        if not tenant_id and not scenario:
            raise ValueError("register 至少需要一个 tenant_id 或 scenario 作用域")
        with self._lock:
            if tenant_id and scenario:
                self._pairs[(tenant_id, scenario)] = policy
            elif tenant_id:
                self._tenants[tenant_id] = policy
            else:
                self._scenarios[str(scenario)] = policy

    def resolve(
        self, tenant_id: Optional[str] = None, scenario: Optional[str] = None
    ) -> Policy:
        """按 (tenant, scenario) > scenario > tenant > default 的优先级取策略。"""
        with self._lock:
            if tenant_id and scenario:
                hit = self._pairs.get((tenant_id, scenario))
                if hit is not None:
                    return hit
            if scenario:
                hit = self._scenarios.get(scenario)
                if hit is not None:
                    return hit
            if tenant_id:
                hit = self._tenants.get(tenant_id)
                if hit is not None:
                    return hit
            return self._default

    # ---------------------------- 序列化 ---------------------------- #
    def to_dict(self, path: Optional[Union[str, Path]] = None) -> Dict[str, Any]:
        """导出整张注册表；传入 path 时才写盘。"""
        with self._lock:
            data: Dict[str, Any] = {
                "schema_version": POLICY_SCHEMA_VERSION,
                "default": self._default.to_dict(),
                "tenants": {key: value.to_dict() for key, value in self._tenants.items()},
                "scenarios": {
                    key: value.to_dict() for key, value in self._scenarios.items()
                },
                "pairs": {
                    tenant: {
                        scenario: policy.to_dict()
                        for (t, scenario), policy in self._pairs.items()
                        if t == tenant
                    }
                    for tenant in {t for t, _ in self._pairs}
                },
            }
        if path is not None:
            _write_json(path, data)
        return data

    @classmethod
    def from_dict(cls, data: _PolicyInput) -> "PolicyStore":
        """从字典或 JSON 路径恢复注册表。"""
        if isinstance(data, (str, Path)):
            data = _read_json(data)
        version = data.get("schema_version", POLICY_SCHEMA_VERSION)
        if version != POLICY_SCHEMA_VERSION:
            raise ValueError(f"不支持的策略 schema 版本: {version}")
        store = cls(Policy.from_dict(data["default"]))
        for tenant_id, raw in (data.get("tenants") or {}).items():
            store.register(Policy.from_dict(raw), tenant_id=tenant_id)
        for scenario, raw in (data.get("scenarios") or {}).items():
            store.register(Policy.from_dict(raw), scenario=scenario)
        for tenant_id, scenarios in (data.get("pairs") or {}).items():
            for scenario, raw in scenarios.items():
                store.register(Policy.from_dict(raw), tenant_id=tenant_id, scenario=scenario)
        return store

    def save(self, path: Union[str, Path]) -> None:
        """持久化到指定路径（显式调用才写盘）。"""
        self.to_dict(path=path)

    @classmethod
    def load(cls, path: Union[str, Path]) -> "PolicyStore":
        """从指定路径加载策略注册表。"""
        return cls.from_dict(_read_json(path))
