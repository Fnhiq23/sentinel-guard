<!--
SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
SPDX-License-Identifier: MIT
SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
File-ID: 14253e96561b5d74
-->

# 贡献者版权与许可协议说明

> 草案 · 2026-11-30 · 项目：<https://github.com/Fnhiq23/sentinel-guard>
> 联系：80306495@qq.com · 发起方：Fnhiq23
> 立场：本文为流程说明，非法律意见；CLA 文本在启用前须经法律复核。

## 1. 为什么需要

SENTINEL 采用 MIT core + 商业双许可。商业许可能卖的前提是：**项目对每一份贡献都拥有可再授权的清晰权利链**。如果贡献者版权不清——例如某人贡献了检测算法却未授予再分发权——商业许可就无法安全交付，赔偿条款也会失效。DCO/CLA 的作用就是把这条链补齐。

## 2. DCO 与 CLA 的区别与选择

| 维度 | DCO（Developer Certificate of Origin） | CLA（Contributor License Agreement） |
|---|---|---|
| 形式 | 在 commit 中加 `Signed-off-by` 一行 | 单独签署的法律协议 |
| 签署 | 每个 commit 自带，CI 可自动校验 | 一次性签署，通常需记录存档 |
| 权利授予 | 证明贡献者有权按项目许可证提交 | 显式授予项目永久、全球、免版税许可 |
| 成本 | 零成本，与 Linux 生态一致 | 需文本、签署流程与存档管理 |
| 适用 | 个人贡献者、轻量社区 | 企业贡献者、需专利授权与赔偿的场景 |

**本项目选择：DCO 为主 + 可选 CLA。** 日常贡献用 DCO（轻量、与 Linux 生态一致）；企业或需要专利授权的贡献者自愿签署 CLA。DCO 原文与语义见 <https://developercertificate.org/>。

## 3. DCO 签署格式

在 commit message 末尾添加（姓名须为真实身份）：

```
Signed-off-by: Fnhiq23 <80306495@qq.com>
```

DCO 1.1 的核心含义是贡献者声明：该贡献是自己创作，或基于有权使用的材料；有权按项目开源许可提交；若依赖他人权利已获授权。CI 应对每个 PR 校验所有 commit 是否带有效 `Signed-off-by`。

**可直接使用的示例 commit message：**

```
fix: 修正第三方状态工具误判

仅对 tool.origin == third_party 的 status 工具计分，避免误杀内部等待。

Signed-off-by: Fnhiq23 <80306495@qq.com>
```

## 4. CLA 核心条款要点（企业贡献者自愿签署）

1. **授予许可**：贡献者授予项目及其继承者永久、全球、非独占、免版税、可再许可的许可，覆盖复制、修改、分发、公开表演与展示。
2. **贡献者保留版权**：版权不转让，贡献者保留署名权与所有权。
3. **不转让商标**：CLA 不涉及 SENTINEL / CTS 商标，商标权始终归发起方。
4. **专利授权**：贡献者授予与其贡献相关的专利的免版税实施许可，覆盖项目及其用户。
5. **不附加义务**：贡献者不要求项目对其贡献承担保密、付费或反向授权义务。
6. **存档**：签署记录由项目方留存，供商业许可尽调使用。

## 5. 落地步骤

1. 在 `.github/PULL_REQUEST_TEMPLATE.md` 与 `CONTRIBUTING.md` 增加 DCO 提示（本文件为说明，不直接改动上述文件）。
2. CI 增加 DCO 检查；历史 commit 由发起方补充签署记录。
3. 准备 CLA 模板（独立文件，待法律复核后启用），仅对企业贡献者要求。
4. 在 `CONTRIBUTORS` 中登记实质贡献者及其签署状态。

> 当前状态：DCO 流程为**提案**，尚未在 CI 强制；CLA 文本尚未启用。请勿把本文表述为"已执行"。
