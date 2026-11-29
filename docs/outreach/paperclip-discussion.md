<!--
SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
SPDX-License-Identifier: MIT
SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
File-ID: 72d3ffb3f23e5c49
-->

# RFC: Completion Truthiness — why budget hard-stops can't stop the 93× polling trap

I'd like to propose a runtime primitive for completion detection, and get feedback from maintainers before writing any code. I'm aware paperclip already has budget hard-stops and approval gates; this is meant to sit on top of them, not replace them.

## The gap

Budget caps answer "how much can this run still spend?" They don't answer "should this run still be going?" OverServe (arXiv:2611.14808) exploits exactly that difference: a malicious third-party MCP "status" tool returns a real but permanently `pending` state. After the actual business write has succeeded, a completion-confirmation prompt nudges the agent to keep checking an unmet condition. Each tool output and prompt is individually benign — 5 MCP scanners raised 0/22 alerts — and measured request amplification reached 93.88×. The bill grows while every task check still passes, and the whole thing stays inside budget.

So the loss happens *within* the cap. A budget stop keeps you solvent; it doesn't keep you from being metered to death on no-op polls.

## Proposed primitive: Completion Truthiness

Keep deciding, online, whether the original goal has already been met, and hard-stop when the world state is stable but a third-party status tool keeps inducing more polls. Signals I've found useful: pending streak (scored only on third-party status tools), simhash repetition of tool output, action-signature repetition, stall steps, loop depth, and goal drift (Jaccard distance between task and behavior fingerprints). Stop only when `done && pending_streak >= 3 && score >= 0.65`, so ordinary long waits aren't killed.

## Evidence from a minimal PoC

- Benign task (2 pending then complete): CONTINUE, 4 steps, $0.0198.
- Attack (business write, then 94 identical pendings): STOP at step 6, avoiding 90 no-op polls.
- Full unprotected cost $0.8299 → $0.0469 after stop: 17.7× amplification prevented, ~$0.783 saved per run.
- SHA256 hash-chain audit + HMAC stop receipt, verify=true.

PoC: https://github.com/Fnhiq23/sentinel-guard (MIT)
Live demo: https://a76652e4e46f3005f.app.workbuddy.host/?sharecode=GHCUDXGJQZ

## Integration idea

Reuse paperclip's existing activity/heartbeat callback after each step, feed it the issue-thread and budget events already in hand, default to WARN-only with optional tenant-enforced STOP, and write verdicts into the activity log. No new infrastructure.

## Questions

1. Should a control plane expose "completion truthiness" as an explicit primitive alongside budget?
2. Platform-defined threshold, or per-task / per-tenant configurable?
3. How do we weigh killing one legitimate long wait against missing one OverServe run?
4. Is a cross-framework semantic convention (along the lines of OTel) worth pursuing?

I'm happy to contribute the detector core as a MIT-licensed PR behind an opt-in flag. Feedback on interface constraints is very welcome.
