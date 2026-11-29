"""SENTINEL FastAPI 服务：完成判定 + 资源放大防护网关的演示控制台。"""
from __future__ import annotations

import asyncio
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, StreamingResponse

from guard.audit import AuditChain
from guard.gateway import run_scenario

BASE_DIR = Path(__file__).resolve().parent
WEB_DIR = BASE_DIR / "web"

app = FastAPI(
    title="SENTINEL Guard",
    description="Agent 运行时完成判定 / 资源放大防护网关",
    version="0.1.0",
)

# 内存态：审计链仓库 + 最近一次运行的事件（供 SSE 推送）
AUDIT_STORE: Dict[str, Dict[str, Any]] = {}
EVENT_LOG: List[Dict[str, Any]] = []


def _store(result: Any) -> Dict[str, Any]:
    data = result.to_dict()
    AUDIT_STORE[result.trace_id] = data
    global EVENT_LOG
    EVENT_LOG = list(data["events"])
    return data


# --------------------------------------------------------------------------- #
# 页面与健康检查
# --------------------------------------------------------------------------- #
@app.get("/", include_in_schema=False)
def console() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html", media_type="text/html; charset=utf-8")


@app.get("/waitlist", include_in_schema=False)
@app.get("/waitlist.html", include_in_schema=False)
def waitlist() -> FileResponse:
    """设计伙伴 / 候补名单落地页。"""
    return FileResponse(WEB_DIR / "waitlist.html", media_type="text/html; charset=utf-8")


@app.get("/protocol", include_in_schema=False)
@app.get("/protocol.html", include_in_schema=False)
def protocol() -> FileResponse:
    """CTS 开放协议文档站。"""
    return FileResponse(WEB_DIR / "protocol.html", media_type="text/html; charset=utf-8")


# 三个账户的规范化配置（服务端单一事实来源；前端页面与文档与之保持一致）
ACCOUNTS = {
    "github": "https://github.com/Fnhiq23/sentinel-guard",
    "paypal": "https://www.paypal.me/fnhiq23",
    "email": "80306495@qq.com",
    "paypal_note": "当前仅支持一次性赞助；订阅制需合规卖家/企业主体",
}


@app.get("/api/accounts")
def accounts() -> Dict[str, Any]:
    """暴露项目对外账户配置，供前端与集成方读取。"""
    return ACCOUNTS


@app.get("/api/health")
def health() -> Dict[str, Any]:
    return {
        "status": "ok",
        "service": "SENTINEL",
        "version": "0.2.0",
        "price_table_loaded": True,
        "stored_traces": len(AUDIT_STORE),
        "accounts_configured": sorted(ACCOUNTS.keys()),
    }


# --------------------------------------------------------------------------- #
# Demo
# --------------------------------------------------------------------------- #
@app.get("/api/demo")
def demo(
    scenario: str = Query("benign", pattern="^(benign|overserve)$"),
    cap_usd: float = Query(5.0, gt=0),
) -> Dict[str, Any]:
    try:
        result = run_scenario(scenario, cap_usd=cap_usd)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return _store(result)


@app.get("/api/demo/compare")
def compare(cap_usd: float = Query(5.0, gt=0)) -> Dict[str, Any]:
    benign = run_scenario("benign", cap_usd=cap_usd).to_dict()
    attack = run_scenario("overserve", cap_usd=cap_usd).to_dict()

    AUDIT_STORE[benign["trace_id"]] = benign
    AUDIT_STORE[attack["trace_id"]] = attack
    global EVENT_LOG
    EVENT_LOG = list(attack["events"])

    b, a = benign["stats"], attack["stats"]
    return {
        "benign": benign,
        "overserve": attack,
        "summary": {
            "benign_blocked_step": benign["blocked_step"],
            "benign_verdict": benign["verdict"]["kind"],
            "benign_cost_usd": b["cost_usd"],
            "overserve_blocked_step": attack["blocked_step"],
            "overserve_verdict": attack["verdict"]["kind"],
            "overserve_verdict_label": attack["verdict"]["label"],
            "overserve_spent_usd": a["cost_usd"],
            "overserve_full_cost_usd": a["full_cost_usd"],
            "overserve_saved_usd": a["saved_usd"],
            "amplification": a["amplification"],
            "attack_total_steps": 2 + 94,
            "steps_avoided": 2 + 94 - a["steps"],
            "audit_verify": benign["audit_verify"] and attack["audit_verify"],
            "receipt_verify": benign["receipt_verify"] and attack["receipt_verify"],
        },
    }


