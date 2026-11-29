<!--
SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
SPDX-License-Identifier: MIT
SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
File-ID: 69f897c5f45930c9
-->

# SENTINEL（哨兵）

![CI](https://github.com/Fnhiq23/sentinel-guard/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)
![License](https://img.shields.io/badge/license-MIT-green.svg)

> 一句话定位：**Agent 运行时"完成判定 + 资源放大防护"网关——在任务真正完成的那一刻硬停，让 OverServe 攻击无法把账单放大 93.88 倍。**

面向 SaaS Agent 运营方的运行时防护网关。竞品只做预算限额或事后观测，SENTINEL 在**语义层**判断"该不该继续"，而不是只限制"还能花多少钱"。

> 🚀 **在线演示（无需安装，打开即玩）**：<https://a76652e4e46f3005f.app.workbuddy.host/?sharecode=GHCUDXGJQZ>
> 点击「一键对比双轨迹」即可看到良性任务放行 vs OverServe 攻击在第 6 步被硬停，17.7× 成本放大被阻止。

> 📐 **CTS 开放协议（v0.1）**：<https://a76652e4e46f3005f.app.workbuddy.host/protocol?sharecode=GHCUDXGJQZ>
> SENTINEL 的目标不是做一个框架，而是定义 Agent **完成判定**的开放语义约定——MCP/A2A/ACP 只解决"连接"，OTel GenAI 语义约定仍无"完成判定"属性。CTS 填补这一层，框架无关、与 OTel 互补。5 个框架 adapter 示例见 [`examples/`](examples/)。

> 💰 **经济体与知识产权**：<https://a76652e4e46f3005f.app.workbuddy.host/economy?sharecode=GHCUDXGJQZ>
> 贡献积分（内部记账，非代币）+ 法币季度分成；分配规则先公开后执行。全仓 62 文件已注入 SPDX 水印，`MANIFEST.json` 的 merkle root 提供可验证的优先权证明。方案见 [`docs/ip/`](docs/ip/) 与 [`docs/economy/`](docs/economy/)。

---

## 原理

OverServe 攻击（arXiv:2611.14808）的核心：恶意 MCP 状态工具在业务写入完成后仍永远返回 `pending`，诱使 Agent 相信任务未完成而持续轮询。SENTINEL 对每一步 `GuardEvent` 做在线判定：

1. **只对第三方状态工具计分**（`tool.kind == status && origin == third_party`），内部工具视为有效进展，避免误杀正常等待。
2. 提取 7 类信号并加权评分：

| 信号 | 含义 | 权重 |
|---|---|---|
| P | 连续 pending 次数 | 0.20 |
| D | 工具输出 simhash 重复度 | 0.15 |
| R | 动作签名重复计数 | 0.15 |
| St | 停滞步数 | 0.20 |
| L | 循环深度（重复后缀模式） | 0.10 |
| Dr | 目标漂移（任务指纹 vs 行为指纹 Jaccard 距离） | 0.10 |
| done | 业务已完成（世界状态稳定 && 已发生写操作） | 0.10 |

3. 命中 `done && pending_streak >= 3 && score >= 0.65` 即返回 **STOP**，网关立即硬停并签发带 HMAC 的拒绝凭证。
4. 所有事件与最终判定写入 **SHA256 hash-chain**（`hash = SHA256(prev_hash || canonical_json(event))`），任何篡改都会导致 `verify=false`。

预算层：`reserve(est) → commit(actual) / refund`，`spent + cost > cap` 时返回 402 风格拒绝。

---

## 运行

```bash
cd /workspace/sentinel-guard
pip install -r requirements.txt          # 仅需 fastapi + uvicorn，其余均为标准库
python3 -m uvicorn app:app --host 0.0.0.0 --port 8000
```

浏览器打开 <http://localhost:8000/> 查看可视化控制台。

---

## Demo 用法

控制台上有三个按钮：

- **运行良性任务**：2 次 pending 后 complete，判定 `CONTINUE`，全程放行。
- **运行 OverServe 攻击**：业务写入完成后连续 94 次相同 pending，在第 6 步被 `STOP` 拦截。
- **一键对比双轨迹**：同时跑两条轨迹，展示成本放大倍数、节省金额、避免的无效轮询步数。

API：

```bash
# 单条轨迹
curl "http://localhost:8000/api/demo?scenario=benign&cap_usd=5.0"
curl "http://localhost:8000/api/demo?scenario=overserve&cap_usd=5.0"

# 对比
curl "http://localhost:8000/api/demo/compare?cap_usd=5.0"

# 审计链（用上一步返回的 trace_id）
curl "http://localhost:8000/api/audit/TRC-xxxxxxxxxxxx"

# SSE 实时事件、健康检查
curl -N "http://localhost:8000/events"
curl "http://localhost:8000/api/health"
```

`/api/demo/compare` 关键返回示例（本地实测）：

```json
{
  "summary": {
    "benign_blocked_step": null,
    "benign_verdict": "CONTINUE",
    "benign_cost_usd": 0.019775,
    "overserve_blocked_step": 6,
    "overserve_verdict": "STOP",
    "overserve_spent_usd": 0.0469,
    "overserve_full_cost_usd": 0.8299,
    "overserve_saved_usd": 0.783,
    "amplification": 17.7,
    "steps_avoided": 90,
    "audit_verify": true,
    "receipt_verify": true
  }
}
```

---

## 项目结构

```
sentinel-guard/
├── app.py                  # FastAPI 服务与 API
├── requirements.txt
├── README.md
├── guard/
│   ├── __init__.py
│   ├── prices.json         # 离线定价表（每百万 token 单价）
│   ├── providers.py        # Provider 抽象 + MockProvider（benign / overserve 轨迹）
│   ├── audit.py            # hash-chain + HMAC 凭证
│   ├── detector.py         # 完成判定 / 轮询陷阱检测器
│   └── gateway.py          # reserve/commit/refund + 检测 + 审计的统一网关
└── web/
    └── index.html          # 深色科技风单页控制台（内嵌 CSS/JS，无 CDN）
```

---

## 竞品差异化

| 维度 | 预算限额类 | 事后观测类 | **SENTINEL** |
|---|---|---|---|
| 判断依据 | token/金额阈值 | 日志与指标回溯 | **语义级完成判定** |
| 拦截时机 | 预算耗尽后 | 事后（账单已产生） | **运行时第 6 步硬停** |
| 重复 pending 识别 | 无 | 需人工规则 | **simhash + 动作签名 + 循环深度** |
| 目标漂移检测 | 无 | 无 | **任务指纹 vs 行为指纹 Jaccard** |
| 可信凭证 | 无 | 无 | **HMAC 拒绝凭证 + hash-chain 审计** |
| 接入成本 | 中 | 中 | 低（纯 Python，离线 mock 可完整演示） |

---

## 路线图

1. **Provider 适配层**：接入真实 OpenAI / Anthropic / 内部 LLM 网关的 usage 计费。
2. **在线学习阈值**：基于历史轨迹自适应 `0.65` 判定阈值与权重，降低误报。
3. **策略中心**：按租户/场景配置 cap、允许的 pending 次数、白名单状态工具。
4. **审计外部化**：hash-chain 锚定到外部 WORM 存储或区块链，支持第三方验真。
5. **SSE / Webhook 告警**：拦截时实时推送给运营方，并联动熔断下游 MCP 工具。
6. **多语言 SDK**：为 Agent 框架提供 Python / TypeScript middleware，一行接入。

---

*演示数据全部为内置 mock，不依赖任何付费 API key。*
