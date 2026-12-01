# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: MIT
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: 2db7345d7431cedf

# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: MIT
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: PENDING-WATERMARK
"""CTS Schema Registry 测试：签名验真、版本协商、防篡改。"""
import json

import jsonschema
import pytest

from cts.events import from_guard_event
from cts.schema.registry import (
    build_registry, negotiate_version, schema_digest, verify_registry,
    verify_schema_file, SCHEMA_DIR,
)
from guard.providers import MockProvider
from guard.trust import TrustRoot


def test_real_cts_events_validate_against_schema():
    schema = json.loads((SCHEMA_DIR / "CTS-0.1.json").read_text(encoding="utf-8"))
    events = MockProvider().trajectory("overserve")[:5]
    cts = [from_guard_event(e, "创建订单并查询支付状态").to_dict() for e in events]
    for ev in cts:
        jsonschema.validate(ev, schema)


def test_registry_signature_production():
    tr = TrustRoot(seed_hex="12" * 32)
    reg = build_registry(tr)
    assert reg["mode"] == "production"
    assert verify_registry(reg, tr.public_key_hex)


def test_registry_signature_tamper_rejected():
    tr = TrustRoot(seed_hex="13" * 32)
    reg = build_registry(tr)
    bad = json.loads(json.dumps(reg))
    bad["entries"][0]["digest"] = "0" * 64
    assert not verify_registry(bad, tr.public_key_hex)


def test_committed_registry_is_demo_signed():
    # 仓库里的 registry 必须是 demo 签名（无私钥泄露）
    reg = json.loads((SCHEMA_DIR / "registry.json").read_text(encoding="utf-8"))
    assert reg["mode"] == "demo"
    assert reg["entries"][0]["signature"].startswith("DEMO:")
    assert not verify_registry(reg)  # 公开验真端拒绝 demo 签名


def test_version_negotiation():
    tr = TrustRoot(seed_hex="14" * 32)
    reg = build_registry(tr)
    assert negotiate_version("0.1", reg) == "0.1"
    assert negotiate_version("CTS/0.1", reg) == "0.1"
    assert negotiate_version("0.2", reg) is None
    assert negotiate_version("9.9", reg) is None


def test_schema_file_integrity():
    tr = TrustRoot(seed_hex="15" * 32)
    reg = build_registry(tr)
    assert verify_schema_file("0.1", reg)


def test_schema_digest_is_canonical():
    d1 = schema_digest(SCHEMA_DIR / "CTS-0.1.json")
    raw = json.loads((SCHEMA_DIR / "CTS-0.1.json").read_text(encoding="utf-8"))
    canonical = json.dumps(raw, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    import hashlib
    assert d1 == hashlib.sha256(canonical.encode()).hexdigest()
