# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: MIT
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: be74c33e25559109

"""SENTINEL economy：内部贡献积分账本 + 法币收益分账计算 + 贡献证明。

合规红线（务必先读）
--------------------
本包是 SENTINEL 项目组内部的**记账与核算工具**：

* 不实现任何 token / 代币 / 区块链 / 智能合约 / 转账 / 募资功能；
* "积分"只是内部贡献记分单位，**不可交易、不可提现、不具有财产属性**；
* 收益分账只计算法币（美元美分）份额并生成报告，不执行支付；
* 贡献证明只是离线 HMAC 签名与静态 SVG 展示，不产生任何数字资产。

中国大陆个人主体不得发币 / 发行代币 / 公开募资；本包严格避开上述行为。
import 与构造过程零网络请求，所有数据留在本机 JSON 快照中。
"""
from __future__ import annotations

from .attestation import (
    Attestation,
    issue_attestation,
    to_badge_svg,
    verify_attestation,
)
from .ledger import (
    DIMENSION_WEIGHT,
    KIND_TIER,
    POINTS_TABLE,
    TIER_MULTIPLIER,
    Contribution,
    ContributionLedger,
    weighted_points,
)
from .revenue import (
    PAYOUT_THRESHOLD_CENTS,
    SPLIT_LABELS,
    SPLIT_POLICY,
    Allocation,
    RevenuePool,
    allocate,
)

__all__ = [
    "Attestation",
    "Contribution",
    "ContributionLedger",
    "Allocation",
    "RevenuePool",
    "DIMENSION_WEIGHT",
    "KIND_TIER",
    "POINTS_TABLE",
    "TIER_MULTIPLIER",
    "PAYOUT_THRESHOLD_CENTS",
    "SPLIT_LABELS",
    "SPLIT_POLICY",
    "weighted_points",
    "allocate",
    "issue_attestation",
    "verify_attestation",
    "to_badge_svg",
]