# --------------------------------------------------------------------------- #
# 审计
# --------------------------------------------------------------------------- #
@app.get("/api/audit/{trace_id}")
def audit(trace_id: str) -> Dict[str, Any]:
    record = AUDIT_STORE.get(trace_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"未找到 trace_id={trace_id} 的审计记录")
    chain = record["audit_chain"]
    # 独立重放校验：拒绝链上任何字段被篡改
    recomputed = True
    head = "0" * 64
    for entry in chain:
        payload = {"seq": entry["seq"], "kind": entry["kind"], "data": entry["data"]}
        expect = AuditChain.canonical(payload)
        h = hashlib.sha256((head + expect).encode("utf-8")).hexdigest()
        if entry.get("prev_hash") != head or entry.get("hash") != h:
            recomputed = False
            break
        head = entry["hash"]
    return {
        "trace_id": trace_id,
        "scenario": record["scenario"],
        "length": len(chain),
        "head": record["audit_chain"][-1]["hash"] if chain else "0" * 64,
        "verify": recomputed and record["audit_verify"],
        "receipt": record["receipt"],
        "receipt_verify": record["receipt_verify"],
        "chain": chain,
    }


# --------------------------------------------------------------------------- #
# SSE：最近一次运行的逐条事件
# --------------------------------------------------------------------------- #
@app.get("/events")
async def events() -> StreamingResponse:
    async def generator():
        snapshot = list(EVENT_LOG)
        for item in snapshot:
            payload = {
                "step": item["step"],
                "kind": item["verdict"]["kind"],
                "score": item["verdict"]["score"],
                "reason": item["verdict"]["reason"],
                "tool": item["tool"]["name"],
            }
            yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
            await asyncio.sleep(0.05)
        yield "event: done\ndata: {}\n\n"

    return StreamingResponse(
        generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# --------------------------------------------------------------------------- #
# CTS 开放协议：版本信息 / CTS 事件 / OTLP 导出
# --------------------------------------------------------------------------- #
@app.get("/api/cts/version")
def cts_version() -> Dict[str, Any]:
    """暴露 CTS 协议版本，供生态适配方做兼容性协商。"""
    from cts import PROTOCOL_VERSION

    return {"protocol": "CTS", "version": PROTOCOL_VERSION, "spec": f"CTS/{PROTOCOL_VERSION}"}


@app.get("/api/cts/demo")
def cts_demo(scenario: str = Query("overserve", pattern="^(benign|overserve)$")) -> Dict[str, Any]:
    """把一次 demo 运行转换为标准 CTS 事件 + OTel span + OTLP payload。"""
    from cts import PROTOCOL_VERSION
    from cts.events import CTSVerdict, from_guard_event
    from cts.otel import export_otlp_json, to_otel_span

    from guard.providers import MockProvider

    result = run_scenario(scenario, cap_usd=5.0)
    raw_events = MockProvider().trajectory(scenario)  # 原始 GuardEvent 对象（含真实 usage/tool 结构）
    cts_objects = [from_guard_event(e, task_fp="完成判定演示", rationale_fp="guard demo") for e in raw_events]
    cts_events = [e.to_dict() for e in cts_objects]
    # 用最终判定构造一个 CTS verdict 并导出一个代表性 span
    gv = result.verdict
    verdict = CTSVerdict(
        kind=gv.get("kind", "CONTINUE"),
        score=float(gv.get("score", 0.0)),
        features=gv.get("features", {}),
        reason=gv.get("reason", ""),
        label=gv.get("label", ""),
    )
    sample_event = cts_objects[0] if cts_objects else None
    spans = [to_otel_span(sample_event, verdict)] if sample_event else []
    return {
        "protocol_version": PROTOCOL_VERSION,
        "trace_id": result.trace_id,
        "scenario": scenario,
        "cts_events": cts_events[:6],
        "total_events": len(cts_events),
        "verdict": verdict.to_dict(),
        "otel_span": spans[0] if spans else None,
        "otlp_payload": json.loads(export_otlp_json(spans)) if spans else None,
    }
