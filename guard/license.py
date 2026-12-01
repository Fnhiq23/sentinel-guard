# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: Proprietary
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: 00b053ef5c20893a

# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: Proprietary
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: PENDING-WATERMARK
"""SENTINEL 许可证凭证（专有核心）：离线可验签的功能门控。

设计（全网Agent扫描结论：私钥签、公钥验，信任根钉在密钥而非网络）：

  token = base64url(canonical JSON payload) + "." + Ed25519签名

payload 字段：
  kind/version/tenant/tier/features[]/iat/exp/ruleset_ver/nonce/iss

验证：验签 → 钉住的公钥 → 拒 DEMO 签名 → 有效期（含防时钟回拨）→
      features 功能位。fork 没有服务端私钥，签不出能被公钥验证的 token，
      于是自动降级到演示后端。

诚实边界（Agent 报告一致结论）：
  ✅ 能防：伪造许可证、改到期时间、跨租户复制、改功能位、轻度时钟回拨
  ❌ 不能防：有 root 权限者修改本地判断分支/删除状态文件/改系统时钟到有效期内
  ⛔ 根本解决只能靠 TEE/硬件狗——个人开发者阶段不做。
  所以 license 是"威慑 + 门控"，不是绝对安全；真正护城河仍在服务端决策数据。
"""
from __future__ import annotations

import base64
import json
import os
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from .trust import TrustRoot, _HAS_NACL

LICENSE_ENV = "SENTINEL_LICENSE"
LICENSE_FILE_ENV = "SENTINEL_LICENSE_FILE"
# 客户端内置的信任锚：生产公钥通过环境变量注入；缺省用 demo 信任根公钥（只验 demo 签名）
TRUST_PUBKEY_ENV = "SENTINEL_TRUST_PUBLIC_KEY"

FEATURES = ("production_rules", "verified_attestation", "hosted_audit", "sla")


def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64d(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def issue_license(
    trust: TrustRoot,
    tenant: str,
    tier: str,
    features: List[str],
    days: int = 30,
    ruleset_ver: str = "",
    nonce: str = "",
    issued_at: Optional[float] = None,
) -> str:
    """服务端签发许可证 token（仅托管端持有私钥时调用）。"""
    ts = time.time() if issued_at is None else issued_at
    payload: Dict[str, Any] = {
        "kind": "sentinel.license",
        "v": 1,
        "tenant": tenant,
        "tier": tier,
        "features": [f for f in features if f in FEATURES],
        "iat": ts,
        "exp": ts + days * 86400,
        "ruleset_ver": ruleset_ver,
        "nonce": nonce or os.urandom(8).hex(),
        "iss": "sentinel-hosted",
    }
    body = _b64e(TrustRoot.canonical(payload).encode("utf-8"))
    sig = trust.sign_json(payload)
    return f"{body}.{sig}"


def _trusted_pubkey() -> Optional[str]:
    return os.environ.get(TRUST_PUBKEY_ENV)


def verify_license(
    token: str,
    *,
    now: Optional[float] = None,
    require_production: bool = True,
    trusted_public_key: Optional[str] = None,
) -> tuple[bool, Dict[str, Any], str]:
    """验证许可证。返回 (是否通过, payload, 原因)。

    require_production=True 时要求生产公钥+非 demo 签名（公开/生产路径）；
    本地演示可传 False 接受 demo 签名。
    """
    if not _HAS_NACL:
        return False, {}, "PyNaCl 未安装"
    try:
        body, sig = token.rsplit(".", 1)
        payload = json.loads(_b64d(body).decode("utf-8"))
    except Exception:
        return False, {}, "token 格式错误"

    if payload.get("kind") != "sentinel.license" or payload.get("v") != 1:
        return False, payload, "kind/version 不符"

    is_demo = sig.startswith("DEMO:")
    if require_production and is_demo:
        return False, payload, "demo 签名不被接受"

    pk = trusted_public_key or _trusted_pubkey()
    if not pk:
        return False, payload, "未配置信任公钥（SENTINEL_TRUST_PUBLIC_KEY）"

    from nacl.signing import VerifyKey
    from nacl.exceptions import BadSignatureError

    try:
        verify_key = VerifyKey(bytes.fromhex(pk))
        msg = TrustRoot.canonical(payload).encode("utf-8")
        sig_bytes = bytes.fromhex(sig[5:] if is_demo else sig)
        verify_key.verify(msg, sig_bytes)
    except (BadSignatureError, ValueError):
        return False, payload, "签名无效"

    t = time.time() if now is None else now
    if t > payload.get("exp", 0):
        return False, payload, "已过期"
    if t + 300 < payload.get("iat", 0):
        return False, payload, "尚未生效（疑似时钟回拨）"

    return True, payload, "ok"


def features_of(payload: Dict[str, Any]) -> set:
    return set(payload.get("features", [])) & set(FEATURES)


def load_local_license() -> Optional[str]:
    """读取本地许可证（环境变量或文件），供后端门控使用。"""
    raw = os.environ.get(LICENSE_ENV)
    if raw:
        return raw.strip()
    path = os.environ.get(LICENSE_FILE_ENV)
    if path:
        try:
            return Path(path).read_text(encoding="utf-8").strip()
        except OSError:
            return None
    return None
