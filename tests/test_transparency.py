# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: MIT
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: fc4b44822d293c18

# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: MIT
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: PENDING-WATERMARK
"""透明日志测试：append-only、inclusion、checkpoint链、防伪造/篡改。"""
from guard.transparency import (
    TransparencyLog, leaf_hash, merkle_root, inclusion_proof, verify_inclusion,
    verify_consistency,
)
from guard.trust import TrustRoot


def _log(n, seed="cc"):
    tr = TrustRoot(seed_hex=seed * 32)
    log = TransparencyLog(tr)
    for i in range(n):
        log.append("cred", {"i": i})
    return tr, log


def test_checkpoint_signature():
    tr, log = _log(5)
    cp = log.checkpoint()
    assert TransparencyLog.verify_checkpoint(cp, tr.public_key_hex)


def test_inclusion_proof_all_leaves():
    tr, log = _log(8)
    root = merkle_root(log.leaves())
    for i in range(8):
        leaf = leaf_hash({"i": i})
        assert verify_inclusion(leaf, i, inclusion_proof(log.leaves(), i), root)


def test_inclusion_tamper_rejected():
    tr, log = _log(5)
    p = log.prove({"i": 2})
    assert p
    assert not verify_inclusion("0" * 64, p["index"], p["proof"], p["root"])


def test_checkpoint_chain_prevents_fork():
    tr, log = _log(4)
    cp_old = log.checkpoint()
    for i in range(4, 9):
        log.append("cred", {"i": i})
    cp_new = log.checkpoint()
    assert TransparencyLog.verify_checkpoint_chain(cp_old, cp_new, tr.public_key_hex)
    # 另一把私钥的假日志无法通过链验证
    _, evil = _log(9, seed="dd")
    cp_evil = evil.checkpoint()
    assert not TransparencyLog.verify_checkpoint_chain(cp_old, cp_evil, tr.public_key_hex)


def test_checkpoint_tamper_rejected():
    tr, log = _log(5)
    cp = log.checkpoint()
    bad = dict(cp)
    bad["payload"] = dict(cp["payload"])
    bad["payload"]["root"] = "0" * 64
    assert not TransparencyLog.verify_checkpoint(bad, tr.public_key_hex)


def test_consistency_prefix():
    tr, log = _log(6)
    cs = log.consistency(3)
    assert cs
    assert verify_consistency(cs["root_old"], cs["root_new"], 3, 6, cs["proof"])
    assert not verify_consistency("0" * 64, cs["root_new"], 3, 6, cs["proof"])


def test_forged_credential_not_in_log():
    tr, log = _log(5)
    assert log.prove({"i": 99}) is None


def test_demo_checkpoint_rejected():
    log = TransparencyLog(TrustRoot(demo=True))
    log.append("cred", {"i": 0})
    assert not TransparencyLog.verify_checkpoint(log.checkpoint())


def test_domain_separation():
    # RFC 6962 域隔离：叶子哈希不等于裸 JSON 的 sha256
    import hashlib
    cred = {"a": 1}
    raw = hashlib.sha256(b'{"a":1}').hexdigest()
    assert leaf_hash(cred) != raw
