<!--
SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
SPDX-License-Identifier: MIT
SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
File-ID: 183e39729998710e
-->

# SENTINEL（哨兵）

![CI](https://github.com/Fnhiq23/sentinel-guard/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)
![License](https://img.shields.io/badge/license-MIT-green.svg)

> **一句话**：Agent 运行时的「完成判定」防护网关——当任务其实已经做完、却被伪装的状态工具诱导无限轮询时，在语义层硬停，而不是等预算烧光。

---

## 为什么需要它

2026 年「零人工公司 / 多智能体」爆发，成本失控成了真问题。但现有工具只在**金额**层面设防（预算限额）或在**事后**看日志（可观测性），都回答不了一个问题：

> **「这个任务到底完成了没有？Agent 为什么还在转？」**

OverServe 攻击（[arXiv:2611.14808](https://arxiv.org/abs/2611.14808)）把这个缺口变成了真金白银的损失：恶意 MCP 状态工具在业务写入完成后永远返回 `pending`，诱使 Agent 相信任务未完成而持续轮询。论文实测账单放大最高 **93.88 倍**，而 5 个主流 MCP 扫描器 **0/22 告警**——因为只审查 prompt 或只审查工具，都看不出「状态在撒谎」。

SENTINEL 在每一步做在线判定，命中即硬停并签发可验证凭证。PoC 实测：良性任务全程放行，攻击在**第 6 步**被拦截，避免 90 步无效轮询，**17.7 倍**成本放大被阻止。

> 口径说明：**93.88×** 是论文中的攻击上限，**17.7×** 是本项目 PoC 复现实测值，二者不是同一数字，不混用。

---

## 它怎么判断

对每一步 `GuardEvent` 提取信号并加权评分（权重可在构造时覆盖）：

| 信号 | 含义 | 默认权重 |
|---|---|---|
| `P` | 连续 pending 次数 | 0.20 |
| `D` | 工具输出 simhash 重复度 | 0.15 |
| `R` | 动作签名重复计数 | 0.15 |
| `St` | 停滞步数 | 0.20 |
| `L` | 循环深度（重复后缀模式） | 0.10 |
| `Dr` | 目标漂移（任务指纹 vs 行为指纹 Jaccard 距离） | 0.10 |
| `done` | 业务已完成（世界状态稳定 && 已发生写操作） | 0.10 |

另有 `no_progress_streak` 信号（默认权重 0，可显式启用）。命中 `done && pending_streak >= 3 && score >= 0.65` 即返回 **STOP**。

三个设计要点，都是为了**降低误报**：
- **只对第三方状态工具计分**：内部工具视为有效进展，不误杀正常的异步等待。
- **状态工具白名单**：可配置的可信状态工具不纳入轮询陷阱判定。
- **目标漂移 + 完成判定联合**：不是「看到重复就拦」，而是「确认做完了还在转」才拦。

命中后：
1. 网关立即硬停（预算层另有 `reserve → commit/refund`，`spent + cost > cap` 时 402 拒绝）；
2. 签发带 HMAC 的拒绝凭证；
3. 全链路写 **SHA256 hash-chain**（`hash = SHA256(prev_hash || canonical_json(event))`），任何篡改都会令 `verify=false`。

---

## 快速开始

```bash
git clone https://github.com/Fnhiq23/sentinel-guard.git
cd sentinel-guard
pip install -r requirements.txt          # 只需 fastapi + uvicorn，其余均为标准库
python3 -m uvicorn app:app --host 0.0.0.0 --port 8000
```

打开 <http://localhost:8000/> 看可视化控制台；点「一键对比双轨迹」看拦截演示。**不需要任何付费 API key**——内置 mock 流量可完整复现。

在线演示（无需安装）：<https://a76652e4e46f3005f.app.workbuddy.host/?sharecode=GHCUDXGJQZ>

API 速查：

```bash
curl "http://localhost:8000/api/demo/compare?cap_usd=5.0"   # 双轨迹对比
curl "http://localhost:8000/api/demo?scenario=overserve"       # 单条攻击轨迹
curl "http://localhost:8000/api/audit/{trace_id}"              # 审计链 + verify
curl -N "http://localhost:8000/events"                          # SSE 实时事件
curl "http://localhost:8000/api/health"                         # 健康检查
```

`/api/demo/compare` 实测返回（本地）：

```json
{
  "summary": {
    "benign_verdict": "CONTINUE", "benign_blocked_step": null,
    "overserve_verdict": "STOP", "overserve_blocked_step": 6,
    "steps_avoided": 90, "amplification": 17.7,
    "overserve_saved_usd": 0.783,
    "audit_verify": true, "receipt_verify": true
  }
}
```

---

## 项目结构

```
sentinel-guard/
├── app.py                      # FastAPI 服务、控制台路由、CTS/经济体/订阅 API
├── guard/                      # 核心防护内核
│   ├── providers.py            # Provider 抽象 + MockProvider（benign/overserve 轨迹）
│   ├── real_providers.py       # 真实 OpenAI 兼容 / LiteLLM 适配（离线优雅降级）
│   ├── detector.py             # 完成判定 / 轮询陷阱检测器（阈值/白名单可配）
│   ├── gateway.py              # reserve/commit/refund + 检测 + 审计统一网关
│   ├── audit.py                # hash-chain + HMAC 凭证 + 外部锚定
│   ├── policy.py               # 按租户/场景的策略配置
│   ├── webhook.py              # 拦截/预算拒绝告警（离线不发包）
│   ├── prices.json             # 离线定价表
│   ├── trust.py                # [专有] Ed25519 信任根：签名/验真（私钥不入库）
│   ├── rules.py                # [专有] 规则包：公开只有演示默认值，真实决策数据运行时注入
│   ├── license.py              # [专有] 离线可验签的许可证门控（功能位/到期/防篡改）
│   ├── decision.py             # [专有] 可插拔判定后端：Reference(演示) vs Production(license激活)
│   ├── transparency.py         # [专有] 透明日志：append-only Merkle + 签名checkpoint链 + 验真
│   └── payment.py              # [专有] 微信收款码信任清单：签名固定SHA256 + 防仿站换码
├── web/assets/                 # 收款码资源：干净二维码(去昵称/头像)，指纹由签名清单固定
├── cts/                        # CTS 开放协议 SDK（框架无关）
│   ├── events.py               # 标准事件模型 + GuardEvent 适配 + schema 校验
│   ├── otel.py                 # OTel span 映射 + OTLP/HTTP JSON 导出
│   └── adapter.py              # Adapter 抽象 + 注册表 + 一行接入 emit()
├── economy/                    # 经济体：积分账本 + 法币分账 + 贡献证明
│   ├── ledger.py               # 贡献积分 hash-chain 账本
│   ├── revenue.py              # 整数分账（最大余数法）
│   └── attestation.py          # HMAC 贡献证明 + SVG 徽章
├── tools/watermark.py          # SPDX 水印注入 + merkle 优先权证明
├── examples/                   # 5 个框架 adapter 示例（paperclip/crewai/autogen/langgraph/mcp）
├── web/                        # index / protocol / waitlist / economy / subscribe / daily 六个页面
├── miniprogram/                # 微信小程序展示骨架（个人主体，不含支付，见 README）
├── cts/schema/                 # CTS 官方 schema registry（JSON Schema + 签名清单 + 版本协商）
├── tests/                      # 101 个测试
├── PROVENANCE-ANCHOR.json      # merkle root 优先权锚定载荷
├── PROVENANCE-ANCHOR.json.ots  # OpenTimestamps 时间戳证据
├── LICENSING.md                # 分层许可说明（开源/专有/商标）
└── docs/                       # 规范、战略、IP、经济体、增长物料（见下方地图）
```

---

## 文档地图

| 我想了解… | 去看 |
|---|---|
| 这是什么、怎么跑 | 本文件 |
| 订阅托管版（日付¥29 / 月付 / 年付，微信+PayPal） | [在线订阅页](https://a76652e4e46f3005f.app.workbuddy.host/subscribe?sharecode=GHCUDXGJQZ) |
| 微信群推广专用移动落地页（3 秒看懂·一键日付） | [日付落地页](https://a76652e4e46f3005f.app.workbuddy.host/daily?sharecode=GHCUDXGJQZ) |
| 引爆程序员圈：微信群推广执行方案 | [`docs/outreach/WECHAT-GROUP-LAUNCH.md`](docs/outreach/WECHAT-GROUP-LAUNCH.md) |
| 微信小程序展示骨架（个人主体，不含支付） | [`miniprogram/`](miniprogram/) |
| 完成判定的技术 RFC | [`docs/RFC-completion-truthiness.md`](docs/RFC-completion-truthiness.md) |
| CTS 开放协议规范 | [`docs/infrastructure/CTS-SPEC.md`](docs/infrastructure/CTS-SPEC.md) · [在线文档站](https://a76652e4e46f3005f.app.workbuddy.host/protocol?sharecode=GHCUDXGJQZ) |
| 为什么要做成基础设施 | [`docs/infrastructure/STRATEGY.md`](docs/infrastructure/STRATEGY.md) |
| 中立治理与捐赠路径 | [`docs/infrastructure/GOVERNANCE.md`](docs/infrastructure/GOVERNANCE.md) |
| IP 战略 / 商标 / DCO-CLA / 专利承诺 | [`docs/ip/`](docs/ip/) |
| 融合架构（开源门面+专有核心，防克隆） | [`docs/ip/FUSION-ARCHITECTURE.md`](docs/ip/FUSION-ARCHITECTURE.md) |
| 分层许可 / 克隆者拿不到什么 | [`LICENSING.md`](LICENSING.md) |
| 商标检索与申请指引 | [`docs/ip/TRADEMARK-SEARCH.md`](docs/ip/TRADEMARK-SEARCH.md) |
| 经济体宪章与分账细则 | [`docs/economy/`](docs/economy/) · [在线经济页](https://a76652e4e46f3005f.app.workbuddy.host/economy?sharecode=GHCUDXGJQZ) |
| 社区增长物料（Discussion/冷邮件/Show HN） | [`docs/outreach/`](docs/outreach/) |
| 立项背景与第一性原理推导 | [`立项书.md`](立项书.md) |
| 水印工具的用法与局限 | [`tools/README.md`](tools/README.md) |
| 如何贡献 | [`CONTRIBUTING.md`](CONTRIBUTING.md) |
| 安全政策与威胁模型 | [`SECURITY.md`](SECURITY.md) |

---

## 接入你的 Agent 框架

CTS 是框架无关的：核心是「把你的事件转成 `CTSEvent` → detector 判定 → 可选导出 OTel span」。

```python
from cts import emit
from guard.detector import CompletionDetector

# "guard" 是内置 adapter，直接吃 guard.providers.GuardEvent
event, verdict = emit("guard", raw_event, detector=CompletionDetector())
if verdict and verdict.kind == "STOP":
    halt_and_issue_receipt()
```

接入自己的框架时，实现 `CTSAdapter` 的 `ingest()` 并注册即可——`examples/` 提供 paperclip / CrewAI / AutoGen / LangGraph / MCP 五个 adapter 示例（它们是**示例**，使用前需自行注册：`AdapterRegistry.register("paperclip", MyAdapter())`）。接入成本通常是几十行。

---

## 竞品差异化

| 维度 | 预算限额类 | 事后观测类 | **SENTINEL** |
|---|---|---|---|
| 判断依据 | token/金额阈值 | 日志与指标回溯 | **语义级完成判定** |
| 拦截时机 | 预算耗尽后 | 事后（账单已产生） | **运行时硬停** |
| 重复 pending 识别 | 无 | 需人工规则 | **simhash + 动作签名 + 循环深度** |
| 目标漂移检测 | 无 | 无 | **任务指纹 vs 行为指纹 Jaccard** |
| 可信凭证 | 无 | 无 | **HMAC 拒绝凭证 + hash-chain 审计** |
| 生态位 | 各自框架内 | 各自框架内 | **框架无关开放协议 + 参考实现** |

---

## 项目状态（诚实）

**已完成**：防护内核、CTS 开放协议与 SDK、5 框架 adapter、真实 Provider 适配、策略配置、Webhook/SSE、审计外部锚定、水印优先权证明、经济体与 IP 方案、100% 离线可演示的 64 个测试、CI 三版本矩阵。

**未验证 / 进行中**：
- **付费意愿**——这是最大的未知数。经济体目前处于 Phase 0（只记分，不分配），没有真实客户验证过「愿意为防浪费付钱」。
- **协议采纳**——CTS 有了「形」，但能否成为事实标准取决于第二家实现、paperclip 社区 RFC 反馈、OTel GenAI 仓库引用。
- **收款方式**——托管版通过 [订阅页](https://a76652e4e46f3005f.app.workbuddy.host/subscribe?sharecode=GHCUDXGJQZ) 支付：国内可用**微信扫码**（¥720/月起，大额推荐 PayPal），海外用 `paypal.me/fnhiq23`（$99/月起）。收款码由服务端 Ed25519 签名清单固定 SHA256 指纹并记入透明日志，前端校验防仿站换码；个人码有单日额度限制，规模化后迁商户号。两种渠道均为**手动续费**（付款→邮件开通→到期提醒），非自动扣款。合同/发票/对公需企业主体或 MoR 平台。注意：收款码是获客/信任锚点，**不是反克隆护城河**（克隆者可换码），详见 FUSION-ARCHITECTURE §0.5。
- **生产化**——演示用 mock 流量；真实 trace、误报率基准、性能压测尚未完成。

> 这个项目是一个**已验证的楔子 + 完整的工程闭环**，不是一个成熟商业产品。距离「十亿级」还很远，那需要协议被采纳、有真实付费客户、形成数据飞轮——工程侧已备齐，采纳与商业化是接下来的胜负手。

---

## 联系与参与

- **GitHub**：<https://github.com/Fnhiq23/sentinel-guard>（issue / PR / Discussion 都欢迎）
- **托管版订阅**：<https://a76652e4e46f3005f.app.workbuddy.host/subscribe?sharecode=GHCUDXGJQZ> —— 三档：**日付体验票**（Growth $3.99/¥29、Production $19.99/¥149，24h 一次性、不绑卡、升级月付抵扣）、月付（$99/¥720、$499/¥3590）、年付（省 2 个月）；微信扫码 / PayPal + 邮件开通 + 手动续费
- **设计伙伴**：<mailto:80306495@qq.com> —— 提供真实负载 trace，换取免费额度与早期支持
- **一次性赞助**：<https://www.paypal.me/fnhiq23>

想做 adapter、报误报案例、提 RFC？先看 [`CONTRIBUTING.md`](CONTRIBUTING.md)。

---

## 许可（分层：开源门面 + 专有核心）

项目采用**双轨许可**——开源的是获客与信任的地基，专有的是价值捕获的核心：

| 层 | 许可 | 范围 |
|---|---|---|
| 参考实现 / 检测器 / SDK / web | **MIT**（[`LICENSE`](LICENSE)） | 检测器、网关、策略、CTS SDK、演示页、水印工具、测试 |
| CTS 协议文本 | **CC-BY 4.0** | 署名 "Completion Truthiness Semantics (CTS) v0.1, Fnhiq23" |
| **信任根 / 决策数据 / 许可门控** | **Proprietary（保留所有权利）** | `guard/trust.py`、`rules.py`、`license.py`、`decision.py`（源码仅供审计，不构成 MIT 授权）、服务端私钥、**运行时注入的生产决策数据（不入库）** |

**为什么这样分**：算法全公开可审计、占标准；但**决策数据（阈值/权重/白名单/模式库）物理外置**——公开文件只有演示默认值，真实值只在服务端运行时从环境变量注入，永不入库。克隆者 clone 后得到 `ReferenceBackend`（完整算法+演示阈值，能跑 demo 但判不准新攻击），拿不到服务端私钥签出的 license/规则包/验真凭证，也拿不到生产判定状态。实测同一轨迹：演示版 STOP@6、生产版 STOP@5。

**v3 新增：透明日志 + Schema Registry**：所有官方凭证签发进入 append-only Merkle 日志（签名 checkpoint 链，可公开审计 `/api/log/*`），克隆者自签凭证进不了官方签名链；CTS schema 有官方签名清单与版本协商，fork 的 schema 无法互操作。

**终局诚实**：客户端没有绝对安全（root 可改本地分支）；编译混淆是错觉；**"不可能复刻"在纯技术层面是伪命题**。护城河排序是"习惯/网络/数据 > 品牌/渠道 > 技术"——0 用户阶段最大的杠杆永远是找第一批真实用户。这些技术设施是"基础设施"，不是"防盗墙"。详见 [`docs/ip/FUSION-ARCHITECTURE.md`](docs/ip/FUSION-ARCHITECTURE.md) 第 0 节。

优先权证据：`MANIFEST.json` 的 merkle root 已通过 OpenTimestamps 锚定（`PROVENANCE-ANCHOR.json` + `.ots`）。商标 "SENTINEL"/"CTS" 不随任何许可转让，见 [`docs/ip/TRADEMARK.md`](docs/ip/TRADEMARK.md)、[`TRADEMARK-SEARCH.md`](docs/ip/TRADEMARK-SEARCH.md)。学术引用见 [`CITATION.cff`](CITATION.cff)。
