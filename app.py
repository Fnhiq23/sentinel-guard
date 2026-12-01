# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: MIT
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: fed64402841190ed

"""SENTINEL FastAPI 服务：完成判定 + 资源放大防护网关的演示控制台。"""
from __future__ import annotations

import asyncio
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List

from fastapi import Body, FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, StreamingResponse

from guard.audit import AuditChain
from guard.gateway import run_scenario

BASE_DIR = Path(__file__).resolve().parent
WEB_DIR = BASE_DIR / "web"

app = FastAPI(
    title="SENTINEL Guard",
    description="Agent 运行时完成判定 / 资源放大防护网关",
    version="0.4.0",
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


@app.get("/economy", include_in_schema=False)
@app.get("/economy.html", include_in_schema=False)
def economy_page() -> FileResponse:
    """经济体与知识产权可视化页面。"""
    return FileResponse(WEB_DIR / "economy.html", media_type="text/html; charset=utf-8")


@app.get("/subscribe", include_in_schema=False)
@app.get("/subscribe.html", include_in_schema=False)
def subscribe_page() -> FileResponse:
    """托管版订阅收银台（PayPal.me 预设金额 + 手动续费）。"""
    return FileResponse(WEB_DIR / "subscribe.html", media_type="text/html; charset=utf-8")


@app.get("/daily", include_in_schema=False)
def daily_page() -> FileResponse:
    """微信群传播专用的移动端日付落地页（首屏钩子 + 3 秒看懂 + 一键日付）。"""
    return FileResponse(WEB_DIR / "daily.html", media_type="text/html; charset=utf-8")


# 三个账户的规范化配置（服务端单一事实来源；前端页面与文档与之保持一致）
ACCOUNTS = {
    "github": "https://github.com/Fnhiq23/sentinel-guard",
    "paypal": "https://www.paypal.me/fnhiq23",
    "wechat_pay": "/assets/wechat-receive.png",
    "wechat_manifest": "/api/pay/manifest",
    "email": "80306495@qq.com",
    "paypal_note": "订阅制采用 PayPal.me 预设金额 + 邮件开通 + 到期提醒续费（手动续费）；大陆个人账户不支持自动扣款",
    "wechat_note": "国内用户推荐微信扫码（人民币定价）；收款码由服务端签名清单固定 SHA256 指纹并记入透明日志，可验真伪，防仿站换码",
}


# 订阅计划（服务端单一事实来源；订阅页 JS 与之一致）
SUBSCRIPTION_PLANS = {
    "growth": {
        "name": "Growth", "daily_usd": 3.99, "monthly_usd": 99, "yearly_usd": 990,
        "daily_cny": 29, "monthly_cny": 720, "yearly_cny": 7200,
        "daily_note": "24h 体验票：一次性付款试用一天，满意后升级月付可抵扣票款",
        "paypal_daily": "https://www.paypal.me/fnhiq23/3.99USD",
        "paypal_monthly": "https://www.paypal.me/fnhiq23/99USD",
        "paypal_yearly": "https://www.paypal.me/fnhiq23/990USD",
    },
    "production": {
        "name": "Production", "daily_usd": 19.99, "monthly_usd": 499, "yearly_usd": 4990,
        "daily_cny": 149, "monthly_cny": 3590, "yearly_cny": 35900,
        "daily_note": "24h 体验票：一次性付款试用一天，满意后升级月付可抵扣票款",
        "paypal_daily": "https://www.paypal.me/fnhiq23/19.99USD",
        "paypal_monthly": "https://www.paypal.me/fnhiq23/499USD",
        "paypal_yearly": "https://www.paypal.me/fnhiq23/4990USD",
    },
}


@app.get("/api/subscribe/config")
def subscribe_config() -> Dict[str, Any]:
    """暴露订阅计划配置，供订阅页与集成方读取。"""
    return {
        "plans": SUBSCRIPTION_PLANS,
        "mode": "manual-renewal",
        "renewal_note": "大陆 PayPal 个人账户不支持自动续费；按月/年付款链接 + 到期邮件提醒续费",
        "activation": "付款后发邮件至 80306495@qq.com 确认到账并开通",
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
        "version": "0.4.0",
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


# --------------------------------------------------------------------------- #
# 经济体 / 知识产权 API（合规：仅内部记账与法币分账计算，无代币/转账/募资）
# --------------------------------------------------------------------------- #
@app.get("/api/economy/config")
def economy_config() -> Dict[str, Any]:
    """经济体公开配置：分配比例、积分权重、阈值——规则先公开后执行。"""
    from economy import (
        DIMENSION_WEIGHT,
        PAYOUT_THRESHOLD_CENTS,
        POINTS_TABLE,
        SPLIT_LABELS,
        SPLIT_POLICY,
        TIER_MULTIPLIER,
    )

    return {
        "splits": {SPLIT_LABELS.get(k, k): v for k, v in SPLIT_POLICY.items()},
        "dimension_weights": DIMENSION_WEIGHT,
        "anti_ai_tiers": TIER_MULTIPLIER,
        "points_table": POINTS_TABLE,
        "payout_threshold_usd": PAYOUT_THRESHOLD_CENTS / 100,
        "currency": "USD (cents)",
        "compliance": "内部记账 + 法币分账；积分不可交易/不可提现；无代币/ICO/募资",
    }


@app.get("/api/economy/simulate")
def economy_simulate(
    gross_usd: float = Query(4000.0, gt=0),
    refunds_usd: float = Query(0.0, ge=0),
) -> Dict[str, Any]:
    """用示例贡献者账本模拟一次季度分账，展示整数分账与整数精确性。"""
    from economy import Contribution, ContributionLedger, RevenuePool, allocate

    ledger = ContributionLedger()
    samples = [
        ("alice", "rfc", "technical", 100, "完成判定 RFC，经社区采纳"),
        ("alice", "security_critical", "technical", 200, "真实误报修复，含复现"),
        ("bob", "adapter", "ecosystem", 80, "CrewAI adapter，经真机验证"),
        ("carol", "research", "durability", 60, "OverServe 复现基准报告"),
        ("dave", "docs", "community", 10, "入门文档"),
    ]
    for i, (who, kind, dim, pts, desc) in enumerate(samples):
        ledger.append(Contribution(
            id=f"SIM-{i+1}", contributor=who, kind=kind, dimension=dim,
            base_points=pts, description=desc, evidence_url="", ts=1700000000.0 + i,
            signed_off=True,
        ))
    pool = RevenuePool(
        quarter="2026-Q4-demo",
        gross_usd_cents=int(round(gross_usd * 100)),
        refunds_usd_cents=int(round(refunds_usd * 100)),
    )
    allocation = allocate(pool, ledger)
    return {
        "quarter": allocation.quarter,
        "gross_usd": gross_usd,
        "net_cents": allocation.net_cents,
        "splits": allocation.splits,
        "contributor_payouts": allocation.contributor_payouts,
        "deferred": allocation.deferred,
        "rounding_residual": allocation.rounding_residual,
        "ledger_verify": ledger.verify(),
        "ledger_head": ledger.head,
        "report": allocation.to_report_markdown(),
        "note": "演示数据；分配为意向模型，非合同承诺；以法币结算，依法纳税。",
    }


@app.get("/api/ip/watermark")
def ip_watermark() -> Dict[str, Any]:
    """返回全仓库水印优先权证明摘要（MANIFEST.json 的 merkle root）。"""
    manifest_path = BASE_DIR / "MANIFEST.json"
    if not manifest_path.exists():
        return {"available": False, "message": "MANIFEST.json 尚未生成"}
    try:
        with manifest_path.open("r", encoding="utf-8") as fh:
            m = json.load(fh)
        return {
            "available": True,
            "tool": m.get("tool"),
            "version": m.get("version"),
            "protocol": m.get("protocol"),
            "generated_at": m.get("generated_at"),
            "merkle_root": m.get("merkle_root"),
            "file_count": m.get("file_count"),
        }
    except Exception as exc:  # noqa: BLE001
        return {"available": False, "message": f"读取失败：{exc}"}


# --------------------------------------------------------------------------- #
# 信任根 / 服务端护城河（专有核心；客户端拿不到私钥，只能验真）
# --------------------------------------------------------------------------- #
_TRUST_CACHE: Dict[str, Any] = {}


def _server_trust() -> Any:
    """服务端信任根（单例）。生产私钥走环境变量，缺省降级为 demo（签名带 DEMO 前缀）。"""
    if "trust" not in _TRUST_CACHE:
        from guard.trust import TrustRoot

        _TRUST_CACHE["trust"] = TrustRoot()
    return _TRUST_CACHE["trust"]


def _transparency_log() -> Any:
    """服务端透明日志（单例）：所有官方凭证签发都入账本，可公开审计。"""
    if "log" not in _TRUST_CACHE:
        from guard.transparency import TransparencyLog

        _TRUST_CACHE["log"] = TransparencyLog(_server_trust())
    return _TRUST_CACHE["log"]


@app.get("/api/trust/public-key")
def trust_public_key() -> Dict[str, Any]:
    """公开验真公钥：任何人可下载，用于校验官方凭证，但无法伪造。"""
    tr = _server_trust()
    return {
        "public_key": tr.public_key_hex,
        "algorithm": "Ed25519",
        "mode": "production" if tr.is_production else "demo",
        "note": "公钥可公开；私钥仅在服务端，不随代码分发。demo 模式签名会被公开验真端拒绝。",
    }


@app.get("/api/rules/current")
def rules_current() -> Dict[str, Any]:
    """服务端下发的签名规则包——开源算法缺的"那条腿"。

    开源 detector 自带演示阈值；生产精度的权重/白名单/模式库只在这里、
    且经 Ed25519 签名。克隆者复制仓库拿不到这些，也签不出合法更新。
    """
    from guard.rules import issue_rulepack

    envelope = issue_rulepack(_server_trust())
    # 每次签发都写入透明日志（append-only 官方账本）
    _transparency_log().append("rulepack", {
        "version": envelope["pack"].get("version"),
        "signature": envelope["signature"],
    })
    return envelope


@app.get("/api/trust/verify")
def trust_verify(token: str = "") -> Dict[str, Any]:
    """公开验真端点：给定 merkle root 与签名，判断是否官方签发。"""
    from guard.trust import verify_seal

    if not token:
        return {"valid": False, "reason": "缺少 token（base64url 编码的 seal JSON）"}
    import base64
    import json as _json

    try:
        raw = base64.urlsafe_b64decode(token + "=" * (-len(token) % 4))
        seal = _json.loads(raw)
    except Exception:  # noqa: BLE001
        return {"valid": False, "reason": "token 解析失败"}
    ok = verify_seal(seal)
    return {
        "valid": ok,
        "root": seal.get("root"),
        "mode": seal.get("mode"),
        "reason": "官方签名有效" if ok else "签名无效或为 demo/被篡改",
    }


@app.get("/api/ip/seal")
def ip_seal() -> Dict[str, Any]:
    """把当前 merkle root 封装成 Ed25519 签名凭证（可对外验真）。"""
    from guard.trust import seal_merkle_root

    manifest_path = BASE_DIR / "MANIFEST.json"
    if not manifest_path.exists():
        return {"available": False, "message": "MANIFEST.json 尚未生成"}
    with manifest_path.open("r", encoding="utf-8") as fh:
        m = json.load(fh)
    root = m.get("merkle_root")
    if not root:
        return {"available": False, "message": "merkle_root 缺失"}
    seal = seal_merkle_root(root, _server_trust())
    return {
        "available": True,
        "seal": seal,
        "verify_url": "/api/trust/verify",
        "note": "签名凭证证明该 root 由信任根签发；配合外部时间戳锚定构成优先权证据链。",
    }


# --------------------------------------------------------------------------- #
# 深度融合：能力分层 / License 门控 / 服务端判定（专有护城河）
# --------------------------------------------------------------------------- #
@app.get("/api/capabilities")
def capabilities() -> Dict[str, Any]:
    """公开的能力分层矩阵：开源参考版 vs 托管生产版。

    这是"导购闭环"——让使用者清楚看到免费层能做什么、升级点在哪，
    边界公开写死（避免 open-core 的"诱饵"指责）。
    """
    from guard.rules import is_production_rules
    from guard.license import FEATURES

    return {
        "open_source": {
            "algorithm": "complete (simhash/jaccard/8-signal weighted scoring)",
            "decision_data": "demo baseline only (stop=0.65, pending_limit=3)",
            "backend": "ReferenceBackend (pure Python, offline)",
            "cts": "CTS v0.1 collection + local provisional verdict",
            "watermark": "SPDX + merkle (tools/watermark.py)",
            "license_url": "LICENSE (MIT)",
        },
        "hosted": {
            "decision_data": "production ruleset, continuously updated, Ed25519-signed",
            "backend": "ProductionBackend (license-gated, signed rulepack injected)",
            "trust": "Ed25519 signing key server-side only; public verification",
            "cts": "CTS v0.2 verified verdicts via /api/cts/decide",
            "audit": "hosted audit chain + compliance attestation",
            "features": list(FEATURES),
        },
        "server_state": {
            "production_rules_loaded": is_production_rules(),
            "trust_mode": "production" if _server_trust().is_production else "demo",
        },
        "upgrade": "/subscribe",
        "note": "决策数据（阈值/权重/白名单/模式库）只在服务端运行时持有，不随开源仓库分发；fork 只能得到演示基线。",
    }


@app.get("/api/license/verify")
def license_verify(token: str = "") -> Dict[str, Any]:
    """公开许可证验真：给定 token 判断是否官方签发、功能位与有效期。"""
    from guard.license import verify_license, features_of

    if not token:
        return {"valid": False, "reason": "缺少 token"}
    ok, payload, reason = verify_license(token, require_production=True)
    return {
        "valid": ok,
        "reason": reason,
        "features": sorted(features_of(payload)) if ok else [],
        "tier": payload.get("tier") if ok else None,
        "expires_at": payload.get("exp") if ok else None,
    }


@app.post("/api/cts/decide", include_in_schema=False)
async def cts_decide(events: list = Body(default_factory=list)) -> Dict[str, Any]:
    """CTS v0.2 服务端判定：接收采集事件序列，服务端持有判定状态与生产规则。

    这是"无状态客户端 + 有状态服务端"的核心：fork 的客户端能采集，
    但判定状态机（history/streak/signatures）与生产决策数据留在这里。
    返回带 Ed25519 签名的 verdict_ref，客户端可验真但无法伪造。
    """
    from guard.decision import load_backend
    from guard.providers import GuardEvent

    try:
        parsed = [GuardEvent.from_dict(e) for e in events]
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=f"事件解析失败: {exc}")

    backend = load_backend("", license_token="")
    verdicts = [backend.observe(e).to_dict() for e in parsed]
    final = verdicts[-1] if verdicts else {"kind": "CONTINUE", "score": 0.0}

    tr = _server_trust()
    signed = {"kind": "sentinel.verdict", "v": 1, "verdict": final, "steps": len(parsed)}
    sig = tr.sign_json(signed)
    # 判定签发也写入透明日志——第三方可用 /api/log/prove 验证该 verdict 确为官方签发
    log_entry = _transparency_log().append("verdict", {"signature": sig, "steps": len(parsed)})
    return {
        "verdict": final,
        "backend_mode": backend.mode,
        "verdict_ref": {
            "payload": signed,
            "signature": sig,
            "public_key": tr.public_key_hex,
            "mode": "production" if tr.is_production else "demo",
            "log_index": log_entry["seq"],
        },
        "note": "正式可验真凭证（非 demo 签名）仅在托管生产环境签发；签发记录见透明日志。",
    }


# --------------------------------------------------------------------------- #
# 透明日志：公开可审计的签发账本（Sigstore/CT 思想）
# --------------------------------------------------------------------------- #
@app.get("/api/log/checkpoint")
def log_checkpoint() -> Dict[str, Any]:
    """最新签名 checkpoint（STH）：size + root + prev_sig 链 + Ed25519 签名。

    客户端保存信任的 checkpoint，用 /api/log/prove 验证凭证 inclusion，
    用链验证确认后续 checkpoint 是纯追加——克隆者无法伪造这条链。
    """
    return _transparency_log().checkpoint()


@app.get("/api/log/prove")
def log_prove(kind: str = "", signature: str = "") -> Dict[str, Any]:
    """凭证的 Merkle 包含证明：给定签发类型与签名，返回它在官方日志中的位置与路径。

    伪造凭证（fork 自签）不在日志中 → found=False。
    """
    credential = {"version": kind, "signature": signature}
    proof = _transparency_log().prove(credential)
    if proof:
        return {"found": True, "proof": proof, "checkpoint": _transparency_log().checkpoint()}
    return {"found": False, "reason": "该凭证不在官方透明日志中（可能由未授权方签发）"}


@app.get("/api/log/consistency")
def log_consistency(from_size: int = Query(0, ge=0)) -> Dict[str, Any]:
    """一致性证明：验证 from_size 的日志是新日志的纯前缀（防分叉/回滚）。"""
    result = _transparency_log().consistency(from_size)
    if result is None:
        return {"valid": False, "reason": "from_size 超出日志范围"}
    return result


@app.get("/api/log/entries")
def log_entries(since: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=1000)) -> Dict[str, Any]:
    """公开审计端点：任何人可镜像/监视所有签发记录。"""
    log = _transparency_log()
    with log._lock:
        entries = [e for e in log._entries if e["seq"] >= since][:limit]
    return {"entries": entries, "total": len(log._entries), "checkpoint": log.checkpoint()}


