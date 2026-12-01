<!--
SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
SPDX-License-Identifier: MIT
SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
File-ID: e04f94db12c11474
-->

# SENTINEL 知识产权战略

> 版本 v0.1（战略草案）· 2026-11-30 · 当前项目版本 v0.4.0
> 项目：<https://github.com/Fnhiq23/sentinel-guard> · 发起方：Fnhiq23（<https://github.com/Fnhiq23>）· 联系：80306495@qq.com
> 立场声明：本文是战略草案，不是法律意见。文中所有"注册/申请/捐赠/基金会"均为**意向或规划**，截至本文**均未发生**。不虚构任何既成法律事实。

## 1. 第一性原理：IP 的本质不是"藏"

知识产权的经济价值来自三个可验证属性：**可证明的优先权**（谁先做出）、**可执行的权利**（能阻止什么）、**可预期的收益**（能靠它收钱）。把代码藏起来只会缩小采纳面，反而削弱后两者。SENTINEL 的主线因此是：**以公开换优先权、以声明换可执行、以分层许可换收益**。

据此把资产拆成四层，保护手段各不相同：

| 层 | 产生方式 | 本项目手段 | 当前状态 |
|---|---|---|---|
| 版权 | 创作完成自动产生 | SPDX 头强化机器可读性，MIT / CC-BY 4.0 声明 | 已声明 |
| 商标 | 注册才产生专用权 | SENTINEL / CTS 文字与标识 | 未注册（检索意向） |
| 专利 | 申请并审查才产生 | 防御性公开 + 不主张承诺 | 未申请（草案意向） |
| 商业秘密 | 不公开即保护 | 未公开配置、密钥、阈值基线 | 内部持有 |

版权是地基，商标是品牌护栏，专利是"防炮灰"的防御工具，商业秘密只覆盖真正不能公开的部分。四层里**没有一层靠"保密代码"产生价值**——这点决定了后续所有策略。

## 2. 资产清单：逐个说明手段与状态

| 资产 | 保护手段 | 当前状态（诚实） |
|---|---|---|
| CTS v0.1 协议文本 | CC-BY 4.0，要求署名 "Completion Truthiness Semantics (CTS) v0.1, Fnhiq23" | 已声明；规范全文见 `docs/infrastructure/CTS-SPEC.md` |
| 参考实现源码（`guard/`、`cts/`、`app.py`） | MIT + 每文件 SPDX 头；文件级版权随文件走 | ✅ 已完成：LICENSE + 全仓 62 文件均带 SPDX 头（CI 校验） |
| 检测算法（7 信号加权、simhash、Jaccard 漂移、阈值 0.65） | 以论文/RFC 形式防御性公开，建立先发证据 | 已公开于 README / RFC，未申请专利 |
| 审计报告格式（SHA256 hash-chain + HMAC 凭证） | MIT 版权 + 规范中固定为开放可验证格式 | 已声明；格式在 CTS-SPEC 第 6 节 |
| 品牌名 SENTINEL / CTS | 商标（拟 NICE 9/42/45）；不随 MIT 转让 | 未注册，仅 GitHub 名称锁定 |
| 文档、RFC、治理章程、战略文档 | CC-BY 4.0 或 MIT，按载体标注 | 已声明，随仓库发布 |
| 在线演示与协议页 | 网页署名 + 零宽水印（适用边界见 §3） | ✅ 已上线；Markdown/HTML 已具备零宽水印能力（`tools/watermark.py --embed-tag`，默认关闭） |

## 3. 水印与溯源：如何构成"可证明的优先权"

优先权不是靠一句"我先做的"，而是靠**多源、可交叉验证的时间证据链**：

