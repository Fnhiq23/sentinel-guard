# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: MIT
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: dd413c8380584b19

"""告警输出：Webhook 通知器。

仅使用标准库 urllib 发 POST JSON，不引入第三方依赖。
无 URL 或 enabled=False 时完全离线，不发任何请求；transport 可注入以便测试。
"""
from __future__ import annotations

import json
import time
import urllib.request
from typing import Any, Callable, Dict, List, Optional

# transport 注入点：transport(url, payload) -> Any
Transport = Callable[[str, Dict[str, Any]], Any]


class WebhookNotifier:
    """把判定结果与预算拒绝广播到一组 webhook URL。"""

    def __init__(
        self,
        urls: Optional[Any] = None,
        enabled: bool = True,
        transport: Optional[Transport] = None,
        timeout: float = 2.0,
    ) -> None:
        # 允许直接传单个 URL 字符串，也允许传可迭代的 URL 列表
        if isinstance(urls, str):
            urls = [urls]
        self.urls: List[str] = list(urls or ())
        self.enabled = bool(enabled)
        self.transport: Transport = transport or self._default_transport
        self.timeout = float(timeout)
        # 记录投递异常，避免一条告警失败拖垮主流程
        self.errors: List[Dict[str, Any]] = []

    # ------------------------------ helpers ------------------------------ #
    def add_url(self, url: str) -> None:
        """注册一个额外的 webhook URL。"""
        self.urls.append(url)

    def _default_transport(self, url: str, payload: Dict[str, Any]) -> Any:
        """标准库实现：POST application/json。"""
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            return getattr(resp, "status", None)

    def _emit(self, payload: Dict[str, Any]) -> List[Any]:
        """离线短路；在线时逐个 URL 投递，返回各 transport 结果。"""
        if not self.enabled or not self.urls:
            return []
        results: List[Any] = []
        for url in self.urls:
            try:
                results.append(self.transport(url, payload))
            except Exception as ex:  # 告警失败不应影响网关主流程
                self.errors.append({"url": url, "error": str(ex)})
        return results

    @staticmethod
    def _verdict_fields(verdict: Any) -> tuple:
        """同时接受 Verdict 对象与 to_dict() 后的字典。"""
        if isinstance(verdict, dict):
            return (
                verdict.get("kind", ""),
                verdict.get("score", 0.0),
                verdict.get("reason", ""),
            )
        return (
            getattr(verdict, "kind", ""),
            getattr(verdict, "score", 0.0),
            getattr(verdict, "reason", ""),
        )

    # ------------------------------ public ------------------------------ #
    def notify_verdict(self, verdict: Any, trace_id: str) -> List[Any]:
        """广播一次完成判定；payload 含 trace_id / kind / score / reason / timestamp。"""
        kind, score, reason = self._verdict_fields(verdict)
        payload = {
            "trace_id": trace_id,
            "kind": kind,
            "score": round(float(score), 4),
            "reason": reason,
            "timestamp": time.time(),
        }
        return self._emit(payload)

    def notify_budget(self, rejection: Any, trace_id: str = "") -> List[Any]:
        """广播一次预算拒绝；预算硬停按 1.0 分处理。"""
        code = "BUDGET_EXCEEDED"
        reason = str(rejection)
        tid = trace_id
        if isinstance(rejection, dict):
            code = rejection.get("code", code)
            reason = rejection.get("message", reason)
            tid = tid or rejection.get("trace_id", "")
        payload = {
            "trace_id": tid,
            "kind": code,
            "score": 1.0,
            "reason": reason,
            "timestamp": time.time(),
        }
        return self._emit(payload)
