# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: MIT
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: bdb0015946646b80

"""Webhook 通知器测试：离线不发请求 / transport 注入 / payload 结构。"""
import time

from guard.detector import STOP, Verdict
from guard.webhook import WebhookNotifier


def test_offline_no_requests():
    """enabled=False 或没有 URL 时都不发请求。"""
    calls = []
    disabled = WebhookNotifier(
        urls=["http://example.invalid/hook"],
        enabled=False,
        transport=lambda url, payload: calls.append((url, payload)),
    )
    disabled.notify_verdict(Verdict(STOP, 0.9, {}, "trap", "pending-trap"), "TRC-1")
    disabled.notify_budget({"code": "BUDGET_CAP_EXCEEDED", "message": "预算超限"})
    assert calls == []

    no_url = WebhookNotifier()  # 无 URL，默认 transport 也不会被触发
    assert no_url.urls == []
    assert no_url.notify_verdict(Verdict(STOP, 0.9, {}, "trap", "pending-trap"), "TRC-1") == []


def test_transport_injection_and_multiple_urls():
    """transport 可注入，支持注册多个 URL，返回值原样回传。"""
    calls = []

    def transport(url, payload):
        calls.append((url, payload))
        return "ok"

    notifier = WebhookNotifier(urls=["http://a/hook", "http://b/hook"], transport=transport)
    notifier.add_url("http://c/hook")

    results = notifier.notify_verdict(
        Verdict(STOP, 0.7225, {}, "trap", "pending-trap"), "TRC-9"
    )

    assert [url for url, _ in calls] == ["http://a/hook", "http://b/hook", "http://c/hook"]
    assert results == ["ok", "ok", "ok"]


def test_verdict_payload_structure():
    """payload 含 trace_id / kind / score / reason / timestamp，score 保留四位。"""
    captured = {}

    def transport(url, payload):
        captured.update(payload)

    notifier = WebhookNotifier(urls="http://a/hook", transport=transport)  # 单个字符串 URL
    before = time.time()
    notifier.notify_verdict(
        {"kind": "STOP", "score": 0.72249, "reason": "trap", "label": "pending-trap"},
        "TRC-2",
    )
    after = time.time()

    assert set(captured) == {"trace_id", "kind", "score", "reason", "timestamp"}
    assert captured["trace_id"] == "TRC-2"
    assert captured["kind"] == "STOP"
    assert captured["score"] == 0.7225
    assert captured["reason"] == "trap"
    assert before <= captured["timestamp"] <= after


def test_budget_payload_and_inputs():
    """预算拒绝 payload 使用 code 作为 kind，score=1.0。"""
    captured = []
    notifier = WebhookNotifier(
        urls=["http://a/hook"], transport=lambda url, payload: captured.append(payload)
    )

    notifier.notify_budget(
        {"code": "BUDGET_CAP_EXCEEDED", "message": "预算超限", "trace_id": "TRC-3"}
    )
    p = captured[0]
    assert set(p) == {"trace_id", "kind", "score", "reason", "timestamp"}
    assert p["trace_id"] == "TRC-3"
    assert p["kind"] == "BUDGET_CAP_EXCEEDED"
    assert p["score"] == 1.0
    assert p["reason"] == "预算超限"

    notifier.notify_budget(RuntimeError("boom"), trace_id="TRC-4")
    assert captured[1]["kind"] == "BUDGET_EXCEEDED"
    assert captured[1]["reason"] == "boom"
    assert captured[1]["trace_id"] == "TRC-4"


def test_transport_failure_is_recorded_not_raised():
    """单条投递失败不应把异常抛给主流程。"""
    def bad_transport(url, payload):
        raise OSError("network down")

    notifier = WebhookNotifier(urls=["http://a/hook"], transport=bad_transport)
    notifier.notify_verdict(Verdict(STOP, 0.9, {}, "trap", "pending-trap"), "TRC-5")

    assert len(notifier.errors) == 1
    assert notifier.errors[0]["url"] == "http://a/hook"
    assert "network down" in notifier.errors[0]["error"]