1. **SPDX 头 + REUSE 3.3（2026-10 复核）**：SPDX 是 ISO/IEC 5962:2021 认可的机器可读版权表达。核心原则是"**版权随文件走**"——每个源文件带 `SPDX-FileCopyrightText` 与 `SPDX-License-Identifier`；`LICENSES/` 目录存放各许可证全文；无法嵌注释的文件用 `.license` 旁车文件或 `REUSE.toml` 批量声明；CI 用 `reuse lint` 校验。参考：<https://reuse.software/spec/>、<https://spdx.dev/>。
2. **MANIFEST.json + merkle root（✅ 已实现）**：`tools/watermark.py` 已对全仓文件生成清单（`MANIFEST.json`）并计算 merkle root，把"某一时刻整棵代码树的摘要"压缩成单一哈希；CI 每次提交校验水印完整性，API `/api/ip/watermark` 对外暴露 root。**外部锚定已于 2026-12-01 完成**：`PROVENANCE-ANCHOR.json` + `.ots` 把 root 提交到 OpenTimestamps 的多个公共日历服务器（证据含比特币区块哈希），构成不可事后倒签的时间优先权证明。签名凭证见 `/api/ip/seal`，验真见 `/api/trust/verify`。
3. **git 时间戳**：commit 历史提供逐次提交时间线；配合 GitHub 公开仓库与第三方时间戳服务（如 <https://opentimestamps.org/>）做外部锚定，降低"事后倒签"风险。

三者叠加：SPDX 证明"每个文件归谁、按什么许可"，merkle root 证明"整棵树在某时刻的内容"，git 时间戳证明"什么时候存在"。**隐蔽水印（零宽字符）只用于文档/网页**：在 HTML 与 Markdown 中嵌入不可见字符序列标记来源，便于发现洗稿；**不得污染代码**——零宽字符会破坏 Python 语法、破坏字节级哈希与 SPDX 解析，且违反 REUSE 的机器可读原则。

## 4. 许可策略：四层分开授权

- **核心 MIT**：最大化采纳，允许自由使用、修改、再分发、商用。参考实现与 guard 代码保持 MIT，不锁死生态。
- **CTS 规范 CC-BY 4.0**：允许任何人实现，但要求署名；规范不主张专利授权、不转让商标（见 CTS-SPEC 第 7 节）。参考：<https://creativecommons.org/licenses/by/4.0/>。
- **商业双许可**：在 MIT core 之外提供商业许可，对价是**赔偿条款（indemnity）、SLA、再分发权、私有部署、品牌移除权**。这是主流开源变现结构；公司卖应用/服务，把协议永久留作公共品。
- **商标保留**："SENTINEL" 与 "CTS" 不随 MIT 或 CC-BY 授权转让；衍生实现不得用该名称暗示官方背书。

## 5. 风险与对策

| 风险 | 对策 |
|---|---|
| 被"自研"洗稿 | SPDX + merkle root + git 时间戳固定优先权；文档/网页零宽水印溯源；公开署名要求写入 CC-BY |
| 协议名被抢注 | 先做 NICE 9/42/45 检索与 GitHub 名称锁定；保留首次公开证据；见 `TRADEMARK.md` |
| 贡献者版权不清导致双许可无法执行 | DCO `Signed-off-by` 全覆盖；企业贡献者可选 CLA；见 `CLA-DCO.md` |
| "开源不安全"误解 | 文档明确审计链可验证、HMAC 密钥不入链、漏洞走 `SECURITY.md` 私密渠道；用透明性而非封闭性建立信任 |

## 6. 90 天行动清单（可执行）

1. **第 1–2 周**：为全部源文件补 `SPDX-License-Identifier: MIT` 与 `SPDX-FileCopyrightText: 2026 Fnhiq23`，建立 `LICENSES/` 与 `REUSE.toml`。
2. **第 3 周**：CI 增加 `reuse lint` 校验，PR 必须通过。
3. **第 4–6 周**：对 SENTINEL / CTS 做 NICE 9、42、45 商标检索（WIPO:<https://www.wipo.int/classifications/nice/en/>），形成检索报告；**不提交注册申请，除非有预算与主体方案**。
4. **第 7–8 周**：收集所有历史贡献者 DCO 签名；企业贡献者补 CLA。
5. **第 9–10 周**：✅ 已完成——`tools/watermark.py` 生成 `MANIFEST.json` 与 merkle root（CI 校验），并通过 OpenTimestamps 完成外部锚定。✅ 补充（2026-12-01）：新增分层许可（`LICENSING.md`）、Ed25519 信任根（`guard/trust.py`）、生产规则包（`guard/rules.py`）、融合架构（`FUSION-ARCHITECTURE.md`）、商标检索指引（`TRADEMARK-SEARCH.md`）。
6. **第 11–12 周**：发布 `PATENT-PLEDGE.md` 英文草案征询意见；启动防御性专利公开（仅公开，不申请）。
7. **第 13 周**：复查全部"已声明/待注册"状态，更新本文件，删除任何过期表述。
