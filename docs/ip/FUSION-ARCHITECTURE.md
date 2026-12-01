<!--
SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
SPDX-License-Identifier: MIT
SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
File-ID: 64f2dfdc85d59d6b
-->

<!--
SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
SPDX-License-Identifier: MIT
SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
File-ID: PENDING-WATERMARK
-->

# 深度融合架构 v2：算法开源、决策数据闭源（第一性原理设计）

> v2 · 2026-12-01 · 基于三份 Agent 深度扫描（代码架构 / License与黑产 / CTS协议）综合结论
> v1 的教训：把"生产规则包"硬编码在公开 `rules.py` 里是错的——公开文件不构成商业秘密，克隆者能复刻出几乎相同判定。v2 物理修正了这一点。

## 1. 第一性原理：什么真正不可复制

> **模式 = 可验真的信任 × 持续更新的决策数据 × 服务端判定状态 × 责任主体**

三个 Agent 的终局结论一致：

| Agent | 铁律 |
|---|---|
| 代码架构 | "标记闭源"≠"保密"；公开文件不构成商业秘密。**决策数据必须物理移出公开仓库** |
| License/黑产 | 客户端没有绝对安全（验签结果可被模块字典替换）；**编译混淆是错觉**，护城河是"持续签名规则更新 + 托管验真" |
| CTS 协议 | 采集事件天然失真（args 只剩 hash、目标只剩指纹），**生产判定必须回到有原始数据的服务端** |

推演结论：**没有任何客户端技术能阻止复制**（MIT 已授权、代码在用户机器上）。唯一成立的护城河是把**决策数据 + 判定状态 + 验真权**放在服务端，开源层只留"能跑但判不准"的参考实现。

## 2. v2 架构（已落地）

```
公开仓库（获客/信任/标准）             服务端（价值捕获/护城河）
───────────────────────────           ─────────────────────────────
detector.py  完整公开算法              运行时环境变量 SENTINEL_RULEPACK_JSON
simhash/jaccard/8信号加权               → 真实决策数据（阈值/权重/白名单/模式库）
gateway.py   可插拔判定入口              → 永不写入仓库/清单/公开产物
decision.py  ReferenceBackend(演示阈值)   ProductionBackend（license门控+签名规则注入）
license.py   公钥验签（无私钥）            Ed25519 私钥签发 license / 规则包 / verdict_ref
cts/         采集+本地provisional         POST /api/cts/decide 持有判定状态
web/*        演示台                      托管审计链 / 验真 / 合规凭证
tools/watermark.py  水印+merkle           OpenTimestamps 优先权锚定
```

**"缺腿"设计**：克隆者 clone 后得到 `ReferenceBackend`——算法完整、能跑 demo，但阈值是演示基线（stop=0.65 / pending_limit=3），且拿不到服务端签名的生产规则（无私钥签不出 license）。实测同一 overserve 轨迹：演示版 STOP@6，生产版（pending_limit=2）STOP@5——**判得慢一拍、漏判新攻击、无法验真**。

## 3. 四个核心机制（代码已实现）

### 3.1 决策数据物理外置（`guard/rules.py`）
- 公开文件只有 `DEMO_DEFAULTS`（=演示值，与 detector 默认一致）
- 真实规则包只在服务端运行时从 `SENTINEL_RULEPACK_JSON` / `_FILE` 读取
- `is_production_rules()` 判定是否加载了真实数据；`/api/capabilities` 对外暴露状态
- 签名规则包 `mode` 字段：无私钥或无真实数据时为 `demo`，验真端拒绝

### 3.2 License 门控（`guard/license.py`）
- token = `base64url(canonical JSON) + "." + Ed25519签名`
- payload: `kind/v/tenant/tier/features[]/iat/exp/ruleset_ver/nonce/iss`
- 验证链：验签 → 钉住公钥 → 拒 DEMO → 有效期（含防时钟回拨）→ 功能位
- 能防：伪造、改到期、跨租户、改功能位、轻度回拨；**不能防**：root 改分支/删状态/时区欺诈（诚实边界，需 TEE 才根治）

### 3.3 可插拔后端（`guard/decision.py`）
- `DecisionBackend` Protocol：`observe(event) -> Verdict` + `mode`
- `load_backend(task, rulepack, license)`：license 验签 + 功能位 + 规则包验签任一失败 → `ReferenceBackend`
- `gateway.py` 判定入口改为 `load_backend()`，向后兼容（默认 ReferenceBackend）

### 3.4 服务端判定（`POST /api/cts/decide`）— Phase 1
- 接收原始 `GuardEvent` 序列（而非失真的 CTS 事件——生产判定需要原始 args/rationale）
- 服务端持有判定状态机 + 生产规则，返回带 Ed25519 签名的 `verdict_ref`
- fork 的客户端能采集，但判定状态与验真权留在这里

**Phase 1 边界（诚实）**：当前实现是"独立的服务端判定端点"，CTS 事件 schema 仍是 v0.1（5 个 adapter 依赖它，改 schema 会破坏"本地 STOP 即阻断"语义）。完整 CTS v0.2（`state_ref`/`verdict_ref`/`client_sig` 字段、采集与判定分离、provisional vs verified）为 **Phase 2 规划**，需双版本共存迁移。Phase 1 已实现"判定状态可留在服务端"的核心能力，但适配器层尚未强制走服务端。

## 4. 为什么不走编译混淆（诚实取舍）

Agent 扫描给出真实案例：Nuitka 商业软件被逆向时"源码还原失败"，但验签结果通过模块字典调用可被替换；pyarmor+pyinstaller 被一键还原。结论：**编译强 ≠ 授权强**。个人开发者 0 用户阶段，编译混淆 ROI 极低、还需多平台 wheel。所以本项目选择：**算法全公开（可审计、占标准）+ 决策数据服务端化**。

## 5. 导购闭环（开源 → 托管）

1. `/api/capabilities` 公开能力分层矩阵——边界写死（避免 open-core"诱饵"指责）
2. 开源版判不准新攻击 → 文档/演示提示"需云端规则 v2026.12 → 升级"
3. CTS 规范引用官方 `/api/trust/verify`、`/api/cts/decide`——第三方要验真/正式判定必须回服务端
4. `/subscribe` 订阅页承接转化

## 6. 部署生产模式的步骤

```bash
# 1) 生成并离线保管 Ed25519 私钥种子
openssl rand -hex 32

# 2) 准备生产规则包 JSON（真实决策数据，不入库）
#    写入服务器安全位置，例如 /secure/sentinel-rules.json

# 3) 部署时注入环境变量（仅服务端）
export SENTINEL_SIGNING_KEY=<私钥种子>
export SENTINEL_RULEPACK_FILE=/secure/sentinel-rules.json
export SENTINEL_TRUST_PUBLIC_KEY=<对应公钥>
# 客户端 license 通过 SENTINEL_LICENSE / SENTINEL_LICENSE_FILE 注入
```

未设置时自动降级 demo 模式（签名带 `DEMO:` 前缀、验真端拒绝）——**安全地失败**，不会误发可被当作官方的凭证。

## 7. 剩余法律动作（需主体/预算，当前不执行）

商标（NICE 9/42，见 `TRADEMARK-SEARCH.md`）、软著登记、专利防御布局、商业秘密的制度性保密措施（权限分级+日志+NDA）。0 用户阶段优先验证付费转化，不打官司。
