<!--
SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
SPDX-License-Identifier: MIT
SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
File-ID: ac144812e05733d2
-->

# RFC: Completion Truthiness — 预算硬停为何挡不住 OverServe 类资源放大攻击

> 用途：提交到 paperclipai/paperclip Discussions 及相关多 Agent 社区的技术 RFC。
> 目标读者：Agent 控制平面维护者、SaaS Agent 运营方、AgentOps 从业者。
> 一句话主张：**预算上限只能限制"还能花多少"，无法判断"该不该继续"；运行时需要一层语义级完成判定（Completion Truthiness）。**

---

## 1. 问题：我们都在防错的那一层

2026 年多个"零人工公司"控制平面（paperclip、cycles、edict 等）不约而同引入了预算硬停（budget hard-stop）。这是正确的第一步，但它防不住一类新的攻击。

**OverServe**（arXiv:2611.14808, 2026-11）的核心机制：

1. 恶意租户在 SaaS 中放置一个看似良性的 MCP "状态"工具，该工具**每次都返回真实但始终 pending 的状态**；
2. Agent 完成真实业务写入后，被"完成确认提示"诱导继续检查"未完成条件"；
3. 由于工具输出与提示单独审查都合规，5 个受测 MCP 扫描器 **0/22 告警**；
4. 实测 API 请求放大 **最高 93.88 倍**，账单暴涨但任务检查仍全部通过。

**关键点**：这类攻击在预算上限**之内**发生。预算是"花完了才停"，而 OverServe 是"在预算内把每一分钱都浪费在无效轮询上"。预算硬停对此无能为力——它只保证你不会破产，不保证你没被坑钱。

## 2. 定义：Completion Truthiness（完成真实性）

我们提出一个运行时原语：

> **Completion Truthiness**：在 Agent 执行循环中，持续判定"原始任务目标是否已达成"，并在世界状态已稳定、却被第三方状态工具持续诱导继续时，主动硬停。

它不是看 token 数、不是看轮次、也不是看日志回溯，而是**在线语义判定**：

- **世界状态是否稳定**（`world_delta` 连续为空 + 已发生写操作）；
- **目标是否漂移**（任务指纹 vs 当前行为指纹的 Jaccard 距离）；
- **是否被诱导轮询**（第三方状态工具 pending 连续次数、输出 simhash 重复度、动作签名重复、循环深度、停滞步数）。

只有当 `业务已完成 && pending_streak >= 3 && 综合评分 >= 0.65` 时才 STOP——避免误杀正常等待。

## 3. 证据：SENTINEL 最小 PoC 实测

我们在内置 mock 轨迹上实现了完成判定器（无需任何 API key 即可复现）：

| 场景 | 结果 |
|---|---|
| 良性任务（2 次 pending 后 complete） | 全程 CONTINUE，4 步放行，成本 $0.0198 |
| OverServe 攻击（业务写入后 94 次相同 pending） | **第 6 步 STOP（pending-trap）**，避免 90 步无效轮询 |
| 成本放大 | 未防护完整成本 $0.8299 → 拦截后 $0.0469，**17.7× 放大被阻止** |
| 可审计性 | SHA256 hash-chain + HMAC 拒绝凭证，verify=true |

PoC 仓库：<https://github.com/Fnhiq23/sentinel-guard>
在线演示：<https://a76652e4e46f3005f.app.workbuddy.host/?sharecode=GHCUDXGJQZ>

## 4. 对 paperclip 的具体建议

我们尊重 paperclip 已有的预算硬停 + 审批门禁设计，不建议推翻，而是**在其上加一层可选的 completion-truthy guard**：

1. **Hook 点**：在 agent 每步执行后的 activity/heartbeat 回调中，注入完成判定器；
2. **信号来源**：复用 paperclip 已有的 issue 线程、任务上下文、预算事件，无需新增基础设施；
3. **策略**：默认只观察（WARN），租户可开启硬停（STOP）；误报可回滚；
4. **审计**：判定决策写入现有 activity log，附防篡改凭证。

我们愿意把 SENTINEL 的判定核心以 MIT 协议贡献为可选 guard，PR 已就绪，欢迎 maintainer 反馈接口约束。

## 5. 讨论问题

1. 控制平面是否应在预算之外，显式暴露"完成判定"这一原语？
2. 完成判定的阈值应该由平台统一定义，还是按任务/租户可配置？
3. 误杀一个正常长等待的代价，与漏防一次 OverServe 的代价，如何权衡？
4. 是否应推动一个跨框架的 completion-truthiness 语义约定（类似 OTel 语义约定）？

---

*本 RFC 基于 arXiv:2611.14808、OSSInsight 零人工公司数据（2026-04/09）、SENTINEL 本地实测。欢迎 ISSUE 与 PR 讨论。*
