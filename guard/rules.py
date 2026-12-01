# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: Proprietary
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: c5cf09bd15a922c1

# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: Proprietary
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: PENDING-WATERMARK
"""SENTINEL 生产规则包（专有核心）：决策数据不入库，服务端运行时注入。

深度融合的第一性原理：算法可公开，决策数据不可公开。

上一版把生产阈值/权重/白名单硬编码在公开文件里，克隆者 clone 后能
复刻出几乎相同的判定——这是错的。本版改为：

  - 公开文件里只有 DEFAULTS（=演示值，与 detector 默认一致），不含真实决策数据；
  - 真实生产规则包只在服务端运行时从环境变量 SENTINEL_RULEPACK_JSON
    或 SENTINEL_RULEPACK_FILE 读取，**永不写入仓库/清单/公开产物**；
  - 规则包经 Ed25519 签名下发，客户端可验真但无法伪造；
  - fork 拿到本文件也只能得到演示阈值，判不准、且拿不到签名更新。

环境变量：
  SENTINEL_RULEPACK_JSON  生产规则包 JSON 字符串（优先）
  SENTINEL_RULEPACK_FILE  指向规则包 JSON 文件的路径
两者都缺省时返回 DEMO_DEFAULTS 并标记 mode=demo（签名带 DEMO: 前缀，验真端拒绝）。
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, Optional

from .trust import TrustRoot

RULEPACK_ENV = "SENTINEL_RULEPACK_JSON"
RULEPACK_FILE_ENV = "SENTINEL_RULEPACK_FILE"

# 公开演示默认值：与 guard.detector 默认一致（stop=0.65 / warn=0.45 / pending_limit=3）。
# 注意：这里**刻意不含**任何生产决策数据。真实值只在服务端运行时注入。
DEMO_DEFAULTS: Dict[str, Any] = {
    "schema_version": "sentinel.rules/1",
    "version": "demo-default",
    "stop_threshold": 0.65,
    "warn_threshold": 0.45,
    "pending_limit": 3,
    "signal_weights": {},  # 空=使用 detector 内置默认权重
    "status_tool_whitelist": [],
    "patterns": [],
}


def _load_runtime_rulepack() -> Optional[Dict[str, Any]]:
    """从服务端环境变量/文件读取真实规则包；失败返回 None（降级 demo）。"""
    raw = os.environ.get(RULEPACK_ENV)
    if not raw:
        path = os.environ.get(RULEPACK_FILE_ENV)
        if not path:
            return None
        try:
            raw = Path(path).read_text(encoding="utf-8")
        except OSError:
            return None
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else None
    except (ValueError, TypeError):
        return None


def effective_rulepack() -> Dict[str, Any]:
    """当前生效规则包：服务端有注入则用它，否则用公开 demo 默认值。"""
    return _load_runtime_rulepack() or dict(DEMO_DEFAULTS)


def is_production_rules() -> bool:
    """是否加载了真实生产规则包（决策数据只在服务端存在时为 True）。"""
    return _load_runtime_rulepack() is not None


def issue_rulepack(
    trust: TrustRoot,
    overrides: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """服务端签发规则包：内容 + Ed25519 签名 + 公钥。

    在服务端调用时读取环境变量里的真实规则；缺环境变量时签发的只是 demo 默认值，
    且 mode=demo（签名带 DEMO: 前缀），公开验真端会拒绝——安全地失败。
    """
    pack = effective_rulepack()
    pack = dict(pack)
    if overrides:
        pack.update(overrides)
    envelope = {"kind": "sentinel.rulepack", "v": 1, "pack": pack}
    prod_rules = is_production_rules()
    return {
        "pack": pack,
        "public_key": trust.public_key_hex,
        "signature": trust.sign_json(envelope),
        "mode": "production" if (trust.is_production and prod_rules) else "demo",
    }


def verify_rulepack(envelope: Dict[str, Any], trusted_public_key: Optional[str] = None) -> bool:
    """客户端校验规则包签名；签名不符、公钥不匹配或 demo 签名均拒绝。"""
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


def to_detector_kwargs(pack: Dict[str, Any]) -> Dict[str, Any]:
    """把规则包转成 CompletionDetector 可用的构造参数（含信号权重）。"""
    kw = to_policy_kwargs(pack)
    weights = pack.get("signal_weights") or {}
    if weights:
        kw["signal_weights"] = weights
    return {k: v for k, v in kw.items() if k in {
        "stop_threshold", "warn_threshold", "pending_limit", "signal_weights"
    }}
