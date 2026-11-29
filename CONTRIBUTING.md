<!--
SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
SPDX-License-Identifier: MIT
SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
File-ID: 89ddbfdd97582882
-->

# 贡献指南

感谢你愿意改进 SENTINEL。本项目处于早期阶段，任何形式的贡献都有价值——报告误报、补充对抗轨迹、改进检测信号、接入新的 Agent 框架。

## 开发环境

```bash
git clone https://github.com/Fnhiq23/sentinel-guard.git
cd sentinel-guard
pip install -r requirements.txt
pip install pytest
PYTHONPATH=. python -m pytest -q tests/
```

服务启动：

```bash
python -m uvicorn app:app --host 0.0.0.0 --port 8000
```

## 我们最需要哪类贡献

按优先级排序：

1. **真实轨迹 + 误报/漏报案例**：如果你在真实 Agent 系统里遇到被误杀的正常等待、或没拦住的轮询陷阱，请附脱敏轨迹开 issue。这是提升检测器质量最宝贵的输入。
2. **新 Provider 适配**：`guard/providers.py` 中的 `Provider` 抽象可接入 OpenAI / Anthropic / LiteLLM / 内部网关。适配层只负责产出统一的 `GuardEvent`。
3. **检测信号与阈值**：`guard/detector.py` 的 7 信号加权是初始版本，欢迎用数据驱动的方式改进。
4. **文档与 RFC 讨论**：`docs/RFC-completion-truthiness.md` 需要社区反馈。

## 提交规范

- Commit message 用 `type: 简述`，如 `feat: 新增 xxx 信号`、`fix: 修复误报`、`docs: 更新 RFC`。
- PR 请关联 issue，说明改动动机、验证方式、对误报率的影响。
- 新增检测逻辑必须附带对应的正负样本测试（良性不应被杀、攻击应被拦）。

## 行为准则

尊重、具体、以证据说话。不要在 issue 中发布推广信息或无关广告。安全漏洞请走 `SECURITY.md` 中的私密渠道，不要公开 issue。

## 许可

贡献即表示你同意以 MIT 协议授权你的改动。
