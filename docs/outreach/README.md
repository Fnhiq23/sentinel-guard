<!--
SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
SPDX-License-Identifier: MIT
SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
File-ID: 5fc8a16b38b2b5fc
-->

# SENTINEL 增长物料包（Outreach Kit）

> 用途：0 资金冷启动。所有物料均可直接使用，数据来自 SENTINEL 真实实测，URL 均为真实地址。
> 原则：**先给价值，再谈产品**；不在 issue/讨论区做商业 solicitation（GitHub ToS 禁止垃圾/骚扰）。

## 物料清单

| 文件 | 场景 | 用法 |
|---|---|---|
| `paperclip-discussion.md` | paperclipai/paperclip GitHub Discussions | 直接粘贴开新 Discussion，标题即第一行；等 maintainer 反馈，24h 内回复 |
| `design-partner-email.md` | 冷邮件 | 英文版发海外 SaaS Agent 运营方，中文版发国内；`[Name]` 替换为收件人；找 5–10 家 |
| `show-hn.md` | Hacker News / Lobsters / V2EX | 按平台选对应语言版本发布，标题克制，正文诚实标注早期 PoC |
| `issue-probe-template.md` | paperclip/cycles/custodian 的相关 issue | 只在"runaway cost / budget hard-stop"类 issue 下，用三段式价值回复，附 PoC 可选 |

## 建议执行顺序（对应 12 周路线图 W2–W6）

1. **W2**：发 `paperclip-discussion.md` 到 paperclip Discussions → 观察 maintainer 是否回复。
2. **W3**：发 `show-hn.md` 英文版到 HN/Lobsters，中文版到 V2EX → 看 star 与 waitlist 转化。
3. **W4**：用 `issue-probe-template.md` 在 cycles/custodian 的相关 issue 做价值回复 → 争取 PR 被接纳。
4. **W5–W6**：用 `design-partner-email.md` 联系 5–10 家 → 目标 3 家 MOU。

## 账户与链接（服务端单一事实来源：`/api/accounts`）

- 在线演示：https://a76652e4e46f3005f.app.workbuddy.host/?sharecode=GHCUDXGJQZ
- 候补名单：https://a76652e4e46f3005f.app.workbuddy.host/waitlist?sharecode=GHCUDXGJQZ
- GitHub：https://github.com/Fnhiq23/sentinel-guard
- 收款（一次性赞助）：https://www.paypal.me/fnhiq23
- 联系邮箱：80306495@qq.com

## 合规红线

- ❌ 不在别人的 issue/discussion 里贴收款链接或"付费咨询"话术
- ❌ 不发批量垃圾冷邮件；每封都要针对对方真实场景
- ❌ 不夸大实测数据（17.7× 是 PoC mock 实测，93.88× 是论文上限，务必区分口径）
- ✅ 所有数据可追溯到论文（arXiv:2611.14808）或仓库 README 的实测记录
