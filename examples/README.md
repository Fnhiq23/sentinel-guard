<!--
SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
SPDX-License-Identifier: MIT
SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
File-ID: 28f76aac200ce1ac
-->

# CTS 生态接入示例

> Completion Truthiness Semantics (CTS) v0.1 · 参考实现 `cts/` · 规范：<https://github.com/Fnhiq23/sentinel-guard/blob/main/docs/infrastructure/CTS-SPEC.md>

## 协议是框架无关的

CTS 只约定**一行判定输入**（`CTSEvent`）和**一个判定输出**（`CTSVerdict`），不规定 Agent 循环、工具调用或传输方式。因此它不绑定任何框架：只要能把框架的原生事件归一化成 `CTSEvent`，就能接入同一套判定与观测链路。

一行接入（适配器已注册时）：

```python
from cts import emit, to_otel_span, export_otlp_json

event, verdict = emit("<框架名>", raw_event, detector)  # 一行：归一化 + 判定
span = to_otel_span(event, verdict)                     # 映射为 OTel span
payload = export_otlp_json([span])                      # 生成 OTLP/HTTP JSON，交给 Collector
```

- `emit(name, raw, detector=None)`：从注册表取适配器 `ingest` → 可选 `detector.observe` → 返回 `(CTSEvent, CTSVerdict | None)`。传 `None` 即 observer 模式（只发事件，不判定）。
- 自定义适配器：继承 `CTSAdapter`，实现 `ingest(raw_event) -> CTSEvent` 与 `capabilities() -> dict`，再 `register(name, adapter)` 即可。SDK 默认已注册 `guard`（`GuardEventAdapter`，吃 `GuardEvent` 或其 `to_dict()`）。
- 原生事件里没有的字段用默认值补齐；原始工具参数只保留 `args_hash`，不进审计链；`validate_cts_event(event.to_dict())` 可在发事件前自检。

## 示例清单与接入成本

| 示例 | 框架 / 位置 | 接入方式 | 成本 |
|---|---|---|---|
| [`adapter_paperclip.py`](adapter_paperclip.py) | paperclip 控制平面：heartbeat / activity hook | 注册 `paperclip` 适配器，在 activity 回调里 `emit` | **一行**（hook 内） |
| [`adapter_crewai.py`](adapter_crewai.py) | CrewAI：包装 tool 调用 | 注册 `crewai` 适配器，在 tool 调用前后各 `emit` 一次 | **几行**（一处装饰器） |
| [`adapter_autogen.py`](adapter_autogen.py) | AutoGen：事件 hook | 注册 `autogen` 适配器，在 `event hook` 回调里 `emit` | **一行**（hook 内） |
| [`adapter_langgraph.py`](adapter_langgraph.py) | LangGraph：节点前后 | 注册 `langgraph` 适配器，节点 wrapper 前后各 `emit` | **几行**（节点包装） |
| [`adapter_mcp.py`](adapter_mcp.py) | MCP 网关：`tools/call` 代理 | 注册 `mcp` 适配器，代理转发前 `emit`，`STOP` 则拦截 | **几行**（代理层） |

每个文件都是独立、可直接运行的最小示例：

```bash
python examples/adapter_paperclip.py
python examples/adapter_crewai.py
python examples/adapter_autogen.py
python examples/adapter_langgraph.py
python examples/adapter_mcp.py
```

框架 SDK 未安装也能跑：示例中的框架原生事件用 `dict` 模拟，并明确标注"伪代码示意，需替换原生事件源"；**CTS 侧调用全部是 `cts` 包的真实公共 API**（`CTSEvent`、`CTSAdapter`、`from_guard_event`、`register`、`emit`、`to_otel_span`、`export_otlp_json`、`PROTOCOL_VERSION` 等）。示例只在本机生成数据，不发起任何网络请求。

## 中立性与与 OTel 的互补

- **不重复造协议**：MCP / A2A / ACP 解决"怎么连、怎么发现、怎么会话"，默认工具说 `pending` 就是没完成；CTS 只补一层"运行时该不该继续"的语义，不与连接层竞争。
- **不占用 OTel 命名空间**：判定映射为 span `sentinel.completion_check`，属性统一 `sentinel.*`；不定义 `gen_ai.*`，也不重定义 `gen_ai.invoke_agent` / `gen_ai.execute_tool`，而是作为子 span 或以 `trace_id` 关联。OpenTelemetry GenAI semconv 仍处 Development，尚无完成判定语义，CTS 正是这块互补层。
- **判定契约中立**：`kind` 固定 `CONTINUE` / `WARN` / `STOP` 三值，规范不规定算法与阈值；任何框架可用自己的 detector，也可只做 observer。
- **治理中立**：规范 CC-BY 4.0，实现 MIT；欢迎 co-maintainer 与跨框架工作组，见 [`docs/infrastructure/GOVERNANCE.md`](../docs/infrastructure/GOVERNANCE.md)。

协议文档站：<https://a76652e4e46f3005f.app.workbuddy.host/?sharecode=GHCUDXGJQZ> · 仓库：<https://github.com/Fnhiq23/sentinel-guard> · 联系：80306495@qq.com