# --------------------------------------------------------------------------- #
# CTS Schema Registry：签名清单 + 版本协商（fork schema 无法互操作）
# --------------------------------------------------------------------------- #
@app.get("/api/cts/schema/registry")
def cts_schema_registry() -> Dict[str, Any]:
    """官方 CTS schema registry：版本列表 + 签名清单。

    第三方按此 schema 生成 adapter 代码；fork 的 schema digest 对不上官方签名，
    其判定请求会被服务端拒绝——这是协议层护城河。
    """
    from cts.schema.registry import load_registry

    return load_registry()


@app.get("/api/cts/schema/negotiate")
def cts_schema_negotiate(version: str = "") -> Dict[str, Any]:
    """版本协商：客户端声明 cts_version，返回官方是否支持。"""
    from cts.schema.registry import load_registry, negotiate_version

    reg = load_registry()
    accepted = negotiate_version(version, reg) if version else None
    return {
        "requested": version,
        "accepted": accepted,
        "supported": reg.get("supported", []),
        "reason": "ok" if accepted else "版本不在官方支持列表（fork 协议将无法互操作）",
    }


# --------------------------------------------------------------------------- #
# 支付信任锚点：静态收款码 + 签名清单 + 透明日志（实名收款不可被 clone 冒充）
# --------------------------------------------------------------------------- #
@app.get("/assets/wechat-receive.png", include_in_schema=False)
def wechat_receive_asset() -> FileResponse:
    """微信收款码图片（已裁剪，去昵称/头像）。清单中的 SHA256 固定其内容。"""
    from guard.payment import WECHAT_ASSET

    if not WECHAT_ASSET.exists():
        raise HTTPException(status_code=404, detail="收款码资源缺失")
    return FileResponse(WECHAT_ASSET, media_type="image/png")


