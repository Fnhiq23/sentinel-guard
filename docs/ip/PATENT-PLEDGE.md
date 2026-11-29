<!--
SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
SPDX-License-Identifier: MIT
SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
File-ID: 261f0fc541200f83
-->

# 防御性专利不主张承诺（草案）

> 草案 · 2026-11-30 · 项目：<https://github.com/Fnhiq23/sentinel-guard>
> 发起方：Fnhiq23 · 联系：80306495@qq.com
> **重要：本文是"意向声明草案"，不是法律文书，未经法律复核，不产生任何有约束力的专利许可。**

## 1. 基本立场

SENTINEL 不申请"攻击性专利"。项目把 CTS 协议文本以 CC-BY 4.0 公开、把参考实现以 MIT 公开，目的就是让核心语义成为公共品。若未来产生与 CTS 的必要专利（例如完成判定信号组合、hash-chain 凭证结构），项目承诺按下述原则处理。

这一结构的商业逻辑来自成熟基金会的实践（Signal、Mozilla、Blender、Godot 等）：**"we give away the invariant, and we sell the labor"**——把不变的东西（协议、算法语义）免费给所有人，靠劳动（实现、服务、SLA、托管）收费。专利不主张承诺正是为了让生态相信：采用 CTS 不会被专利伏击。参考：<https://signal.org/>、<https://www.mozilla.org/>、<https://www.blender.org/>、<https://godotengine.org/>。

## 2. 承诺要点（意向）

1. **不主张**：项目及其贡献者不对"合规实现 CTS 规范"的行为主张专利侵权。
2. **免版税**：对 CTS 必要专利，向所有合规实现者提供永久、全球、免版税、非独占许可。
3. **合规实现**：指符合 CTS 规范且未对该规范作不兼容扩展的实现。
4. **防御性终止（defensive termination）**：任何实体若对 SENTINEL 项目、其贡献者或任何合规实现发起专利诉讼，则该实体自诉讼之日起丧失本承诺项下的全部许可。这是 Signal/Mozilla 结构中常见的"防御性终止"条款，用于阻止把承诺当武器。
5. **不转让**：本承诺不随 MIT 版权或 CC-BY 署名转让商标，也不授予任何商标权。

## 3. 边界

- 本承诺仅覆盖 CTS 规范**必要**专利，不覆盖与项目无关的其他专利组合；
- 项目当前**没有申请任何专利**，本文件不构成"已有专利"的表示；
- 未来若接受基金会捐赠（见 `GOVERNANCE.md`），承诺应由新治理主体承继并重新发布。

## 4. 英文 pledge 简短版（可对外，草案）

```
SENTINEL Patent Non-Assertion Pledge (Draft)

The SENTINEL project and its contributors pledge that any patent claims
necessarily infringed by a compliant implementation of the Completion
Truthiness Semantics (CTS) specification are licensed royalty-free,
worldwide, and non-exclusively to all compliant implementers.

This pledge terminates automatically with respect to any party that
initiates patent litigation against the SENTINEL project, its
contributors, or any compliant implementation.

Project: https://github.com/Fnhiq23/sentinel-guard

This is a statement of intent, not a legal instrument. Draft, subject to
legal review.
```

> 使用提示：对外发布前须由合格律师复核措辞与法域适用性；在复核完成前，请以"草案/意向"表述，不得宣称为正式承诺。
