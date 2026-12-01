<!--
SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
SPDX-License-Identifier: MIT
SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
File-ID: 6838f5909795e94e
-->

<!--
SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
SPDX-License-Identifier: MIT
SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
File-ID: PENDING-WATERMARK
-->

# 融合架构：开源门面 + 专有核心（第一性原理设计）

> v1 · 2026-12-01 · 基于三份 Agent 深度扫描（IP 法律 / 竞品全网 / 资产审计）综合结论

## 1. 第一性原理：模式 ≠ 代码

克隆者能复制的是**代码**（MIT 已合法授权），复制不了的是：

> **模式 = 信任 × 持续交付 × 责任主体 × 网络效应**

- **信任**：Ed25519 签名凭证——算法可抄，私钥抄不走；公钥验真使伪造凭证立刻暴露。
- **持续交付**：生产规则包按攻击样本迭代，克隆者拿到的是静态快照。
- **责任主体**：托管审计链 + 合规报告需要真实主体背书。
- **网络效应**：CTS 协议作为事实标准，接入越多、模式库越准。

纯开源挡不住克隆（已授权且 0 用户）；纯闭源杀死获客（安全工具靠可审计建信任，0 用户下改许可必翻车——Elastic/Redis/MongoDB 都是先有生态才改，且都被 fork）。**所以必须融合。**

## 2. 三条 Agent 证据链的交叉结论

| Agent | 关键结论 |
|---|---|
| IP 法律 | 著作权自动取得、软著登记免费；商业秘密三要件中"保密措施"最关键（指导案例 264：不设权限=不构秘密）；广知院 2025-10 判 GPL 为附解除条件合同赔 50 万——**切勿在 MIT 上叠保留条款**；主推分层双许可 |
| 竞品全网 | Langfuse 把 tracing 全 MIT、只把 SCIM/审计日志/RBAC 商业授权→被 ClickHouse 收购；直接威胁 LoopGuard（MIT/Go，2026.7）已出现；0 用户全私有=自断获客 |
| 资产审计 | 现有 HMAC 密钥硬编码 `sentinel-demo-hmac-key-v1` 可伪造；merkle root 无外部锚定可事后倒签；商标专利均未注册 |

## 3. 架构分层（现状）

```
开源仓库（获客/信任/标准）          专有服务端（价值捕获/护城河）
─────────────────────────────      ─────────────────────────────
guard/detector.py  算法骨架         guard/trust.py    Ed25519 私钥签名
guard/gateway.py   编排              guard/rules.py    生产规则包 v2026.12+
guard/policy.py    策略接口          SENTINEL_SIGNING_KEY 环境变量（不入库）
cts/*              CTS 协议          OpenTimestamps   优先权时间锚定
examples/*         接入示例          托管审计链/验真 API
web/*              演示台
tools/watermark.py 水印/merkle
```

**故意留的"缺腿"**：开源 detector 自带**演示阈值**（stop=0.65）；生产精度阈值（0.58）、信号权重、状态工具白名单、攻击模式库**只在服务端规则包里**，且经签名。克隆者跑演示可以，做生产会漏判，且拿不到签名更新。

## 4. 导购闭环（开源 → 托管）

1. 开源版命中新攻击模式但用演示阈值漏判时，提示"需云端规则 v2026.12 → 升级托管版"。
2. CTS 规范引用官方验真端点 `/api/trust/verify`——第三方实现要验真就得回到服务端。
3. merkle root 发布到 OpenTimestamps，完整清单 + 签名留服务端。
4. 文档/演示台的订阅 CTA 导向 `/subscribe`。

## 5. 信任根实现（已落地）

- `guard/trust.py`：`TrustRoot` 类，Ed25519 签发/验真。私钥从 `SENTINEL_SIGNING_KEY` 或 `SENTINEL_KEY_FILE` 读取，**不入库**；缺省 demo 模式的签名带 `DEMO:` 前缀，公开验真端一律拒绝。
- `guard/rules.py`：生产规则包签发/验真，`to_policy_kwargs()` 可直接驱动开源 detector。
- 服务端 API：`/api/trust/public-key`（公钥）、`/api/rules/current`（签名规则包）、`/api/trust/verify`（公开验真）、`/api/ip/seal`（merkle 签名凭证）。
- `PROVENANCE-ANCHOR.json` + `.ots`：merkle root 的 OpenTimestamps 真实日历锚定。

## 6. 部署私钥指引（生产）

```bash
# 生成私钥种子（仅一次，妥善离线保管，绝不提交仓库）
openssl rand -hex 32

# 部署时通过环境变量注入（不要写进代码/文件）
export SENTINEL_SIGNING_KEY=<上一步输出的64位hex>
```

若未设置，服务自动进入 demo 模式，所有签名带 `DEMO:` 前缀、公开验真端拒绝——**安全地失败**，不会误发可被当作官方的凭证。

## 7. 剩余法律动作（需主体/预算，当前不执行）

- 商标：SENTINEL guard 整体 + 防御标，NICE 9/42 类检索与申请（见 `TRADEMARK-SEARCH.md`）。
- 软著登记：官费已免，可自行申请作为维权初步证据。
- 专利：仅防御性布局，个人成本过高，暂缓。
- 商业秘密：生产规则包、客户名单落实权限分级 + 访问日志 + NDA + 密级标识（法律要件）。
