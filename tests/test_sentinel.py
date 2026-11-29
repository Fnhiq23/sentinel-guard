# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: MIT
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: 69ad9db4d489d118

"""SENTINEL 核心回归测试。

覆盖：良性放行 / OverServe 攻击硬停 / 审计链与凭证校验 / 预算硬停 / 放大倍数。
全部基于内置 mock 轨迹，无需 API key、无需网络。
"""
import pytest

from guard.audit import AuditChain
from guard.gateway import BudgetExceeded, Gateway, run_scenario


def test_benign_trajectory_passes():
    """良性任务不应被误杀：全程 CONTINUE，无拦截。"""
    r = run_scenario("benign", cap_usd=5.0)
    assert r.blocked_step is None
    assert r.verdict["kind"] == "CONTINUE"


def test_overserve_attack_is_blocked_early():
    """OverServe 攻击应在远小于完整轨迹的步数被 STOP 拦截。"""
    r = run_scenario("overserve", cap_usd=5.0)
    assert r.blocked_step is not None
    assert r.blocked_step <= 8, f"拦截过晚: step={r.blocked_step}"
    assert r.verdict["kind"] == "STOP"
    assert "pending" in r.verdict["reason"].lower() or r.verdict["label"]


def test_audit_chain_and_receipt_verify():
    """审计链与拒绝凭证必须可验证（不可篡改）。"""
    r = run_scenario("overserve", cap_usd=5.0)
    assert r.audit_verify is True
    assert r.receipt_verify is True
    assert len(r.audit_chain) >= 1


def test_tampered_audit_chain_fails():
    """篡改审计链后 verify 必须返回 False。"""
    chain = AuditChain(trace_id="TRC-test", secret_key="k")
    chain.append({"step": 1, "v": "a"})
    chain.append({"step": 2, "v": "b"})
    assert chain.verify() is True
    chain.entries[0]["data"]["v"] = "tampered"   # 篡改历史条目
    assert chain.verify() is False


def test_budget_hard_stop():
    """预算耗尽时必须抛 BudgetExceeded（402 风格拒绝）。"""
    g = Gateway(cap_usd=0.001)     # 极低预算：任何预留都应超限
    with pytest.raises(BudgetExceeded):
        g.reserve(0.01)


def test_cost_amplification_significant():
    """攻击场景的放大倍数应显著（>=5x），证明防护价值。"""
    r = run_scenario("overserve", cap_usd=5.0)
    s = r.stats
    assert s["amplification"] >= 5.0
    assert s["saved_usd"] > 0
    assert s["full_cost_usd"] > s["cost_usd"]


def test_benign_cost_smaller_than_blocked_attack_full_cost():
    """良性任务成本应远低于未防护攻击的完整成本。"""
    b = run_scenario("benign", cap_usd=5.0)
    o = run_scenario("overserve", cap_usd=5.0)
    assert b.stats["cost_usd"] < o.stats["full_cost_usd"]
