# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: Proprietary
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: 427f467f02ede1c4

# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: Proprietary
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23 (PROPRIETARY CORE)
# File-ID: PENDING-WATERMARK
"""SENTINEL 信任根（专有核心）：Ed25519 非对称签名与验真。

这是"克隆者复制算法、但复制不了信任"的硬核锚点。与旧的对称 HMAC 不同：

  - 私钥只存在于服务端（环境变量 SENTINEL_SIGNING_KEY / SENTINEL_KEY_FILE），
    永不进入仓库、水印清单或任何公开产物；
  - 公钥可安全内置在开源客户端，任何人都能验签，但无法伪造；
  - 即使有人 1:1 复制检测器与水印工具，也签不出能被官方公钥验证的凭证。

接口契约（供开源客户端使用）见 docs/ip/FUSION-ARCHITECTURE.md。

环境变量：
  SENTINEL_SIGNING_KEY  Ed25519 私钥种子（hex, 64 字符）；或
  SENTINEL_KEY_FILE     指向私钥种子文件的路径（前者优先）。
两者都缺省时进入 demo 模式：固定 demo 种子、签名带 "DEMO:" 前缀，
仅本地演示，生产信任根会明确拒绝 demo 签名。
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, Optional

try:
    from nacl.exceptions import BadSignatureError
    from nacl.signing import SigningKey

    _HAS_NACL = True
except ImportError:  # pragma: no cover
    _HAS_NACL = False
    BadSignatureError = Exception  # type: ignore


DEMO_SEED_HEX = "59" * 32  # 固定 demo 种子；与主网隔离
KEY_ENV = "SENTINEL_SIGNING_KEY"
KEY_FILE_ENV = "SENTINEL_KEY_FILE"


class TrustRoot:
    """Ed25519 信任根：签发与验证凭证。"""

    def __init__(self, seed_hex: Optional[str] = None, demo: Optional[bool] = None) -> None:
        if not _HAS_NACL:
            raise RuntimeError("PyNaCl 未安装：pip install PyNaCl")
        raw = seed_hex or os.environ.get(KEY_ENV) or self._load_key_file()
        # 显式 seed_hex 传入视为生产用途；仅完全缺省才是 demo
        explicit = seed_hex is not None
        self.demo = demo if demo is not None else (raw is None and not explicit)
        if raw is None:
            raw = DEMO_SEED_HEX
        seed = bytes.fromhex(raw.strip())
        if len(seed) != 32:
            raise ValueError("Ed25519 私钥种子必须是 32 字节（64 hex 字符）")
        self._signing_key = SigningKey(seed)
        self._verify_key = self._signing_key.verify_key

    @staticmethod
    def _load_key_file() -> Optional[str]:
        path = os.environ.get(KEY_FILE_ENV)
        if not path:
            return None
        try:
            return Path(path).read_text(encoding="utf-8").strip()
        except OSError:
            return None

    @property
    def public_key_hex(self) -> str:
        """可安全公开的验真公钥。"""
        return bytes(self._verify_key).hex()

    @property
    def is_production(self) -> bool:
        return not self.demo

    def sign(self, payload: bytes) -> str:
        """对字节串签名，返回 hex。demo 模式加 "DEMO:" 前缀。"""
        sig = self._signing_key.sign(payload).signature
        return ("DEMO:" if self.demo else "") + sig.hex()

    def sign_json(self, obj: Any) -> str:
        return self.sign(self.canonical(obj).encode("utf-8"))

    def verify(self, payload: bytes, signature_hex: str) -> bool:
        """验签。生产根拒绝 demo 签名；篡改/伪造均失败。"""
        is_demo_sig = signature_hex.startswith("DEMO:")
        if is_demo_sig != self.demo:
            return False
        try:
            self._verify_key.verify(payload, bytes.fromhex(signature_hex[5:] if is_demo_sig else signature_hex))
            return True
        except (BadSignatureError, ValueError):
            return False

    def verify_json(self, obj: Any, signature_hex: str) -> bool:
        return self.verify(self.canonical(obj).encode("utf-8"), signature_hex)

    @staticmethod
    def canonical(obj: Any) -> str:
        """与 guard.audit.AuditChain.canonical 同构的稳定序列化。"""
        return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def seal_merkle_root(merkle_root: str, trust: Optional[TrustRoot] = None) -> Dict[str, Any]:
    """把 merkle root 封装成可验真的溯源凭证。

    返回 dict 含 root / payload / public_key / signature / mode。
    客户端内置 public_key 即可校验，但拿不到私钥就无法伪造假 root。
    """
    tr = trust or TrustRoot()
    payload: Dict[str, Any] = {"kind": "sentinel.merkle.seal", "v": 1, "root": merkle_root}
    return {
        "root": merkle_root,
        "payload": payload,
        "public_key": tr.public_key_hex,
        "signature": tr.sign_json(payload),
        "mode": "production" if tr.is_production else "demo",
    }


def verify_seal(seal: Dict[str, Any], public_key_hex: Optional[str] = None) -> bool:
    """独立验真函数（客户端可调，只需公钥）。"""
    try:
        if public_key_hex is not None and seal.get("public_key") != public_key_hex:
            return False
        sig = seal["signature"]
        is_demo = sig.startswith("DEMO:")
        if is_demo:
            return False  # 公开验真端一律拒绝 demo 签名
        from nacl.signing import VerifyKey

        vk = VerifyKey(bytes.fromhex(seal["public_key"]))
        msg = TrustRoot.canonical(seal["payload"]).encode("utf-8")
        vk.verify(msg, bytes.fromhex(sig))
        return seal["payload"].get("root") == seal.get("root")
    except Exception:
        return False
