# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: Proprietary
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: 6e60352d0e356cb2

# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: Proprietary
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: PENDING-WATERMARK
"""CTS Schema Registry：签名清单 + 版本协商（防 fork schema 互操作）。

全网 Agent 扫描结论：0 用户阶段最高杠杆动作是"官方 schema registry + 签名 +
版本协商"——fork 的 schema 无官方私钥签名 → 判定 API 拒收 → 无法互操作。

机制：
  - schema 文件静态托管（CTS-0.1.json，固定 $id）；
  - registry manifest 记录每个 schema 的 digest + Ed25519 签名 + 支持版本；
  - 客户端 adapter 声明 cts_version，服务端按 supported 列表协商；
  - 校验只依赖公钥：伪造的 schema digest 对不上签名 → 拒收。

诚实边界：签名只证明"这份 schema 由官方发布"，不阻止 fork 复制 schema 文件；
但 fork 的判定服务没有官方私钥，签不出能被客户端公钥验证的 registry 条目。
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from guard.trust import TrustRoot
from guard.rules import _verify_with_pk

SCHEMA_DIR = Path(__file__).resolve().parent
MANIFEST_FILE = SCHEMA_DIR / "registry.json"

# 官方支持的 CTS 版本（版本协商白名单）
SUPPORTED_VERSIONS = ("0.1",)


def schema_digest(path: Path) -> str:
    """schema 文件的规范化 SHA256（sort_keys + 紧凑分隔，与语言无关）。"""
    data = json.loads(path.read_text(encoding="utf-8"))
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_registry(trust: Optional[TrustRoot] = None) -> Dict[str, Any]:
    """构建签名 registry（服务端发布时用私钥签）。"""
    tr = trust or TrustRoot()
    entries = []
    for path in sorted(SCHEMA_DIR.glob("CTS-*.json")):
        ver = path.stem.replace("CTS-", "")
        digest = schema_digest(path)
        payload = {
            "kind": "sentinel.cts.schema",
            "version": ver,
            "$id": f"https://sentinel.guard/cts/schema/CTS-{ver}.json",
            "digest": digest,
        }
        entries.append({
            "version": ver,
            "$id": payload["$id"],
            "digest": digest,
            "signature": tr.sign_json(payload),
        })
    return {
        "kind": "sentinel.cts.registry",
        "v": 1,
        "supported": list(SUPPORTED_VERSIONS),
        "entries": entries,
        "public_key": tr.public_key_hex,
        "mode": "production" if tr.is_production else "demo",
    }


def save_registry(trust: Optional[TrustRoot] = None) -> Dict[str, Any]:
    reg = build_registry(trust)
    MANIFEST_FILE.write_text(
        json.dumps(reg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return reg


def load_registry() -> Dict[str, Any]:
    return json.loads(MANIFEST_FILE.read_text(encoding="utf-8"))


def verify_registry(reg: Dict[str, Any], trusted_public_key: Optional[str] = None) -> bool:
    """验证 registry 签名（只需公钥）；demo 签名拒绝。"""
    try:
        pk = trusted_public_key or reg.get("public_key")
        if not pk or pk != reg.get("public_key"):
            return False
        for entry in reg.get("entries", []):
            sig = entry["signature"]
            if sig.startswith("DEMO:"):
                return False
            payload = {
                "kind": "sentinel.cts.schema",
                "version": entry["version"],
                "$id": entry["$id"],
                "digest": entry["digest"],
            }
            if not _verify_with_pk(pk, payload, sig):
                return False
        return True
    except Exception:
        return False


def negotiate_version(client_version: str, reg: Optional[Dict[str, Any]] = None) -> Optional[str]:
    """版本协商：客户端声明的 major.minor 在官方 supported 列表内才接受。"""
    reg = reg or load_registry()
    if client_version.startswith("CTS/"):
        client_version = client_version[4:]
    parts = client_version.split(".")
    key = ".".join(parts[:2]) if len(parts) >= 2 else client_version
    return key if key in reg.get("supported", []) else None


def verify_schema_file(version: str, reg: Optional[Dict[str, Any]] = None) -> bool:
    """验证本地 schema 文件与官方 registry 的 digest 一致（防篡改）。"""
    reg = reg or load_registry()
    path = SCHEMA_DIR / f"CTS-{version}.json"
    if not path.exists():
        return False
    actual = schema_digest(path)
    return any(e["version"] == version and e["digest"] == actual for e in reg.get("entries", []))
