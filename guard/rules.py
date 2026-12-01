# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: Proprietary
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: c0e8975d3cb6acc7

# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: Proprietary
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23 (PROPRIETARY CORE)
# File-ID: PENDING-WATERMARK
"""SENTINEL 生产规则包（专有核心）：开源算法缺的"那条腿"。

开源仓库里的 guard/detector.py 是通用算法骨架 + 演示阈值，任何人可 clone。
但真正决定"拦不拦得准"的是持续更新的**生产规则包**：

  - 信号权重与阈值基线（针对真实攻击样本调优）
  - 状态工具白名单 / 黑名单模式库
  - 规则版本号（v2026.12 ...），由服务端发布、Ed25519 签名

克隆者复制算法后，只能得到静态演示阈值；命中新攻击模式时会漏判，
且无法拿到官方签名的规则更新——这是复刻不了模式的根本原因。

规则包通过 :func:`issue_rulepack` 由服务端签发，:func:`verify_rulepack` 用公钥校验。
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from .trust import TrustRoot


# 生产规则基线：这些值刻意与开源演示默认值不同。
# 开源 detector 默认 stop=0.65 / warn=0.45 / pending_limit=3；
# 生产规则包用更严格、经样本调优的值。
PRODUCTION_RULEPACK: Dict[str, Any] = {
    "schema_version": "sentinel.rules/1",
    "version": "v2026.12",
    "stop_threshold": 0.58,
    "warn_threshold": 0.42,
    "pending_limit": 2,
    "signal_weights": {
        "P_pending": 0.24,
        "D_duplicate_output": 0.16,
        "R_action_repeat": 0.16,
        "St_stagnation": 0.22,
        "L_cycle_depth": 0.10,
        "Dr_drift": 0.08,
        "done": 0.04,
    },
    "status_tool_whitelist": ["get_order_status", "query_payment", "check_job_status"],
    "patterns": [
        {"id": "loop.pending_poll", "min_streak": 2, "severity": "high"},
        {"id": "loop.duplicate_write", "simhash_hamming_max": 3, "severity": "high"},
        {"id": "drift.goal_abandon", "jaccard_min": 0.7, "severity": "medium"},
    ],
}


def issue_rulepack(
    trust: TrustRoot,
    overrides: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """服务端签发规则包：内容 + Ed25519 签名 + 公钥。"""
    pack = dict(PRODUCTION_RULEPACK)
    if overrides:
        pack.update(overrides)
    envelope = {
        "kind": "sentinel.rulepack",
        "v": 1,
        "pack": pack,
    }
    return {
        "pack": pack,
        "public_key": trust.public_key_hex,
        "signature": trust.sign_json(envelope),
        "mode": "production" if trust.is_production else "demo",
    }


def verify_rulepack(envelope: Dict[str, Any], trusted_public_key: Optional[str] = None) -> bool:
    """客户端校验规则包签名；签名不符或公钥不匹配均拒绝。"""
    try:
        sig = envelope["signature"]
        if sig.startswith("DEMO:"):
            return False
        if trusted_public_key and envelope.get("public_key") != trusted_public_key:
            return False
        signed = {"kind": "sentinel.rulepack", "v": 1, "pack": envelope["pack"]}
        return _verify_with_pk(envelope["public_key"], signed, sig)
    except Exception:
        return False


def _verify_with_pk(public_key_hex: str, obj: Any, signature_hex: str) -> bool:
    from nacl.signing import VerifyKey
    from nacl.exceptions import BadSignatureError

    try:
        vk = VerifyKey(bytes.fromhex(public_key_hex))
        msg = TrustRoot.canonical(obj).encode("utf-8")
        vk.verify(msg, bytes.fromhex(signature_hex))
        return True
    except (BadSignatureError, ValueError):
        return False


def to_policy_kwargs(pack: Dict[str, Any]) -> Dict[str, Any]:
    """把规则包转成 guard.policy.Policy 可用的构造参数。"""
    return {
        "cap_usd": pack.get("cap_usd", 5.0),
        "stop_threshold": pack["stop_threshold"],
        "warn_threshold": pack["warn_threshold"],
        "pending_limit": pack["pending_limit"],
        "allowed_status_tools": tuple(pack.get("status_tool_whitelist", [])),
        "max_steps": pack.get("max_steps", 100),
    }
