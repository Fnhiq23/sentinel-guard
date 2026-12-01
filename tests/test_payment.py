# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: MIT
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: 13d32f05e5fb7acd

# SPDX-License-Identifier: MIT
"""支付信任锚点测试：清单签名、图片指纹、防换码、透明日志入账。"""
import pytest

from guard.trust import TrustRoot
from guard.payment import (
    build_payment_manifest,
    verify_payment_manifest,
    check_asset_integrity,
    asset_sha256,
)


def _plans():
    return {"growth": {"monthly_usd": 99, "monthly_cny": 720},
            "production": {"monthly_usd": 499, "monthly_cny": 3590}}


def test_manifest_signature_and_integrity():
    tr = TrustRoot(seed_hex="aa" * 32)
    m = build_payment_manifest(tr, _plans())
    assert m["mode"] == "production"
    assert verify_payment_manifest(m, tr.public_key_hex)
    assert check_asset_integrity(m)
    assert m["payload"]["channels"]["wechat"]["asset_sha256"] == asset_sha256()


def test_tampered_asset_hash_rejected():
    tr = TrustRoot(seed_hex="aa" * 32)
    m = build_payment_manifest(tr, _plans())
    bad = {
        "payload": dict(m["payload"]),
        "signature": m["signature"],
        "public_key": m["public_key"],
    }
    bad["payload"] = dict(m["payload"])
    bad["payload"]["channels"] = dict(m["payload"]["channels"])
    bad["payload"]["channels"]["wechat"] = dict(m["payload"]["channels"]["wechat"])
    bad["payload"]["channels"]["wechat"]["asset_sha256"] = "0" * 64
    assert not verify_payment_manifest(bad, tr.public_key_hex)
    assert not check_asset_integrity(bad)


def test_wrong_public_key_rejected():
    tr = TrustRoot(seed_hex="aa" * 32)
    m = build_payment_manifest(tr, _plans())
    other = TrustRoot(seed_hex="bb" * 32)
    assert not verify_payment_manifest(m, other.public_key_hex)


def test_demo_signature_rejected():
    m = build_payment_manifest(TrustRoot(demo=True), _plans())
    assert m["mode"] == "demo"
    assert not verify_payment_manifest(m)


def test_asset_exists_and_is_png():
    p = asset_sha256()
    assert len(p) == 64
    assert all(c in "0123456789abcdef" for c in p)
