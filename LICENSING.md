<!--
SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
SPDX-License-Identifier: MIT
SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
File-ID: 8ee49b42ea3e3846
-->

<!--
SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
SPDX-License-Identifier: MIT
SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
File-ID: PENDING-WATERMARK
-->

# SENTINEL 分层许可说明（Fusion Licensing）

> 版本 v1 · 2026-12-01 · 发起方 Fnhiq23
> 本文是许可结构说明，不是法律意见。已公开文件的既有授权不作任何收回或缩减。

## 1. 为什么分层

SENTINEL 采用"**开源门面 + 专有核心**"的双层结构。目标不是把代码藏起来，而是让价值落在**可验真、可持续交付、有责任主体**的服务端，而不是一份可被复制的静态代码。

- **开源层**负责获客、建立信任、成为事实标准——人人可用、可审计、可集成。
- **专有层**负责价值捕获——签名信任根、生产规则包、验真服务、托管审计。

关键在于：**克隆者复制得了开源层，但复制不了专有层的私钥与服务端状态**。这不是靠 license 文字禁止（个人维权不现实，且有"不得在 MIT 上叠加保留条款"的司法先例），而是靠技术事实：他们签不出能被官方公钥验证的凭证。

## 2. 许可分层（按文件 SPDX 头识别）

| 层 | 许可 | 范围 | 权利 |
|---|---|---|---|
| **开源核心** | MIT（见 `LICENSE`） | `guard/detector.py`、`guard/gateway.py`、`guard/policy.py`、`guard/providers.py`、`guard/audit.py`、`cts/*`、`examples/*`、`app.py`、`web/*`、`tools/*`、`tests/*` | 自由使用、修改、再分发、商用；保留版权声明 |
| **CTS 协议规范** | CC-BY 4.0 | `docs/infrastructure/CTS-SPEC.md` | 允许实现，须署名 "Completion Truthiness Semantics (CTS) v0.1, Fnhiq23" |
| **专有核心** | Proprietary（保留所有权利） | `guard/trust.py`、`rules.py`、`license.py`、`decision.py`、`transparency.py`、`payment.py`、`cts/schema/registry.py`（含其源码）、服务端私钥、**运行时注入的生产决策数据**、验真服务实现 | 源码随仓库公开**仅供审计与接口参考**，**不构成 MIT 授权**；任何复用、再分发或商业化需单独书面许可。真正不可复制的是服务端私钥、外置决策数据（不入库）、透明日志签名链与持续签名更新 |
| **文档** | MIT 或 CC-BY 4.0（按载体头部标注） | `README.md`、`docs/**`、`立项书.md` 等 | 按各自头部 |

每个文件的 `SPDX-License-Identifier` 头是权威标识。`LICENSE` 全文仅覆盖标为 MIT 的文件；标为 Proprietary 的文件不适用 MIT。

## 3. 重要澄清

- **不追溯改变已公开文件**：在 2026-12-01 之前以 MIT 公开的文件，其授权永久有效，本文不收回、不缩减。
- **不在 MIT 上叠加保留条款**：开源文件保持纯净 MIT，未附加任何"不得商用/不得托管"之类限制——那类条款在中国司法实践中存在被认定无效的风险。
- **专有权来自"从头即专有"的新增文件**：信任根与规则包自诞生起即标 Proprietary，从未以 MIT 发布。
- **"可见 ≠ 授权"**：这两个专有文件的源码随仓库公开，仅为让外界审计信任机制、了解接口契约（签名/验真的密码学算法本身是公开的 Ed25519 标准）。**公开源码不构成任何使用许可**；`LICENSE` 的 MIT 授权明确不覆盖它们。克隆者复制这份源码，既拿不到服务端私钥，也无权合法复用其实现——这是"可审计但不可复制"的刻意设计。
- **商标独立保留**：`SENTINEL` 与 `CTS` 为 Fnhiq23 的项目标记，不随任何版权许可转让。

## 4. 克隆者能拿到什么、拿不到什么

| 能复制 | 复制不了 |
|---|---|
| 检测算法（simhash / jaccard / 加权评分） | 服务端 Ed25519 私钥（环境变量持有，不入库） |
| 水印工具与 merkle 算法 | 能通过私钥验真的 license / 规则包 / verdict 凭证 |
| 演示页面与 CTS 协议规范 | **生产决策数据**（阈值/权重/白名单/模式库，运行时从环境变量注入，不入库） |
| ReferenceBackend（演示阈值，能跑 demo） | ProductionBackend（需 license + 签名规则包激活） |
| 全部已开源文件 | OpenTimestamps 锚定的优先权时间证据 |
| — | 商标权、责任主体、托管审计链、服务端判定状态 |

**关键修正（v2）**：早期版本把生产规则硬编码在公开 `rules.py`，克隆者可复刻出相同判定——已物理修正。现在公开文件只有演示默认值，真实决策数据只在服务端运行时加载。开源仓库是一个"能跑但判不准的壳"：算法完整、演示可用，但要做生产级判定、可验真凭证、持续更新的服务，必须回到持有私钥与决策数据的托管端。

**诚实边界**：客户端没有绝对安全——有 root 权限者可改本地判断分支。License 门控与可插拔后端是"威慑 + 体验分层"，不是密码学铁墙。真正护城河是"决策数据与验真权不出服务端"。

## 5. 商业授权

托管版（Growth / Production）通过 `/subscribe` 订阅获得，对价是：不运维、生产规则包持续更新、签名验真凭证、托管审计链、责任主体。见 `web/subscribe.html`。
