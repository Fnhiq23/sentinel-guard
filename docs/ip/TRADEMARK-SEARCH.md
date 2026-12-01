<!--
SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
SPDX-License-Identifier: MIT
SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
File-ID: 8f59b50f9abc80ed
-->

<!--
SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
SPDX-License-Identifier: MIT
SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
File-ID: PENDING-WATERMARK
-->

# SENTINEL / CTS 商标检索与申请指引

> v1 · 2026-12-01 · 状态：**未检索、未申请**（个人 0 预算阶段，仅提供可执行路径）
> 本文是检索路径指引，不是检索报告，也不是法律意见。所有"显著性/冲突"判断须以官方数据库当日结果为准。

## 1. 为什么现在要准备

品牌是分层架构里少数**不随代码开源、也不随 MIT 转让**的资产。任何人可基于 MIT 代码做衍生产品，但不得用 SENTINEL / CTS 名称暗示官方背书。商标是把"在先使用"升级为"可排他专用权"的唯一路径。

## 2. 应注册的标识与类别

| 标识 | 建议形式 | 类别 | 理由 |
|---|---|---|---|
| SENTINEL guard | 文字 + 图形组合 | 第 9 类 | 可下载软件、安全软件 |
| SENTINEL guard | 同上 | 第 42 类 | SaaS、软件开发、安全服务 |
| SENTINEL | 单独文字（防御） | 9 / 42 | 防他人抢注核心词 |
| CTS — Completion Truthiness Semantics | 整体（不单独注册 CTS） | 42 | "CTS"显著性弱、通用名风险高，须整体+版本化保护 |

> "SENTINEL" 在安全行业是常见词，在先权利密集，**单独注册显著性存疑**；优先注册"SENTINEL guard"整体标识 + 图形。

## 3. 检索路径（免费，可自行完成）

1. **中国商标网**（国家知识产权局商标局）：<https://sbj.cnipa.gov.cn/> → 商标网上查询 → 近似查询。
   - 分别检索：`SENTINEL`、`SENTINEL GUARD`、`哨兵`、`CTS`，类别选 9、42。
   - 重点看第 9/42 类是否有在先相同或近似标识。
2. **WIPO Global Brand Database**：<https://www.wipo.int/branddb/> — 国际在先权利。
3. **马德里体系**：<https://www.wipo.int/madrid/> — 若未来出海。
4. 记录：检索日期、关键词、类别、近似商标列表、截图，形成检索报告存档。

## 4. 申请成本与主体

- 中国大陆个人主体**可以**申请商标（需个体工商户或自然人，自然人须提供经营资质证明）。
- 官费：网上申请每类 10 项以内约 270 元/类（以官方当日标准为准）；委托代理另计。
- 周期：形式审查约 1 个月，实质审查约 4-6 个月，初审公告 3 个月，全程约 12-18 个月。
- **当前建议**：0 真实用户、0 收入阶段，先完成第 3 节检索存档固定"在先使用"证据，**暂不支出申请费**；待出现真实收入或主体方案后再申请。

## 5. 在先使用证据固定（现在就能做，零成本）

- ✅ GitHub 仓库首次 commit 时间（`Fnhiq23/sentinel-guard`，创建于 2026-11-29）。
- ✅ 在线演示与 CTS 协议页首次发布时间（见 `NOTICE`）。
- ✅ 本仓库已生成 `PROVENANCE-ANCHOR.json` + `.ots`，merkle root 经 OpenTimestamps 锚定。
- 建议：把上述链接与时间的截图/存档保存到可信第三方（如 Internet Archive）。

## 6. 品牌使用规范（立即执行，零成本）

- README、NOTICE、CITATION.cff、所有文档均标注 Fnhiq23 为发起方与版权人（已做）。
- 统一写法：品牌 `SENTINEL`，协议 `CTS / Completion Truthiness Semantics`。
- 在 LICENSE / LICENSING.md / NOTICE 明确：商标不随 MIT / CC-BY 授权转让（已做）。
- 监测 GitHub 上仿冒仓库与包管理器同名包，发现抢注线索先固定证据再评估。
