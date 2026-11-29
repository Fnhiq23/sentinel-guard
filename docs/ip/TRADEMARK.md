<!--
SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
SPDX-License-Identifier: MIT
SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
File-ID: 5edde6dac8d21786
-->

# SENTINEL / CTS 商标策略

> 草案 · 2026-11-30 · 项目：<https://github.com/Fnhiq23/sentinel-guard>
> 发起方：Fnhiq23 · 联系：80306495@qq.com
> 诚实声明：**截至本文，SENTINEL 与 CTS 均未注册为商标，也未提交任何注册申请。** 以下均为策略与意向，不是既成事实。

## 1. 现状

品牌标识已随项目公开使用：GitHub 仓库名 `sentinel-guard`、CTS 协议页、在线演示、README 与各类文档。公开使用产生的是**在先使用证据**，不等于注册专用权。中国大陆个人主体可以依法申请注册商标，但需真实使用意图与规范商品/服务分类；本文不预设已申请。

## 2. 值得注册的类别（NICE 分类）

| 类别 | 覆盖 | 与项目的关系 | 优先级 |
|---|---|---|---|
| 第 9 类 | 可下载软件、安全软件、计算机程序 | 参考实现、SDK、guard 二进制/包 | 高 |
| 第 42 类 | 软件开发、SaaS、云计算、安全服务 | 托管版、CTS 一致性测试、技术咨询服务 | 高 |
| 第 45 类 | 网络安全服务、身份验证 | 运行时防护、审计凭证服务 | 中 |

参考：WIPO Nice 分类 <https://www.wipo.int/classifications/nice/en/>。注册前必须先做在先权利检索，避免与既有 "Sentinel" 类商标冲突（该词在安全行业较常见）。

## 3. 使用规范

- **品牌名不随 MIT 授权**：MIT 只授版权，不授商标。任何人可基于 MIT 代码做衍生产品，但不得使用 "SENTINEL" 或 "CTS" 作为产品名暗示官方版本或背书。
- **不得误导性衍生**：禁止将商标用于"官方认证""CTS 标准合规标志"等未经授权的证明性标识；合规一致性测试的名称与标志另行设计。
- **规范文本中的署名**：CTS 规范沿用 CC-BY 4.0 署名要求 "Completion Truthiness Semantics (CTS) v0.1, Fnhiq23"，署名不等于授权使用商标。
- **统一写法**：品牌写作 "SENTINEL"，协议写作 "CTS / Completion Truthiness Semantics"，首次出现给出全称。

## 4. "CTS" 作为协议名的特殊问题

"CTS" 是三个字母的缩写，在多个行业已被大量使用，**显著性弱、通用名风险高**。策略：

1. 不把 "CTS" 单独作为主商标申请，优先保护组合标识或 "CTS — Completion Truthiness Semantics" 整体；
2. 在规范中固定写法与版本号（如 `CTS/0.1`），用版本化降低通用化；
3. 与 OTel 语义约定一样，把命名空间写成 `sentinel.*`，避免占用 `gen_ai.*` 等保留命名空间，也降低被通用化的风险。

## 5. 抢注防御与监测

- 定期检索商标公告与中国/主要市场注册库，关注 9/42/45 类近似标识；
- 监测 GitHub 上以 SENTINEL / CTS 命名的仿冒仓库与包管理器同名包；
- 发现抢注线索先固定证据（时间戳、截图、公证链接），再评估异议/无效成本；个人 0 预算阶段以监测为主，不盲目启动程序。

## 6. 当前可做的低成本动作

1. **GitHub 名称锁定**：确保 `Fnhiq23/sentinel-guard` 及合理变体由发起方持有，见 <https://github.com/Fnhiq23/sentinel-guard>。
2. **文档显著署名**：README、CTS-SPEC、NOTICE、CITATION.cff 均标注 Fnhiq23 为发起方与版权人。
3. **保留首次公开证据**：保存仓库首个 commit、首次 release、在线演示 <https://a76652e4e46f3005f.app.workbuddy.host/?sharecode=GHCUDXGJQZ> 与协议页 <https://a76652e4e46f3005f.app.workbuddy.host/protocol?sharecode=GHCUDXGJQZ> 的时间与内容快照，作为在先使用与在先公开证据。
4. **暂不支出注册费用**：待出现真实商业收入或外部投资/捐赠主体后再启动申请，避免无谓成本。
