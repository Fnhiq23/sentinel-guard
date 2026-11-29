<!--
SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
SPDX-License-Identifier: MIT
SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
File-ID: b9c7583a625052f0
-->

# Design partner cold email — two versions

## English

**Subject:** a runtime guard for runs that finish but keep polling

Hi [Name],

If you sell agents by subscription, you've probably seen a run quietly poll a status tool for hours after the work was already done — the task "succeeds," but the meter keeps spinning. Self-hosted zero-human deployments have it worse: nobody is watching the dashboard at 3am.

I built a small open-source guard that decides at runtime whether a task is actually complete, and hard-stops when a third-party status tool keeps returning `pending` after the world state has settled. On an OverServe reproduction it stopped at step 6, avoided 90 no-op polls, and blocked 17.7× cost amplification (~$0.783 per run). Benign runs passed in 4 steps.

I'm looking for two design partners. I'll wire it into your setup for free; in exchange I'd ask for one real (redacted) trace and honest feedback on false positives.

Reply here, or try the demo: https://a76652e4e46f3005f.app.workbuddy.host/?sharecode=GHCUDXGJQZ

— Fnhiq23, github.com/Fnhiq23/sentinel-guard
If you want to support the work: paypal.me/fnhiq23

## 中文

**主题：** 一个让"已完成却还在轮询"的 Agent 停下来的运行时护栏

你好，

如果你按订阅卖 Agent，大概率见过这种情况：任务其实已经做完，但第三方状态工具一直返回 pending，Agent 就一直轮询——检查全过，账单却在空转。自托管的"零人工公司"部署更麻烦：凌晨三点没人在看面板。

我写了一个开源运行时护栏：实时判断任务是否真的完成，当世界状态已稳定、而第三方状态工具还在诱使继续轮询时硬停。在 OverServe 复现中第 6 步拦截，避免 90 步无效轮询，挡掉 17.7× 成本放大（每次约 $0.783）；良性任务 4 步放行。

我在找两家 design partner：免费帮你接入，换一条脱敏的真实 trace 和关于误报的坦诚反馈。

回邮件即可，或直接看 demo：https://a76652e4e46f3005f.app.workbuddy.host/?sharecode=GHCUDXGJQZ

— [你的名字]，github.com/Fnhiq23/sentinel-guard
如需支持这个项目：paypal.me/fnhiq23
