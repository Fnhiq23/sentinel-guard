# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: MIT
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: b6deec2d39558677

"""贡献积分账本：SHA256 hash-chain 防篡改 + 加权积分计算。

合规红线（务必先读）
--------------------
本模块是 SENTINEL 项目组内部的**记账与核算工具**：

* 不实现任何 token / 代币 / 区块链 / 智能合约 / 转账 / 募资功能；
* "积分"只是内部贡献记分单位，**不可交易、不可提现、不具有财产属性**；
* 收益分配见 ``economy/revenue.py``，只做**法币（美元美分）分账计算**，不执行支付。

中国大陆个人主体不得发币 / 发行代币 / 公开募资；本模块严格避开上述行为。
所有数据留在本机 JSON 快照中，不产生任何链上或跨域资产流转。

hash 规则与 ``guard/audit.py`` 的 AuditChain 同构：

    hash = SHA256(prev_hash || canonical_json(entry_without_hash))

其中 ``entry_without_hash`` 指账本条目去掉 ``"hash"`` 键后的全部字段。
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import asdict, dataclass
from typing import Any, Dict, List


# --------------------------------------------------------------------------- #
# 常量表
# --------------------------------------------------------------------------- #

#: 维度权重（合计 1.00）。贡献按其主要维度折算为可比较的积分。
DIMENSION_WEIGHT: Dict[str, float] = {
    "technical": 0.30,
    "community": 0.30,
    "durability": 0.25,
    "ecosystem": 0.15,
}

#: 反 AI 灌水分层调整系数（与 docs/economy/ECONOMY-CONSTITUTION.md 保持一致）。
# tier1 = AI-proof 高价值：需要实质技术审查、抗批量伪造（security / rfc / research），不打折；
# tier2 = AI-assisted 中价值：在人类设计下 AI 辅助、经真实运行验证与人工复核（adapter / talk / translation），六折；
# tier3 = AI-easy 低价值：单次提示可生成的润色/格式化/样板/无验证扩写（docs / community / issue_repro），两折。
TIER_MULTIPLIER: Dict[str, float] = {
    "tier1": 1.0,
    "tier2": 0.6,
    "tier3": 0.2,
}

#: kind -> tier 映射。未列出的 kind 保守按 tier3 处理（新增贡献类型默认降权）。
KIND_TIER: Dict[str, str] = {
    "rfc": "tier1",
    "security": "tier1",
    "security_critical": "tier1",
    "security_high": "tier1",
    "research": "tier1",
    "adapter": "tier2",
    "talk": "tier2",
    "translation": "tier2",
    "docs": "tier3",
    "community": "tier3",
    "community_help": "tier3",
    "issue_repro": "tier3",
}

#: 建议基础积分表（供填写 Contribution.base_points 时参考，非硬编码）。
POINTS_TABLE: Dict[str, int] = {
    "rfc": 100,
    "security_critical": 200,
    "security_high": 100,
    "adapter": 80,
    "research": 60,
    "docs": 10,
    "community_help": 5,
    "issue_repro": 5,
    "translation": 15,
    "talk": 30,
}


# --------------------------------------------------------------------------- #
# 数据结构
# --------------------------------------------------------------------------- #


@dataclass
class Contribution:
    """一条贡献记录。``signed_off`` 仅作治理标记，不参与积分计算。"""

    id: str
    contributor: str
    kind: str
    dimension: str
    base_points: int
    description: str = ""
    evidence_url: str = ""
    ts: float = 0.0
    signed_off: bool = False

    def to_dict(self) -> Dict[str, Any]:
        """转为可 JSON 序列化的 dict（NaN/Inf 不在允许范围内）。"""
        return asdict(self)


def _round_half_up(value: float) -> int:
    """四舍五入（half up），避免 Python 内置 round 的银行家舍入（2.5 -> 2）。"""
    if value >= 0:
        return int(math.floor(value + 0.5))
    return -int(math.floor(-value + 0.5))


def weighted_points(contribution: Contribution) -> int:
    """加权积分 = base_points × 维度权重 × AI-proof 分层系数，四舍五入到整数。

    例如 rfc / technical / tier1: 100 × 0.30 × 1.0 = 30；
    adapter / community / tier2: 80 × 0.30 × 0.6 = 14.4 -> 14；
    docs / community / tier3: 10 × 0.30 × 0.2 = 0.6 -> 1。
    """
    if contribution.dimension not in DIMENSION_WEIGHT:
        raise ValueError(f"未知贡献维度: {contribution.dimension!r}")
    tier = KIND_TIER.get(contribution.kind, "tier3")
    return _round_half_up(
        contribution.base_points
        * DIMENSION_WEIGHT[contribution.dimension]
        * TIER_MULTIPLIER[tier]
    )


# --------------------------------------------------------------------------- #
# 账本
# --------------------------------------------------------------------------- #


class ContributionLedger:
    """贡献积分账本。每条记录与前一条哈希绑定，任何字段被改动都会被 verify 发现。"""

    GENESIS = "0" * 64

    def __init__(self) -> None:
        self.entries: List[Dict[str, Any]] = []
        self.head = self.GENESIS

    # ------------------------------ helpers ------------------------------ #
    @staticmethod
    def canonical(obj: Any) -> str:
        """稳定 JSON 序列化：键排序、无多余空白、保留中文。"""
        return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)

    @classmethod
    def _digest(cls, prev_hash: str, entry_without_hash: Dict[str, Any]) -> str:
        """hash = SHA256(prev_hash || canonical_json(entry_without_hash))。"""
        raw = prev_hash + cls.canonical(entry_without_hash)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    # ------------------------------ public ------------------------------ #
    def append(self, contribution: Contribution) -> Dict[str, Any]:
        """写入一条贡献，返回含 seq / prev_hash / hash / contributor / points 的条目。"""
        seq = len(self.entries) + 1
        body: Dict[str, Any] = {
            "seq": seq,
            "contributor": contribution.contributor,
            "points": weighted_points(contribution),
            "contribution": contribution.to_dict(),
            "prev_hash": self.head,
        }
        digest = self._digest(self.head, body)
        entry = dict(body, hash=digest)
        self.entries.append(entry)
        self.head = digest
        return entry

    def verify(self) -> bool:
        """从创世哈希重算整链；条目内容 / 顺序 / 链头任一被篡改即返回 False。"""
        head = self.GENESIS
        for entry in self.entries:
            body = {k: v for k, v in entry.items() if k != "hash"}
            if body.get("prev_hash") != head:
                return False
            expect = self._digest(body["prev_hash"], body)
            if entry.get("hash") != expect:
                return False
            head = entry["hash"]
        return head == self.head

    def balance(self, contributor: str) -> Dict[str, int]:
        """按维度汇总某贡献者的加权积分，并给出 total。四个维度始终列出（含 0）。"""
        result: Dict[str, int] = {dim: 0 for dim in DIMENSION_WEIGHT}
        result["total"] = 0
        for entry in self.entries:
            if entry.get("contributor") != contributor:
                continue
            points = int(entry.get("points", 0))
            dimension = entry.get("contribution", {}).get("dimension")
            if dimension in DIMENSION_WEIGHT:
                result[dimension] += points
            result["total"] += points
        return result

    def to_list(self) -> List[Dict[str, Any]]:
        """返回条目的浅拷贝列表，避免调用方直接改动内部状态。"""
        return list(self.entries)

    def export_json(self) -> str:
        """导出持久化快照（JSON 字符串）。本模块不持有任何密钥，快照中亦无密钥。"""
        return self.canonical(
            {
                "version": 1,
                "head": self.head,
                "entries": self.entries,
            }
        )

    def import_json(self, data: Any) -> "ContributionLedger":
        """从 export_json 的快照恢复账本；接受 JSON 字符串 / bytes / dict。"""
        if isinstance(data, (bytes, bytearray)):
            data = data.decode("utf-8")
        if isinstance(data, str):
            data = json.loads(data)
        if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
            raise ValueError("贡献账本快照格式无效：缺少 entries 列表")

        self.entries = list(data["entries"])
        fallback = self.entries[-1].get("hash", self.GENESIS) if self.entries else self.GENESIS
        self.head = data.get("head", fallback)
        return self

    def __len__(self) -> int:
        return len(self.entries)
