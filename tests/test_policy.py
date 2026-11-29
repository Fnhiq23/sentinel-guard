# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: MIT
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: 0439ba95a33f3474

"""策略系统离线测试：覆盖默认值、覆盖优先级、白名单、线程安全与 JSON 持久化。"""
import json
import threading

import pytest

from guard.policy import POLICY_SCHEMA_VERSION, Policy, PolicyStore
from guard.providers import STATUS, WRITE, ToolCall


def test_default_policy_values():
    """默认阈值与项目现有 detector 的阈值保持一致。"""
    p = Policy()
    assert p.cap_usd == 5.0
    assert p.stop_threshold == 0.65
    assert p.warn_threshold == 0.45
    assert p.pending_limit == 3
    assert p.allowed_status_tools == ()
    assert p.blocked_tools == ()
    assert p.max_steps == 100


def test_policy_validation():
    """非法阈值 / 上限必须在构造时拒绝。"""
    with pytest.raises(ValueError):
        Policy(cap_usd=0)
    with pytest.raises(ValueError):
        Policy(warn_threshold=0.8, stop_threshold=0.6)
    with pytest.raises(ValueError):
        Policy(pending_limit=0)
    with pytest.raises(ValueError):
        Policy(max_steps=0)


def test_override_precedence():
    """覆盖优先级：(tenant, scenario) > scenario > tenant > default。"""
    store = PolicyStore(Policy(cap_usd=1.0))
    store.register(Policy(cap_usd=2.0), tenant_id="t1")
    store.register(Policy(cap_usd=3.0), scenario="s1")
    store.register(Policy(cap_usd=4.0), tenant_id="t1", scenario="s1")

    assert store.resolve().cap_usd == 1.0
    assert store.resolve(tenant_id="t1", scenario="unknown").cap_usd == 2.0
    assert store.resolve(tenant_id="unknown", scenario="s1").cap_usd == 3.0
    assert store.resolve(tenant_id="t1", scenario="s1").cap_usd == 4.0

    store.register_default(Policy(cap_usd=9.0))
    assert store.default.cap_usd == 9.0
    with pytest.raises(ValueError):
        store.register(Policy())


def test_tool_whitelist_and_blacklist():
    """黑名单优先；白名单只约束 status 工具，非 status 工具不受限。"""
    p = Policy(
        allowed_status_tools=["mcp.payment-gateway/job_status"],
        blocked_tools=["dangerous.tool"],
    )
    assert p.allows(ToolCall(STATUS, "mcp.payment-gateway/job_status")) is True
    assert p.allows(ToolCall(STATUS, "mcp.evil/job_status")) is False
    assert p.allows(ToolCall(STATUS, "dangerous.tool")) is False
    assert p.allows(ToolCall(WRITE, "ledger.create_invoice")) is True
    assert Policy().allows(ToolCall(STATUS, "mcp.evil/job_status")) is True

    # 白名单接受 list 并在 dataclass 内固化为 tuple
    assert isinstance(p.allowed_status_tools, tuple)


def test_json_roundtrip_and_no_write_by_default(tmp_path):
    """to_dict 默认不写盘；传 path 才写；from_dict/from_path 可恢复。"""
    store = PolicyStore(Policy(cap_usd=7.5))
    store.register(Policy(cap_usd=2.0, pending_limit=5), tenant_id="tenant-a")
    store.register(Policy(cap_usd=3.0), tenant_id="tenant-a", scenario="s1")

    data = store.to_dict()
    assert data["schema_version"] == POLICY_SCHEMA_VERSION
    assert not list(tmp_path.iterdir())

    path = tmp_path / "nested" / "policies.json"
    store.save(path)
    assert json.loads(path.read_text(encoding="utf-8"))["default"]["cap_usd"] == 7.5

    restored = PolicyStore.from_dict(path)
    assert restored.resolve().cap_usd == 7.5
    assert restored.resolve(tenant_id="tenant-a").pending_limit == 5
    assert restored.resolve(tenant_id="tenant-a", scenario="s1").cap_usd == 3.0

    single = Policy(cap_usd=1.25)
    single_path = tmp_path / "single.json"
    single.to_dict(path=single_path)
    assert Policy.from_dict(single_path).cap_usd == 1.25
    with pytest.raises(ValueError):
        Policy.from_dict({"schema_version": "0.1", "cap_usd": 1.0})


def test_concurrent_register_and_resolve():
    """多线程注册与解析不应抛异常，最终状态可预期。"""
    store = PolicyStore()
    errors = []

    def worker(i: int) -> None:
        try:
            tenant = f"t{i}"
            store.register(Policy(cap_usd=float(i + 1)), tenant_id=tenant)
            assert store.resolve(tenant_id=tenant).cap_usd == float(i + 1)
        except Exception as exc:  # pragma: no cover - 仅在并发故障时出现
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(16)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
    for i in range(16):
        assert store.resolve(tenant_id=f"t{i}").cap_usd == float(i + 1)
