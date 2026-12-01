# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: MIT
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: c711e332049e4ebf

# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: MIT
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: PENDING-WATERMARK
"""信任根与生产规则包测试：验证"可验真、不可伪造、demo 被拒"。"""
import pytest

from guard.trust import TrustRoot, seal_merkle_root, verify_seal
from guard.rules import issue_rulepack, verify_rulepack, to_policy_kwargs
from guard.policy import Policy


@pytest.fixture
def prod_trust():
    return TrustRoot(seed_hex="ab" * 32)


def test_production_signature_verifies(prod_trust):
    seal = seal_merkle_root("a" * 64, prod_trust)
    assert seal["mode"] == "production"
    assert verify_seal(seal, prod_trust.public_key_hex)


def test_tampered_root_rejected(prod_trust):
    seal = seal_merkle_root("a" * 64, prod_trust)
    bad = dict(seal)
    bad["root"] = "0" * 64
    assert not verify_seal(bad, prod_trust.public_key_hex)


def test_wrong_public_key_rejected(prod_trust):
    seal = seal_merkle_root("a" * 64, prod_trust)
    other = TrustRoot(seed_hex="cd" * 32)
    assert not verify_seal(seal, other.public_key_hex)


def test_demo_signature_rejected_by_public_verifier():
    demo_seal = seal_merkle_root("a" * 64, TrustRoot(demo=True))
    assert demo_seal["mode"] == "demo"
    assert not verify_seal(demo_seal)


def test_rulepack_signature_and_tamper(prod_trust):
    env = issue_rulepack(prod_trust)
    assert verify_rulepack(env, prod_trust.public_key_hex)
    bad = {"pack": dict(env["pack"]), "public_key": env["public_key"], "signature": env["signature"]}
    bad["pack"]["stop_threshold"] = 0.99
    assert not verify_rulepack(bad, prod_trust.public_key_hex)


def test_rulepack_drives_policy(prod_trust):
    env = issue_rulepack(prod_trust)
    kwargs = to_policy_kwargs(env["pack"])
    policy = Policy(**kwargs)
    assert policy.stop_threshold == env["pack"]["stop_threshold"]
    assert policy.pending_limit == env["pack"]["pending_limit"]


def test_demo_rulepack_rejected():
    assert not verify_rulepack(issue_rulepack(TrustRoot(demo=True)))
