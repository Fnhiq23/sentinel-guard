<!--
SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
SPDX-License-Identifier: MIT
SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
File-ID: 1d56b72dacc1f780
-->

# Value-driven issue reply templates

Rule first: these are for *responding to an existing issue with a useful technical observation*, not for advertising. Never pitch a paid product, never post donation/payment links, and never open a new issue just to drop a link. If the reply doesn't stand on its own as helpful without the link, don't post it. When you do share a link, disclose your relationship to it in one short line.

Each template uses three beats: **empathy → technical insight → optional PoC link**. The link is optional; omit it whenever it doesn't add value.

## Template 1 — "agent runaway cost / infinite loop"

**Empathy:** "I've hit this too — the loop is often not a reasoning failure, but the agent trusting a status tool that never flips to done."

**Insight:** "Worth checking whether the tool is third-party and whether the world state already changed: if a write happened and the only thing still changing is the `pending` field, a budget cap won't help, because the run is still inside budget. Counting consecutive pending states plus output repetition (simhash) catches this class much earlier than a spend threshold. OverServe (arXiv:2611.14808) reports 0/22 alerts across five MCP scanners and up to 93.88× request amplification."

**Optional PoC:** "I prototyped an online completion check that stops this at step 6 while passing benign runs in 4 steps: https://github.com/Fnhiq23/sentinel-guard (MIT, I built it). Happy to share the signal details if useful — no need to adopt anything."

## Template 2 — "budget hard stop not working / still billed after cap"

**Empathy:** "That's a frustrating one — a hard stop should be the last line of defense, not something you have to babysit."

**Insight:** "One likely cause: the amplification happens *before* the cap is reached. If a tool returns real-but-pending states, every check is a legitimate billed call, so the cap sees normal spend until it's too late. A guard that asks 'is the task actually done yet?' is orthogonal to 'is there budget left?' — the two belong in separate layers."

**Optional PoC:** "I wrote up a small reproducer for that separation: https://github.com/Fnhiq23/sentinel-guard (MIT; 17.7× amplification blocked on a mock, $0.8299 → $0.0469). Take it or leave it."

## Template 3 — attaching a PoC without violating GitHub ToS

**Empathy:** "Happy to add a concrete reproducer if it helps triage."

**Insight:** "Describe the mechanism and the measurement first, in the issue's own language — the reader should get value even if they never click. Then, if you have a relevant artifact, link it once with context: what it does, its license (MIT), and your relationship to it. Respect maintainers who ask you to move to Discussions or stop posting."

**Optional PoC:** "Trace viewer / demo (no signup, not a product pitch): https://a76652e4e46f3005f.app.workbuddy.host/?sharecode=GHCUDXGJQZ"

## Do / Don't

- **Do** answer the actual question first and link second.
- **Do** disclose affiliation ("I built this") and state the license.
- **Do** tailor each reply to the specific issue; don't mass-post identical text.
- **Don't** solicit, promote a paid tier, or post donation/payment links in issues.
- **Don't** imply a PoC is production-proven; say what was and wasn't measured.
- **Don't** keep replying after a maintainer asks you to stop.
