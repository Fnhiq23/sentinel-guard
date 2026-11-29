# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: MIT
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: 897f5d8ff496080d

"""贡献证明：HMAC-SHA256 离线签名凭证 + 纯字符串 SVG 徽章。

合规红线（务必先读）
--------------------
本模块只做**离线签名与静态展示**：

* 不实现任何 token / 代币 / 区块链 / 智能合约 / 转账 / 募资功能；
* 签名只是"证明这份声明由 attestor 签发且未被改动"的校验码，不是数字资产；
* 积分与徽章都不可交易、不可提现；SVG 仅用于 README / 文档展示，无外链、无脚本。

设计思路与 ``guard/audit.py`` 的 receipt 一致：对 canonical JSON 做 HMAC-SHA256，
用 ``hmac.compare_digest`` 做常量时间比较，避免时序侧信道。
"""
from __future__ import annotations

import hashlib
import hmac
import html
import json
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional


@dataclass
class Attestation:
    """一份可验证的贡献证明。``signature`` 覆盖除自身外的全部字段。"""

    contributor: str
    role: str
    claim: str
    evidence_urls: List[str]
    issued_at: float
    attestor: str
    signature: str = ""

    def payload(self) -> Dict[str, Any]:
        """返回被签名的规范化载荷（不含签名本身）。"""
        return {
            "contributor": self.contributor,
            "role": self.role,
            "claim": self.claim,
            "evidence_urls": list(self.evidence_urls),
            "issued_at": self.issued_at,
            "attestor": self.attestor,
        }


# --------------------------------------------------------------------------- #
# 签名 / 验签
# --------------------------------------------------------------------------- #


def _canonical(obj: Any) -> str:
    """与 guard.audit.AuditChain.canonical 同构的稳定序列化。"""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _sign(payload: Dict[str, Any], secret_key: str) -> str:
    key = secret_key.encode("utf-8") if isinstance(secret_key, str) else secret_key
    message = _canonical(payload).encode("utf-8")
    return hmac.new(key, message, hashlib.sha256).hexdigest()


def issue_attestation(
    contributor: str,
    role: str,
    claim: str,
    evidence_urls: List[str],
    attestor: str,
    secret_key: str,
    issued_at: Optional[float] = None,
) -> Attestation:
    """签发贡献证明。``issued_at`` 省略时取当前时间戳（可显式传入以保证可复现）。"""
    attestation = Attestation(
        contributor=contributor,
        role=role,
        claim=claim,
        evidence_urls=list(evidence_urls),
        issued_at=time.time() if issued_at is None else issued_at,
        attestor=attestor,
        signature="",
    )
    attestation.signature = _sign(attestation.payload(), secret_key)
    return attestation


def verify_attestation(a: Attestation, secret_key: str) -> bool:
    """验签：签名缺失 / 密钥错误 / 任一被签名字段被改动都会返回 False。"""
    try:
        if not a.signature:
            return False
        expect = _sign(a.payload(), secret_key)
        return hmac.compare_digest(expect, a.signature)
    except (TypeError, AttributeError):
        return False


# --------------------------------------------------------------------------- #
# 展示
# --------------------------------------------------------------------------- #


def to_badge_svg(a: Attestation) -> str:
    """生成深色科技风 SVG 徽章（纯字符串拼接、无外部依赖、无脚本）。

    所有插入 SVG 的文本都经 ``html.escape(..., quote=True)`` 转义，
    防止贡献者名 / 角色 / 声明中的 ``< & " ' >`` 破坏 XML 结构或注入内容。
    """
    who = html.escape(a.contributor, quote=True)
    role = html.escape(a.role, quote=True)
    claim = html.escape(a.claim, quote=True)

    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="360" height="96" '
        'viewBox="0 0 360 96" role="img" '
        'aria-label="SENTINEL verified contributor badge">'
        '<title>SENTINEL contribution attestation</title>'
        '<desc>' + claim + '</desc>'
        '<defs>'
        '<linearGradient id="sentinel-badge-bg" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0%" stop-color="#0b1020"/>'
        '<stop offset="100%" stop-color="#141d33"/>'
        '</linearGradient>'
        '</defs>'
        '<rect x="1" y="1" width="358" height="94" rx="12" '
        'fill="url(#sentinel-badge-bg)" stroke="#2b3a5c" stroke-width="1.5"/>'
        '<rect x="14" y="20" width="4" height="56" rx="2" fill="#39d3b2"/>'
        '<circle cx="52" cy="48" r="18" fill="#12263a" stroke="#39d3b2" stroke-width="2"/>'
        '<path d="M44 48 l6 6 l12 -13" fill="none" stroke="#39d3b2" stroke-width="3" '
        'stroke-linecap="round" stroke-linejoin="round"/>'
        '<text x="84" y="38" fill="#8098c0" '
        'font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" '
        'font-size="10" letter-spacing="1.5">SENTINEL / VERIFIED CONTRIBUTOR</text>'
        '<text x="84" y="62" fill="#e8f1ff" '
        'font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" '
        'font-size="16" font-weight="700">' + who + '</text>'
        '<text x="84" y="80" fill="#39d3b2" '
        'font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" '
        'font-size="12">' + role + '</text>'
        '</svg>'
    )
