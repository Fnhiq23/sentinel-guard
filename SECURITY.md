<!--
SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
SPDX-License-Identifier: MIT
SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
File-ID: 7c9a74eab20c5f2c
-->

# 安全政策

## 报告漏洞

如果你发现 SENTINEL 本身的安全问题（例如可绕过检测、伪造审计凭证、拒绝服务等），**请不要公开 issue**，而是通过以下方式私密报告：

- 邮箱：80306495@qq.com
- 主题格式：`[SECURITY] SENTINEL <简短描述>`

请提供：复现步骤、影响范围、PoC（如有）。我们会在确认后尽快修复并致谢。

## 支持版本

| 版本 | 是否维护 |
|---|---|
| main (0.4.x) | ✅  actively maintained |

## 威胁模型说明

SENTINEL 是**防护层**，不是安全边界本身。当前版本针对的是**成本放大 / 轮询陷阱**（OverServe 类攻击），并且：

- 审计 hash-chain 使用内置 demo HMAC key，**生产部署必须通过 `secret_key` 参数替换为你自己的密钥**；
- 恶意 Agent 若控制了你自托管的 SENTINEL 进程本身，可绕过一切防护——请用进程隔离 + 最小权限运行；
- 检测器存在误报可能，默认阈值 `0.65` 需按你的真实流量调优。

## 已知限制

- 判定基于语义信号启发式，非形式化证明；对抗性攻击者若刻意规避特定信号，可能降低检出率。
- 演示用 `MockProvider` 内置两条脚本化轨迹，不代表真实负载；真实接入需配置 `guard/real_providers.py` 的 OpenAI 兼容 / LiteLLM 端点，并校准 `guard/prices.json` 的定价与实际账单一致。
