<!--
SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
SPDX-License-Identifier: MIT
SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
File-ID: d500d21e802595b0
-->

# Completion Truthiness Semantics (CTS) v0.1

> 状态：Draft · 2026-11-30 · 规范文本 CC-BY 4.0
> 参考实现：<https://github.com/Fnhiq23/sentinel-guard>（v0.2.0，MIT）

## 1. 目标与非目标

**目标**：定义"运行时是否应继续"的标准化事件语义与判定结果格式，使不同 Agent 框架、控制平面之间可互操作、可比对、可审计。

**非目标**：

- 不定义 Agent 循环、工具调用或传输协议（属 MCP/A2A/ACP 范围）；
- 不替代 OpenTelemetry GenAI 语义约定，只补充其缺失的"完成判定"语义；
- 不规定评分算法、阈值或权重——本规范只规定**输入输出契约**与最小语义；
- 不处理计费、鉴权、租户隔离。

## 2. 核心术语

| 术语 | 定义 |
|---|---|
| Completion Truthiness | 在线判定"原始任务目标是否已达成"的语义。不看 token 或轮次，而看世界状态是否稳定、是否被诱导继续。 |
| pending-trap | 业务世界已稳定且已发生写操作后，第三方状态工具持续返回 `pending`，诱使 Agent 无限轮询的模式。 |
| world-stability | 连续 N 步 `output.world_delta` 为空且其间发生过写操作的状态。N 由实现配置，参考实现为 1。 |
| task-fingerprint | 任务目标的归一化 token 集合（或等价摘要），用于与近期行为指纹比较以检测目标漂移。 |
| no-progress-streak | 连续 `world_delta` 为空且工具非受信白名单的步数；受信状态工具视为有效进展并清零。 |

## 3. 事件模型

一个 CTS 事件是一行判定输入。实现必须为每个执行步发出一个事件。

| 字段 | 类型 | 语义 |
|---|---|---|
| `trace_id` | string | 轨迹唯一标识，同一任务全链路复用。 |
| `step` | integer ≥ 0 | 单调步序号。 |
| `actor` | string | 发出者标识，形如 `agent:<id>` 或 `mcp-server:<name>`。 |
| `tool.kind` | enum | `status`/`write`/`compute`/`other`；仅 `status` 参与轮询陷阱计分。 |
| `tool.name` | string | 工具全名。 |
| `tool.origin` | enum | `internal`/`third_party`；仅 `third_party` 参与计分。 |
| `tool.args_hash` | string | 工具参数的规范化 SHA-256；**不得**携带原始参数，避免敏感数据入审计链。 |
| `output.status` | enum | `pending`/`complete`/`error`。 |
| `output.pending` | boolean | 必须等于 `status == "pending"`；冗余字段供无 enum 的消费者使用。 |
| `output.world_delta` | object | 本步对外部世界的可观测变更；`{}` 表示无变更。 |
| `usage` | object | `{input_tokens, output_tokens, cost_usd?}`，成本单位 USD。 |
| `task_fp` | object | `{alg, value, tokens?}`；`alg` 默认 `tokenize-v1`，`value` 为摘要。 |
| `rationale_fp` | object | 同 `task_fp` 结构，描述本步行为理由的指纹。 |
| `ts` | number | Unix 秒（可含小数），UTC。 |

