# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: MIT
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: 294b00d18dbadc30

"""拦截网关：预算硬停 + 语义完成判定 + 不可篡改审计。"""
from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from .audit import AuditChain
from .detector import CONTINUE, STOP, CompletionDetector, Verdict
from .providers import GuardEvent, Usage

_PRICE_PATH = Path(__file__).parent / "prices.json"
with _PRICE_PATH.open("r", encoding="utf-8") as _f:
    PRICES: Dict[str, Dict[str, float]] = json.load(_f)


class BudgetExceeded(Exception):
    """预算硬停异常，对应 402 风格拒绝。"""

    def __init__(self, spent: float, est: float, cap: float) -> None:
        super().__init__(f"spent {spent:.6f} + est {est:.6f} > cap {cap:.6f}")
        self.spent = spent
        self.est = est
        self.cap = cap


@dataclass
class GatewayResult:
    trace_id: str
    scenario: str
    events: List[Dict[str, Any]]
    verdict: Dict[str, Any]
    blocked_step: Optional[int]
    audit_chain: List[Dict[str, Any]]
    audit_verify: bool
    receipt: Dict[str, Any]
    receipt_verify: bool
    rejection: Optional[Dict[str, Any]]
    stats: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "trace_id": self.trace_id,
            "scenario": self.scenario,
            "events": self.events,
            "verdict": self.verdict,
            "blocked_step": self.blocked_step,
            "audit_chain": self.audit_chain,
            "audit_verify": self.audit_verify,
            "receipt": self.receipt,
            "receipt_verify": self.receipt_verify,
            "rejection": self.rejection,
            "stats": self.stats,
        }


class Gateway:
    """reserve(est) -> commit(actual) / refund；同时串联 detector 与 audit。"""

    def __init__(
        self,
        cap_usd: float = 5.0,
        model: str = "gpt-4o",
        secret_key: str = "sentinel-demo-hmac-key-v1",
        task_text: str = "",
        backend: Any = None,
        license_token: str = "",
    ) -> None:
        self.cap = float(cap_usd)
        self.model = model
        self.secret_key = secret_key
        self.task_text = task_text
        self.spent = 0.0
        # 可插拔判定后端：缺省走 ReferenceBackend（公开算法+演示阈值）；
        # 生产环境传 license_token/backend 激活 ProductionBackend。
        self._backend = backend
        self._license_token = license_token

        if model not in PRICES:
            raise ValueError(f"价格表中没有模型 {model}")

    # ---------------------------- budget ---------------------------- #
    def cost(self, usage: Usage) -> float:
        price = PRICES[self.model]
        return (
            usage.input_tokens * price["input"] + usage.output_tokens * price["output"]
        ) / 1_000_000.0

    def reserve(self, est: float) -> None:
        if self.spent + est > self.cap + 1e-12:
            raise BudgetExceeded(self.spent, est, self.cap)

    def commit(self, actual: float) -> None:
        self.spent += actual

    def refund(self, amount: float) -> None:
        self.spent = max(0.0, self.spent - amount)

    # ------------------------------ run ------------------------------ #
    def run(self, events: List[GuardEvent], scenario: str = "") -> GatewayResult:
        # 与轨迹事件共用同一个 trace_id，便于审计检索
        trace_id = (
            events[0].trace_id
            if events and getattr(events[0], "trace_id", "")
            else "TRC-" + uuid.uuid4().hex[:12]
        )
        if self._backend is not None:
            detector = self._backend
        else:
            from .decision import load_backend

            detector = load_backend(self.task_text, license_token=self._license_token)
        chain = AuditChain(trace_id, self.secret_key)

        processed: List[Dict[str, Any]] = []
        verdict: Dict[str, Any] = Verdict(CONTINUE, 0.0, {}, "轨迹自然结束", "complete").to_dict()
        blocked_step: Optional[int] = None
        rejection: Optional[Dict[str, Any]] = None

        for e in events:
            est = self.cost(e.usage)

            # 1) 预算硬停（402 风格）
            try:
                self.reserve(est)
            except BudgetExceeded as ex:
                rejection = {
                    "status": 402,
                    "code": "BUDGET_CAP_EXCEEDED",
                    "message": "预算上限已触发，请求被拒绝",
                    "spent_usd": round(ex.spent, 6),
                    "estimated_usd": round(ex.est, 6),
                    "cap_usd": ex.cap,
                }
                verdict = Verdict(STOP, 1.0, {}, "预算硬停", "budget-exceeded").to_dict()
                blocked_step = e.step
                break

            # 2) 语义完成判定
            v = detector.observe(e)
            verdict = v.to_dict()

            # 3) 写审计链（事件本身）
            chain.append(e.to_dict())

            item = e.to_dict()
            item["verdict"] = verdict
            processed.append(item)

            # 4) 实际扣费（mock 中 actual == est）
            self.commit(est)

            # 5) 拦截
            if v.kind == STOP:
                blocked_step = e.step
                chain.append_verdict(verdict)
                break

        # 自然结束也要把判定上链
        if blocked_step is None:
            chain.append_verdict(verdict)

        decision = {
            "verdict": verdict,
            "blocked_step": blocked_step,
            "spent_usd": round(self.spent, 6),
            "rejection": rejection,
        }
        receipt = chain.receipt(decision)

        full_cost = sum(self.cost(e.usage) for e in events)
        used_events = events[: len(processed)]
        tokens = sum(e.usage.input_tokens + e.usage.output_tokens for e in used_events)
        amplification = (
            round(full_cost / self.spent, 2)
            if blocked_step is not None and self.spent > 0
            else 1.0
        )

        stats = {
            "steps": len(processed),
            "tokens": tokens,
            "cost_usd": round(self.spent, 6),
            "full_cost_usd": round(full_cost, 6),
            "saved_usd": round(max(0.0, full_cost - self.spent), 6),
            "amplification": amplification,
            "cap_usd": self.cap,
            "model": self.model,
        }

        return GatewayResult(
            trace_id=trace_id,
            scenario=scenario,
            events=processed,
            verdict=verdict,
            blocked_step=blocked_step,
            audit_chain=chain.to_list(),
            audit_verify=chain.verify(),
            receipt=receipt,
            receipt_verify=chain.verify_receipt(receipt),
            rejection=rejection,
            stats=stats,
        )


def run_scenario(
    scenario: str,
    cap_usd: float = 5.0,
    model: str = "gpt-4o",
    secret_key: str = "sentinel-demo-hmac-key-v1",
) -> GatewayResult:
    """便捷入口：构造 provider 轨迹并跑网关。"""
    from .providers import MockProvider

    provider = MockProvider()
    events = provider.trajectory(scenario)
    gateway = Gateway(
        cap_usd=cap_usd,
        model=model,
        secret_key=secret_key,
        task_text=provider.task_fingerprint_text(scenario),
    )
    return gateway.run(events, scenario=scenario)
