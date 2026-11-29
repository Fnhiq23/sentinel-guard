# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: MIT
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: cbc1cbabc07bab77

"""收益分账计算器：整数分账（最大余数法）+ 支付阈值递延 + 退款冲正。

合规红线（务必先读）
--------------------
本模块只做**法币（美元美分）的离线核算与报表生成**：

* 不实现任何 token / 代币 / 区块链 / 智能合约 / 转账 / 募资功能；
* 不调用支付网关、不落库到外部系统，也不产生任何"积分提现"路径；
* 输出仅是给财务/治理人工复核的 Markdown 报告；实际支付由合规主体线下完成。

中国大陆个人主体不得发币 / 发行代币 / 公开募资；这里的"贡献者分账"是按贡献积分
占比计算的**法币劳务/贡献报酬份额**，不是利润分配权、不是证券、不可交易。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from .ledger import ContributionLedger

# --------------------------------------------------------------------------- #
# 常量
# --------------------------------------------------------------------------- #

#: 分账政策（百分比，合计 100）。dict 保持插入顺序，作为最大余数法同余数时的稳定 tie-break。
SPLIT_POLICY: Dict[str, int] = {
    "operations": 45,
    "maintainers": 25,
    "contributors": 15,
    "ecosystem_reserve": 10,
    "security": 5,
}

#: 报告中的中文档位名。
SPLIT_LABELS: Dict[str, str] = {
    "operations": "运营与基础设施",
    "maintainers": "维护者",
    "contributors": "贡献者",
    "ecosystem_reserve": "生态储备",
    "security": "安全专项",
}

#: 最低支付阈值：低于 $20（2000 美分）的份额不作当期支付，滚入下季度合并。
#: 理由：跨境法币支付（PayPal/银行）有固定成本，$1 级小额支付不经济。
PAYOUT_THRESHOLD_CENTS = 2000


# --------------------------------------------------------------------------- #
# 数据结构
# --------------------------------------------------------------------------- #


@dataclass
class RevenuePool:
    """一个季度的收入池，全部以美分为单位（避免浮点金额）。"""

    quarter: str
    gross_usd_cents: int
    refunds_usd_cents: int = 0
    note: str = ""


@dataclass
class Allocation:
    """分账结果。所有金额均为整数美分。"""

    quarter: str
    net_cents: int
    splits: Dict[str, int]
    contributor_payouts: List[Dict[str, Any]] = field(default_factory=list)
    deferred: List[Dict[str, Any]] = field(default_factory=list)
    #: floor 之后、按最大余数法再分配出去的余量（美分）。再分配后各档之和精确等于净收入。
    rounding_residual: int = 0

    def to_report_markdown(self) -> str:
        """生成可贴入文档的透明分账报告（中文）。"""
        lines: List[str] = [
            f"# SENTINEL 收益分账报告 · {self.quarter}",
            "",
            "> 本报告由内部记账工具生成，仅用于法币（美元美分）分账核算；"
            "不涉及代币、链上转账、募资或积分提现。",
            "",
            f"- 净收入：**${self.net_cents / 100:.2f}**（{self.net_cents} 美分）",
            f"- 最大余数法再分配余量：{self.rounding_residual} 美分（已精确回填，无舍入损失）",
            f"- 最低支付阈值：${PAYOUT_THRESHOLD_CENTS / 100:.2f}",
            "",
            "## 档位分配",
            "",
            "| 档位 | 比例 | 金额（美分） | 金额（美元） |",
            "| --- | ---: | ---: | ---: |",
        ]
        for name, pct in SPLIT_POLICY.items():
            cents = self.splits.get(name, 0)
            lines.append(
                f"| {SPLIT_LABELS.get(name, name)} (`{name}`) | {pct}% | "
                f"{cents} | ${cents / 100:.2f} |"
            )
        lines.append(f"| **合计** | **100%** | **{sum(self.splits.values())}** | "
                     f"**${sum(self.splits.values()) / 100:.2f}** |")

        lines += ["", "## 贡献者明细", ""]
        if self.contributor_payouts:
            lines += [
                "| 贡献者 | 积分占比 | 本期应付（含往期递延） | 金额（美元） |",
                "| --- | ---: | ---: | ---: |",
            ]
            for item in self.contributor_payouts:
                cents = int(item["cents"])
                lines.append(
                    f"| {item['contributor']} | {item['points_share'] * 100:.2f}% | "
                    f"{cents} | ${cents / 100:.2f} |"
                )
        else:
            lines.append("本期无达到支付阈值的贡献者。")

        lines += ["", "## 递延至下季度", ""]
        if self.deferred:
            lines += [
                "| 贡献者 | 金额（美分） | 金额（美元） | 原因 |",
                "| --- | ---: | ---: | --- |",
            ]
            for item in self.deferred:
                cents = int(item["cents"])
                lines.append(
                    f"| {item['contributor']} | {cents} | ${cents / 100:.2f} | "
                    f"{item['reason']} |"
                )
        else:
            lines.append("无递延金额。")

        lines.append("")
        return "\n".join(lines)


# --------------------------------------------------------------------------- #
# 内部工具
# --------------------------------------------------------------------------- #


def _largest_remainder(total: int, weights: Dict[str, int]) -> Dict[str, int]:
    """整数版最大余数法：按 weights 比例把 total 分配完毕，全程无浮点运算。

    1. 每档先取 ``floor(total * weight / sum(weights))``；
    2. 剩余 ``total - sum(floors)`` 美分，按小数余数从大到小每档补 1 美分；
    3. 余数相同则按 weights 的插入顺序（稳定排序）决定，保证结果可复现。
    """
    keys = list(weights)
    result: Dict[str, int] = {key: 0 for key in keys}
    if total <= 0:
        return result
    denominator = sum(weights.values())
    if denominator <= 0:
        return result

    # (-余数, 插入序号)：升序排序 => 余数大的在前，同余数保持插入顺序。
    order: List[Tuple[int, int]] = []
    assigned = 0
    for index, key in enumerate(keys):
        quotient, remainder = divmod(total * weights[key], denominator)
        result[key] = quotient
        assigned += quotient
        order.append((-remainder, index))

    order.sort()  # Python sort 稳定：同余数按 index 升序
    for _, index in order[: total - assigned]:
        result[keys[index]] += 1
    return result


def _floor_residual(total: int, weights: Dict[str, int]) -> int:
    """仅做 floor 时的未分配余量，用于报告中的 rounding_residual 字段。"""
    if total <= 0 or not weights:
        return 0
    denominator = sum(weights.values())
    if denominator <= 0:
        return 0
    return total - sum((total * w) // denominator for w in weights.values())


# --------------------------------------------------------------------------- #
# 主入口
# --------------------------------------------------------------------------- #


def allocate(
    pool: RevenuePool,
    ledger: ContributionLedger,
    carry_in: Optional[Dict[str, int]] = None,
) -> Allocation:
    """计算一个季度的整数分账结果。

    ``carry_in`` 为上季度 ``deferred`` 中各贡献者的美分余额，传入后与本期份额合并，
    合计达到阈值（$20）的部分才进入 ``contributor_payouts``，未达标的继续递延。
    """
    net_cents = pool.gross_usd_cents - pool.refunds_usd_cents
    if net_cents < 0:
        raise ValueError(
            f"退款额超过毛收入：gross={pool.gross_usd_cents}, refunds={pool.refunds_usd_cents}"
        )

    bucket_weights = {name: int(pct) for name, pct in SPLIT_POLICY.items()}
    splits = _largest_remainder(net_cents, bucket_weights)
    residual = _floor_residual(net_cents, bucket_weights)

    # 贡献者池按各人 weighted_points 占比再分配（同样用整数最大余数法）。
    points_by_contributor: Dict[str, int] = {}
    for entry in ledger.to_list():
        name = entry.get("contributor")
        if not name:
            continue
        points_by_contributor[name] = points_by_contributor.get(name, 0) + int(entry.get("points", 0))
    contributor_cents = _largest_remainder(splits.get("contributors", 0), points_by_contributor)

    total_points = sum(points_by_contributor.values())
    incoming = carry_in or {}

    payouts: List[Dict[str, Any]] = []
    deferred: List[Dict[str, Any]] = []
    for name, cents in contributor_cents.items():
        combined = cents + int(incoming.get(name, 0))
        share = points_by_contributor[name] / total_points if total_points else 0.0
        item: Dict[str, Any] = {
            "contributor": name,
            "points_share": round(share, 6),
            "cents": combined,
        }
        if combined >= PAYOUT_THRESHOLD_CENTS:
            payouts.append(item)
        else:
            deferred.append(dict(item, reason=f"低于 ${PAYOUT_THRESHOLD_CENTS / 100:.0f} 支付阈值，滚入下季度"))

    return Allocation(
        quarter=pool.quarter,
        net_cents=net_cents,
        splits=splits,
        contributor_payouts=payouts,
        deferred=deferred,
        rounding_residual=residual,
    )
