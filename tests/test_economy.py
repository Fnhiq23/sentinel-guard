# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: MIT
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: 289e9971fc181265

"""SENTINEL economy 模块离线测试：账本 / 加权积分 / 整数分账 / 贡献证明 / 零网络。

运行：``PYTHONPATH=. python3 -m pytest -q tests/``
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from dataclasses import replace
from pathlib import Path
from typing import Any, Dict

import pytest

from economy import (
    DIMENSION_WEIGHT,
    POINTS_TABLE,
    SPLIT_POLICY,
    TIER_MULTIPLIER,
    Allocation,
    Attestation,
    Contribution,
    ContributionLedger,
    RevenuePool,
    allocate,
    issue_attestation,
    to_badge_svg,
    verify_attestation,
    weighted_points,
)
from economy.revenue import _floor_residual, _largest_remainder

ROOT = Path(__file__).resolve().parents[1]
KEY = "test-hmac-key-v1"


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #


def _contribution(**overrides: Any) -> Contribution:
    data: Dict[str, Any] = {
        "id": "C-1",
        "contributor": "alice",
        "kind": "rfc",
        "dimension": "technical",
        "base_points": 100,
        "description": "撰写完成判定 RFC",
        "evidence_url": "https://example.test/rfc-1",
        "ts": 1700000000.0,
        "signed_off": True,
    }
    data.update(overrides)
    return Contribution(**data)


def _two_contributor_ledger() -> ContributionLedger:
    ledger = ContributionLedger()
    ledger.append(_contribution(id="C-1", contributor="alice"))
    ledger.append(_contribution(id="C-2", contributor="bob"))
    return ledger


# --------------------------------------------------------------------------- #
# 积分账本
# --------------------------------------------------------------------------- #


def test_constants_and_empty_ledger():
    """常量取值符合宪法，空账本自洽。"""
    assert DIMENSION_WEIGHT == {"technical": 0.30, "community": 0.30,
                                "durability": 0.25, "ecosystem": 0.15}
    assert sum(DIMENSION_WEIGHT.values()) == pytest.approx(1.0)
    assert TIER_MULTIPLIER == {"tier1": 1.0, "tier2": 0.6, "tier3": 0.2}
    assert POINTS_TABLE["security_critical"] == 200
    assert POINTS_TABLE["translation"] == 15

    ledger = ContributionLedger()
    assert ledger.head == "0" * 64
    assert len(ledger) == 0
    assert ledger.verify() is True
    assert ledger.balance("alice") == {"technical": 0, "community": 0,
                                       "durability": 0, "ecosystem": 0, "total": 0}


def test_weighted_points_applies_dimension_and_tier():
    """加权积分 = base_points × 维度权重 × tier 系数，并按四舍五入（half up）取整。"""
    assert weighted_points(_contribution()) == 30                       # 100 × 0.30 × 1.0
    assert weighted_points(_contribution(kind="adapter", dimension="community",
                                         base_points=80)) == 14          # 80 × 0.30 × 0.6 = 14.4 -> 14 (tier2)
    assert weighted_points(_contribution(kind="research", dimension="ecosystem",
                                         base_points=60)) == 9           # 60 × 0.15 × 1.0 = 9
    assert weighted_points(_contribution(kind="security_critical", dimension="technical",
                                         base_points=200)) == 60         # 200 × 0.30 × 1.0
    assert weighted_points(_contribution(kind="docs", dimension="community",
                                         base_points=10)) == 1           # 10 × 0.30 × 0.2 = 0.6 -> 1 (tier3)
    # 2.5 必须进位为 3（Python 内置 round(2.5) 会得到 2）
    assert weighted_points(_contribution(kind="rfc", dimension="durability",
                                         base_points=10)) == 3
    with pytest.raises(ValueError):
        weighted_points(_contribution(dimension="unknown"))


def test_append_builds_hash_chain_and_manual_digest():
    """append 产生顺序递增、前后哈希相接的条目，并能手工复算 hash。"""
    ledger = ContributionLedger()
    e1 = ledger.append(_contribution())
    e2 = ledger.append(_contribution(id="C-2", contributor="bob", kind="docs",
                                     dimension="community", base_points=10))

    assert e1["seq"] == 1 and e2["seq"] == 2
    assert e1["prev_hash"] == "0" * 64
    assert e2["prev_hash"] == e1["hash"]
    assert e1["contributor"] == "alice" and e1["points"] == 30
    assert e2["points"] == 1  # docs tier3: 10 × 0.30 × 0.2 = 0.6 -> 1
    assert e1["contribution"]["id"] == "C-1"
    assert ledger.head == e2["hash"]
    assert len(ledger) == 2
    assert ledger.verify() is True

    body = {k: v for k, v in e1.items() if k != "hash"}
    expect = hashlib.sha256(
        (body["prev_hash"] + json.dumps(body, sort_keys=True, separators=(",", ":"),
                                        ensure_ascii=False)).encode("utf-8")
    ).hexdigest()
    assert e1["hash"] == expect


def test_hash_chain_detects_any_tampering():
    """改动积分 / 贡献详情 / prev_hash / hash / 顺序 / 条目数都会被 verify 发现。"""
    ledger = _two_contributor_ledger()
    snapshot = ledger.export_json()

    mutations = {
        "改积分": lambda e: e.update(points=999),
        "改贡献描述": lambda e: e["contribution"].update(description="被篡改"),
        "改维度": lambda e: e["contribution"].update(dimension="ecosystem"),
        "改 prev_hash": lambda e: e.update(prev_hash="f" * 64),
        "改 hash": lambda e: e.update(hash="f" * 64),
    }
    for name, mutate in mutations.items():
        copy = ContributionLedger().import_json(snapshot)
        mutate(copy.entries[0])
        assert copy.verify() is False, name

    copy = ContributionLedger().import_json(snapshot)
    copy.entries[1]["contributor"] = "eve"
    assert copy.verify() is False

    copy = ContributionLedger().import_json(snapshot)
    copy.entries.reverse()
    assert copy.verify() is False

    copy = ContributionLedger().import_json(snapshot)
    copy.entries.pop()
    assert copy.verify() is False


def test_balance_groups_by_dimension():
    """balance 按维度汇总加权积分并给出 total，不串到别的贡献者。"""
    ledger = ContributionLedger()
    ledger.append(_contribution(id="1", contributor="alice", kind="rfc",
                                dimension="technical", base_points=100))       # 30
    ledger.append(_contribution(id="2", contributor="alice", kind="docs",
                                dimension="community", base_points=10))        # 0.6 -> 1 (tier3)
    ledger.append(_contribution(id="3", contributor="alice", kind="research",
                                dimension="durability", base_points=10))       # 2.5 -> 3
    ledger.append(_contribution(id="4", contributor="bob", kind="rfc",
                                dimension="technical", base_points=100))       # 30

    assert ledger.balance("alice") == {
        "technical": 30, "community": 1, "durability": 3, "ecosystem": 0, "total": 34,
    }
    assert ledger.balance("bob")["total"] == 30
    assert ledger.balance("nobody")["total"] == 0


def test_export_import_roundtrip():
    """JSON 快照 round-trip 完整恢复（字符串 / bytes / dict），to_list 返回浅拷贝。"""
    ledger = _two_contributor_ledger()
    snapshot = ledger.export_json()
    data = json.loads(snapshot)
    assert data["version"] == 1 and len(data["entries"]) == 2
    assert "secret" not in snapshot.lower()

    for source in (snapshot, snapshot.encode("utf-8"), data):
        restored = ContributionLedger().import_json(source)
        assert restored.verify() is True
        assert restored.head == ledger.head
        assert restored.to_list() == ledger.to_list()

    with pytest.raises(ValueError):
        ContributionLedger().import_json({})
    with pytest.raises(ValueError):
        ContributionLedger().import_json("not json")

    listed = ledger.to_list()
    listed.clear()
    assert len(ledger) == 2


# --------------------------------------------------------------------------- #
# 整数分账
# --------------------------------------------------------------------------- #


def test_split_policy_sums_to_100():
    assert sum(SPLIT_POLICY.values()) == 100
    assert SPLIT_POLICY == {"operations": 45, "maintainers": 25,
                            "contributors": 15, "ecosystem_reserve": 10, "security": 5}


def test_largest_remainder_is_integer_exact_and_stable():
    """最大余数法：无浮点误差、总和精确、同余数按插入顺序稳定。"""
    assert _largest_remainder(10, {"a": 1, "b": 1, "c": 1}) == {"a": 4, "b": 3, "c": 3}
    assert _largest_remainder(1, {"a": 1, "b": 1, "c": 1}) == {"a": 1, "b": 0, "c": 0}
    assert _largest_remainder(100, {"a": 45, "b": 25, "c": 15, "d": 10, "e": 5}) == {
        "a": 45, "b": 25, "c": 15, "d": 10, "e": 5,
    }
    assert _largest_remainder(0, {"a": 1}) == {"a": 0}
    assert _largest_remainder(100, {}) == {}
    assert _floor_residual(100, {"a": 1, "b": 1, "c": 1}) == 1


def test_allocation_splits_sum_exactly_to_net():
    """各档之和精确等于净收入；rounding_residual 记录 floor 后待回填的余量。"""
    pool = RevenuePool(quarter="2026Q1", gross_usd_cents=100000,
                       refunds_usd_cents=1234, note="含一笔退款")
    allocation = allocate(pool, _two_contributor_ledger())

    assert allocation.net_cents == 98766
    assert allocation.splits == {
        "operations": 44445,
        "maintainers": 24691,
        "contributors": 14815,
        "ecosystem_reserve": 9877,
        "security": 4938,
    }
    assert sum(allocation.splits.values()) == allocation.net_cents
    assert allocation.rounding_residual == 3


def test_refund_reversal_reduces_net_and_rejects_negative():
    """退款冲正：净收入 = 毛收入 - 退款；退款超过毛收入视为非法输入。"""
    allocation = allocate(RevenuePool("2026Q2", 10000, 2500), _two_contributor_ledger())
    assert allocation.net_cents == 7500
    assert sum(allocation.splits.values()) == 7500

    with pytest.raises(ValueError):
        allocate(RevenuePool("bad", 100, 200), _two_contributor_ledger())


def test_payout_threshold_defers_and_carry_in_merges():
    """低于 $20 的份额进入 deferred；传入 carry_in 后合并计算是否达标。"""
    from economy.revenue import PAYOUT_THRESHOLD_CENTS
    assert PAYOUT_THRESHOLD_CENTS == 2000
    ledger = _two_contributor_ledger()
    # $100 池 → 贡献者池 15% = 1500 美分，两人均分各 750 < 2000，均递延。
    first = allocate(RevenuePool("2026Q1", 10000, 0), ledger)
    assert first.splits["contributors"] == 1500
    assert first.contributor_payouts == []
    assert [d["contributor"] for d in first.deferred] == ["alice", "bob"]
    assert all(d["cents"] == 750 for d in first.deferred)
    assert all("低于 $20" in d["reason"] for d in first.deferred)

    # alice 上季度结转 1300 美分，750 + 1300 = 2050 ≥ 2000，本期支付。
    second = allocate(RevenuePool("2026Q2", 10000, 0), ledger, carry_in={"alice": 1300})
    payouts = {item["contributor"]: item["cents"] for item in second.contributor_payouts}
    assert payouts == {"alice": 2050}
    assert [d["contributor"] for d in second.deferred] == ["bob"]
    assert second.deferred[0]["cents"] == 750


def test_report_markdown_contains_transparent_tables():
    """报告包含档位表、贡献者明细与递延区，金额与结果一致。"""
    allocation = allocate(RevenuePool("2026Q1", 10000, 0, "示例"), _two_contributor_ledger())
    md = allocation.to_report_markdown()

    assert md.startswith("# SENTINEL 收益分账报告 · 2026Q1")
    assert "| 档位 | 比例 | 金额（美分） | 金额（美元） |" in md
    assert "贡献者明细" in md and "递延至下季度" in md
    assert "alice" in md and "bob" in md
    assert "45%" in md and "operations" in md
    assert "不可交易" not in md  # 报告中声明的是"不涉及代币/积分提现"
    assert "积分提现" in md
    assert isinstance(allocation, Allocation)


# --------------------------------------------------------------------------- #
# 贡献证明
# --------------------------------------------------------------------------- #


def test_attestation_sign_and_detect_tampering():
    """HMAC 签名可复现；错密钥与被签名字段被改动均验签失败。"""
    a = issue_attestation(
        "alice", "security-reviewer", "修复了关键漏洞",
        ["https://example.test/pr/1"], "maintainer", KEY, issued_at=1700000000.0,
    )
    assert isinstance(a, Attestation)
    assert len(a.signature) == 64
    assert verify_attestation(a, KEY) is True
    assert verify_attestation(a, "wrong-key") is False

    for changed in (
        replace(a, claim="伪造的声明"),
        replace(a, contributor="bob"),
        replace(a, role="admin"),
        replace(a, evidence_urls=["https://evil.test"]),
        replace(a, issued_at=1.0),
        replace(a, attestor="someone-else"),
        replace(a, signature=""),
        replace(a, signature="f" * 64),
    ):
        assert verify_attestation(changed, KEY) is False


def test_badge_svg_escapes_xml_and_is_well_formed():
    """徽章为深色 SVG 字符串，可嵌 README；特殊字符被转义且 XML 合法。"""
    a = issue_attestation(
        '<img src=x onerror="alert(1)">&\'', "r<&>ole", "a < b & c",
        ["https://example.test"], "maintainer", KEY, issued_at=1.0,
    )
    svg = to_badge_svg(a)

    assert svg.startswith("<svg") and svg.endswith("</svg>")
    assert "&lt;img" in svg and "&amp;" in svg and "&quot;" in svg
    assert "<img" not in svg
    assert "#0b1020" in svg and "#39d3b2" in svg  # 深色科技风配色

    root = ET.fromstring(svg)
    assert root.tag.endswith("svg")
    texts = [el.text for el in root.iter() if el.text]
    assert any("r<&>ole" in text for text in texts)
    assert any("<img src=x" in text for text in texts)


# --------------------------------------------------------------------------- #
# 离线
# --------------------------------------------------------------------------- #


def test_offline_no_network():
    """在子进程封死 socket/urlopen 后 import 并跑完整流程，验证构造零网络请求。"""
    script = """
import socket
import urllib.request

def boom(*args, **kwargs):
    raise AssertionError("检测到网络访问")

socket.socket = boom
urllib.request.urlopen = boom

from economy import (
    Contribution, ContributionLedger, RevenuePool, allocate,
    issue_attestation, to_badge_svg, verify_attestation, weighted_points,
)

contribution = Contribution(
    id="1", contributor="alice", kind="rfc", dimension="technical",
    base_points=100, description="rfc", evidence_url="", ts=1.0, signed_off=True,
)
ledger = ContributionLedger()
ledger.append(contribution)
assert ledger.verify()
assert weighted_points(contribution) == 30

allocation = allocate(RevenuePool("2026Q1", 10000, 0), ledger)
assert sum(allocation.splits.values()) == allocation.net_cents
assert "档位" in allocation.to_report_markdown()

att = issue_attestation("alice", "rfc", "wrote rfc", ["https://example.test"],
                        "maintainer", "k", issued_at=1)
assert verify_attestation(att, "k")
assert to_badge_svg(att).startswith("<svg")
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