@app.get("/api/pay/manifest")
def pay_manifest() -> Dict[str, Any]:
    """服务端签名的支付清单：固定收款码指纹/价格/开通方式，签发记入透明日志。

    克隆者可复制页面与图片，但无法用官方私钥签发清单——客户核对清单签名
    与图片 SHA256 即可识别换码仿站。当前无私钥时为 demo 签名（验真端拒绝）。
    """
    from guard.payment import build_payment_manifest, check_asset_integrity

    m = build_payment_manifest(_server_trust(), SUBSCRIPTION_PLANS)
    # 签发即入透明日志（append-only 账本固定签发历史）
    _transparency_log().append("payment_manifest", {
        "asset_sha256": m["payload"]["channels"]["wechat"]["asset_sha256"],
        "mode": m["mode"],
        "ts": m["payload"]["ts"],
    })
    m["asset_integrity_ok"] = check_asset_integrity(m)
    m["log_checkpoint"] = _transparency_log().checkpoint()["payload"]
    m["verify_endpoint"] = "/api/pay/verify"
    return m


@app.get("/api/pay/verify")
def pay_verify() -> Dict[str, Any]:
    """支付清单验真：返回官方公钥与当前图片指纹，供客户端核对现场清单。"""
    from guard.payment import asset_sha256

    tr = _server_trust()
    return {
        "public_key": tr.public_key_hex,
        "algorithm": "Ed25519",
        "asset_sha256": asset_sha256(),
        "mode": "production" if tr.is_production else "demo",
        "note": "客户端用 public_key 验清单签名、用 asset_sha256 验收款码图片；demo 模式签名会被拒绝。",
    }
