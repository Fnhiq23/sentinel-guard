# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: MIT
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: 1d94b2693d9a23b5

# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: MIT
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: PENDING-WATERMARK
"""深度融合架构测试：决策数据外置、License门控、可插拔后端、服务端判定。"""
import json
import os
import time

import pytest

from guard.trust import TrustRoot
from guard.rules import (
    DEMO_DEFAULTS,
    effective_rulepack,
    is_production_rules,
    issue_rulepack,
    to_detector_kwargs,
    verify_rulepack,
)
from guard.license import (
    features_of,
    issue_license,
    verify_license,
)
from guard.decision import load_backend, ReferenceBackend, ProductionBackend
from guard.providers import GuardEvent, MockProvider


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for k in ("SENTINEL_RULEPACK_JSON", "SENTINEL_RULEPACK_FILE",
              "SENTINEL_LICENSE", "SENTINEL_LICENSE_FILE",
              "SENTINEL_TRUST_PUBLIC_KEY"):
        monkeypatch.delenv(k, raising=False)


# ---- 决策数据外置 ----
def test_no_production_data_in_public_defaults():
    assert not is_production_rules()
    assert effective_rulepack()["stop_threshold"] == DEMO_DEFAULTS["stop_threshold"]
    # 公开默认值不含真实生产阈值 0.55 之类
    assert effective_rulepack()["version"] == "demo-default"


def test_runtime_rulepack_injection(monkeypatch):
    monkeypatch.setenv("SENTINEL_RULEPACK_JSON", json.dumps({
        "schema_version": "sentinel.rules/1", "version": "v2026.12-SECRET",
        "stop_threshold": 0.55, "warn_threshold": 0.40, "pending_limit": 2,
        "signal_weights": {"P_pending": 0.30}, "status_tool_whitelist": ["secret"],
        "patterns": [],
    }))
    assert is_production_rules()
    rp = effective_rulepack()
    assert rp["stop_threshold"] == 0.55
    kw = to_detector_kwargs(rp)
    assert kw["signal_weights"] == {"P_pending": 0.30}
    assert "status_tool_whitelist" not in kw  # 不属于 detector kwargs


# ---- License 门控 ----
def test_license_valid_and_tamper():
    tr = TrustRoot(seed_hex="77" * 32)
    tok = issue_license(tr, "acme", "production", ["production_rules", "sla"], days=30)
    ok, payload, _ = verify_license(tok, trusted_public_key=tr.public_key_hex)
    assert ok and "production_rules" in features_of(payload)
    body, sig = tok.rsplit(".", 1)
    p = json.loads(__import__("base64").urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    p["features"] = ["sla_unlimited"]
    bad_body = __import__("base64").urlsafe_b64encode(
        json.dumps(p, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).decode().rstrip("=")
    assert not verify_license(bad_body + "." + sig, trusted_public_key=tr.public_key_hex)[0]


def test_license_expiry_and_demo():
    tr = TrustRoot(seed_hex="88" * 32)
    tok = issue_license(tr, "acme", "production", ["production_rules"], days=1)
    assert not verify_license(tok, now=time.time() + 2 * 86400,
                              trusted_public_key=tr.public_key_hex)[0]
    demo_tok = issue_license(TrustRoot(demo=True), "x", "demo", ["production_rules"])
    assert not verify_license(demo_tok, trusted_public_key=tr.public_key_hex)[0]


# ---- 可插拔后端 ----
def test_backend_degrades_without_license():
    assert isinstance(load_backend("task"), ReferenceBackend)


def test_backend_upgrades_with_license_and_rules(monkeypatch):
    tr = TrustRoot(seed_hex="99" * 32)
    monkeypatch.setenv("SENTINEL_TRUST_PUBLIC_KEY", tr.public_key_hex)
    monkeypatch.setenv("SENTINEL_RULEPACK_JSON", json.dumps({
        "schema_version": "sentinel.rules/1", "version": "v2026.12-PROD",
        "stop_threshold": 0.55, "warn_threshold": 0.40, "pending_limit": 2,
        "signal_weights": {}, "status_tool_whitelist": [], "patterns": [],
    }))
    pack = issue_rulepack(tr)
    tok = issue_license(tr, "acme", "production", ["production_rules"], days=30)
    backend = load_backend("task", rulepack_envelope=pack, license_token=tok)
    assert isinstance(backend, ProductionBackend)
    assert backend.mode.startswith("production:")


def test_backend_fake_license_degrades():
    pack = issue_rulepack(TrustRoot(seed_hex="aa" * 32))
    assert isinstance(load_backend("task", rulepack_envelope=pack,
                                   license_token="fake.token"), ReferenceBackend)


# ---- 服务端判定：GuardEvent 往返 ----
def test_guard_event_roundtrip():
    events = MockProvider().trajectory("overserve")[:8]
    for e in events:
        assert GuardEvent.from_dict(e.to_dict()).to_dict() == e.to_dict()
