<!--
SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
SPDX-License-Identifier: MIT
SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
File-ID: 1394f2e26883a685
-->

# Show HN / Lobsters / V2EX launch templates

## English (Show HN / Lobsters)

**Title:** Show HN: SENTINEL — an early PoC that stops an agent when the task is done but a status tool keeps saying "pending"

This is an early PoC, not a production-ready product. Feedback is much more welcome than stars.

The idea: most agent cost controls are budget caps. A cap answers "how much can this run still spend?", not "should it still be running?" OverServe (arXiv:2611.14808) abuses that gap: a third-party MCP status tool returns a real but permanently pending state. After the business write has succeeded, a completion prompt keeps the agent polling. Each output is individually benign — 5 MCP scanners raised 0/22 alerts — and measured amplification hit 93.88×, entirely inside budget.

SENTINEL adds an online completion-truthiness check: only third-party status tools are scored, using pending streak, simhash output repetition, action signatures, stall steps, loop depth, and goal drift. It stops only when the world state is stable, a write has happened, `pending_streak >= 3` and `score >= 0.65`, so ordinary waits pass. Every event and verdict goes into a SHA256 hash-chain with an HMAC-signed receipt (verify=true).

On a built-in mock (no API keys needed):

- benign: CONTINUE, 4 steps, $0.0198
- attack: STOP at step 6, 90 no-op polls avoided
- $0.8299 unprotected → $0.0469 after stop: 17.7× amplification blocked, ~$0.783 saved/run

Repo (MIT): https://github.com/Fnhiq23/sentinel-guard
Live demo: https://a76652e4e46f3005f.app.workbuddy.host/?sharecode=GHCUDXGJQZ

Known limits: thresholds are hand-tuned on mocks, not real traffic; no provider integration yet; the false-positive cost on legitimate long waits is unmeasured. I'd especially like input on the signal set and on where this belongs — gateway, framework middleware, or control plane.

## 中文（V2EX）

**标题：** Show V2EX：SENTINEL —— 一个早期 PoC，任务做完但状态工具一直 pending 时把 Agent 停下来

这是个早期 PoC，不是成熟产品，欢迎拍砖，比 star 更想要反馈。

思路：多数 Agent 成本控制是预算上限，它回答"还能花多少"，不回答"还该不该跑"。OverServe（arXiv:2611.14808）钻的就是这个空子：第三方 MCP 状态工具永远返回 pending，业务其实已经写完，Agent 却被完成提示带着一直轮询。单看每次输出都合规——5 个 MCP 扫描器 0/22 告警——实测放大最高 93.88×，而且全程都在预算内。

SENTINEL 加了一层在线"完成真实性"判定：只对第三方状态工具计分，看 pending 连续次数、输出 simhash 重复度、动作签名、停滞步数、循环深度和目标漂移；只有世界状态稳定、已发生写操作、pending_streak ≥ 3 且评分 ≥ 0.65 才硬停，正常等待放行。事件与判定写入 SHA256 hash-chain，拒绝凭证带 HMAC（verify=true）。

内置 mock（无需 API key）实测：良性任务 4 步放行（$0.0198）；攻击第 6 步 STOP，避免 90 步无效轮询；完整成本 $0.8299 → 拦截后 $0.0469，17.7× 放大被阻止，每次省约 $0.783。

仓库（MIT）：https://github.com/Fnhiq23/sentinel-guard
在线演示：https://a76652e4e46f3005f.app.workbuddy.host/?sharecode=GHCUDXGJQZ

已知不足：阈值在 mock 上手调，还没接真实 provider，正常长等待的误报成本未测。特别想要关于信号集和接入位置（网关 / 框架中间件 / 控制平面）的反馈。