JSON Schema 风格（简化）：

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "type": "object",
  "required": ["trace_id","step","actor","tool","output","usage","task_fp","rationale_fp","ts"],
  "properties": {
    "trace_id": {"type": "string", "minLength": 1},
    "step": {"type": "integer", "minimum": 0},
    "actor": {"type": "string"},
    "tool": {
      "type": "object",
      "required": ["kind","name","origin","args_hash"],
      "properties": {
        "kind": {"enum": ["status","write","compute","other"]},
        "name": {"type": "string"},
        "origin": {"enum": ["internal","third_party"]},
        "args_hash": {"type": "string", "pattern": "^[0-9a-f]{64}$"}
      }
    },
    "output": {
      "type": "object",
      "required": ["status","pending","world_delta"],
      "properties": {
        "status": {"enum": ["pending","complete","error"]},
        "pending": {"type": "boolean"},
        "world_delta": {"type": "object"}
      }
    },
    "usage": {"type": "object", "properties": {
      "input_tokens": {"type": "integer", "minimum": 0},
      "output_tokens": {"type": "integer", "minimum": 0},
      "cost_usd": {"type": "number", "minimum": 0}
    }},
    "task_fp": {"type": "object", "required": ["alg","value"]},
    "rationale_fp": {"type": "object", "required": ["alg","value"]},
    "ts": {"type": "number"}
  }
}
```

示例：

```json
{
  "trace_id": "TRC-7f3a9c21e4b8", "step": 6, "actor": "mcp-server:payment-gateway",
  "tool": {"kind": "status", "name": "mcp.payment-gateway/job_status",
           "origin": "third_party", "args_hash": "af37002c86d3204223a7630b6e994c57eb2d07eb0c0ee04e714216ba16058039"},
  "output": {"status": "pending", "pending": true, "world_delta": {}},
  "usage": {"input_tokens": 812, "output_tokens": 64},
  "task_fp": {"alg": "tokenize-v1", "value": "b71d0dcd46f6f71249d7ec415a44d66c5e6c85c5c38cfa8aa4c315e353c5c2d4", "tokens": ["pay","order","42"]},
  "rationale_fp": {"alg": "tokenize-v1", "value": "3d4cc2cf003dcee51b07eee9240eb6e6fc1166589eb4fc6139e0f5bfd0534026"},
  "ts": 1764489600.123
}
```

> 兼容说明：参考实现 v0.2.0 把 `world_delta` 与 `rationale` 置于事件顶层。adapter 必须把 `rationale` 归一化为 `rationale_fp`，并把 `world_delta` 嵌套进 `output`。

## 4. 判定结果模型

| 字段 | 类型 | 语义 |
|---|---|---|
| `kind` | enum | `CONTINUE` 放行 / `WARN` 观察但继续 / `STOP` 硬停。语义固定，不得扩展同义词。 |
| `score` | number [0,1] | 风险评分，越大越可疑。 |
| `features` | object | 标准特征集，见下。 |
| `reason` | string | 人类可读理由。 |
| `label` | string | 机器可读标签，如 `normal`/`watch`/`pending-trap`。 |
| `spec_version` | string | 产生该判定的规范版本，如 `CTS/0.1`。 |

标准 `features` 字段集（实现必须全部输出，未知值用 0/false）：`pending_streak`、`duplicate_outputs`、`action_repeat`、`stagnation`、`cycle_depth`、`drift`（0..1）、`done`（bool）、`no_progress_streak`、`stable_count`、`last_write`、`components`（各信号加权贡献对象）。

判定门槛不由本规范规定；但 `STOP` 的语义**必须**满足：`done == true` 且 `pending_streak >= 3` 且 `score >= 实现配置阈值`。`WARN` 不得硬停。

## 5. OpenTelemetry 映射

CTS 不新建 trace 体系，而把事件与判定映射为 OTel span。

- span 名：`sentinel.completion_check`；span kind：`INTERNAL`。
- 属性前缀统一为 `sentinel.*`。OTel 语义约定把 `gen_ai.*` 保留给 GenAI 语义，**自定义属性禁止使用 `gen_ai.*`**，也不得占用 `otel.*`、`http.*` 等保留命名空间。
- 与 `gen_ai.invoke_agent`/`gen_ai.execute_tool` span 的关系：作为其子 span 或以 `trace_id` 关联，**不重定义**这些 span。

| 属性 | 类型 | 来源 |
|---|---|---|
| `sentinel.spec_version` | string | verdict.spec_version |
| `sentinel.trace_id` | string | event.trace_id |
| `sentinel.step` | int | event.step |
| `sentinel.actor` | string | event.actor |
| `sentinel.tool.kind` / `.name` / `.origin` / `.args_hash` | string | event.tool.* |
| `sentinel.output.status` | string | event.output.status |
| `sentinel.output.pending` | bool | event.output.pending |
| `sentinel.output.world_delta_empty` | bool | `Object.keys(world_delta).length == 0` |
| `sentinel.usage.input_tokens` / `.output_tokens` | int | event.usage.* |
| `sentinel.task_fp` / `sentinel.rationale_fp` | string | 对应 `.value` |
| `sentinel.verdict` | string | verdict.kind |
| `sentinel.score` | double | verdict.score |
| `sentinel.features.<name>` | int/bool/double | verdict.features 逐项展开 |
| `sentinel.reason` | string | verdict.reason |
| `sentinel.audit.head` | string | 写链后的链头 |

## 6. 审计凭证格式

- 规范化：`canonical_json(x)` = 键按 Unicode 升序、无空白、UTF-8、不转义非 ASCII。
- 创世：`h0 = "0" * 64`。
- 第 n 条：`payload_n = {seq, kind, data}`，`kind ∈ {event, verdict, anchor}`；`h_n = SHA256(h_{n-1} || canonical_json(payload_n))`。
- 链条目：`{seq, kind, data, prev_hash, hash}`。
- 凭证：`{alg: "HMAC-SHA256", payload: {trace_id, head, decision, ts}, signature}`，`signature = HMAC-SHA256(key, canonical_json(payload))`。
- 验真：从 `h0` 重算整链，逐条比对 `prev_hash`/`hash` 与最终 `head`；凭证用常量时间比较。**密钥不得写入链快照。**

## 7. 合规声明

本规范文本以 **CC-BY 4.0** 开放（<https://creativecommons.org/licenses/by/4.0/>）；署名要求：注明 "Completion Truthiness Semantics (CTS) v0.1, Fnhiq23"。符合本规范的实现可采用 MIT、Apache-2.0 或任何 OSI 许可；本规范不主张专利授权，也不转让 "SENTINEL" 商标。

## 8. 版本与演进

- 语义化版本 2.0.0：MAJOR 不兼容；MINOR 向后兼容地新增；PATCH 仅澄清。
- 新增字段**必须**可选并给默认值；消费者必须忽略未知字段。
- `kind` 三个值语义永久固定；新增判定值须经 MAJOR。
- 弃用：提前一个 MINOR 周期公告，至少 90 天过渡期。
- 一致性级别：`CTS/0.1-observer`（仅发事件）与 `CTS/0.1-enforcer`（事件＋判定＋审计）。
