<!--
SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
SPDX-License-Identifier: MIT
SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
File-ID: f5676f0e156faebb
-->

<!--
SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
SPDX-License-Identifier: MIT
SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
File-ID: PENDING-WATERMARK
-->

# 深度融合架构 v3：可验证的签发历史（第一性原理 + 终局诚实）

> v3 · 2026-12-01 · 基于三份 Agent 深度扫描（前沿密码工程 / 标准与数据飞轮 / 反克隆博弈论终局审计）综合结论
> 演进：v1 叠加专有文件 → v2 决策数据物理外置 → v3 透明日志（可验证的签发历史）

## 0. 必须先读的终局诚实（v3 新增，最重要）

第三份 Agent 做了尖锐的博弈论终局审计，结论必须原样保留，否则这份文档就是自欺：

> **"你想加的第 N 层锁，只拦得住根本不会成为对手的人；真会抄你的人你一层都拦不住——现在去找第一个愿意为你产品付钱的人。"**

第一性原理推演：
- MIT 已授权任何人修改/闭源/商用（唯一义务是保留版权声明）；
- "代码在用户机器上" ⇒ 任何客户端校验都能被本地 patch（客户端不可信基本定理）；
- OTS 只证明"你先发"，不证明"不能抄"；
- 0 用户时克隆成本≈0、收益≈0——**"不可能复刻"在纯技术层面是伪命题**，不存在技术锁定的纳什均衡。

历史对照的护城河排序：**习惯/网络/数据 > 品牌/渠道 > 技术**。SQLite 靠事实标准+590倍测试代码、curl 靠 47 亿设备的生态位、Cursor/Lovable/Bolt 靠速度+品牌+社区——代码几乎从不居首。

**因此 v3 的定位校准**：透明日志不是"阻止克隆的墙"，而是"让集成方/客户能验真官方凭证的公共设施"——它把信任锚从代码转移到可公开审计的签发历史，让**认真想合规接入的人**有一个可靠依据。对真克隆者，它提高的是"伪造凭证被发现"的概率，不是"复制代码"的难度。这些措施的真实收益在"有真实用户愿意验真"时才兑现——0 用户阶段，最大杠杆永远是找第一批用户。

## 1. 三轮防护的诚实分类（来自终局审计）

| 措施 | 判定 | 理由 |
|---|---|---|
| Ed25519 信任根 | 半真 | 无私钥签不出官方凭证——但这只对"愿意验真的人"有意义 |
| 决策数据外置 | 真（有条件） | 阈值/权重不在公开仓库；但后端可替换，0用户时收益有限 |
| License 门控 | 半真 | 本地校验可绕过；真正价值是体验分层，不是防盗 |
| 服务端判定 | 真 | 算法与状态不出服务端——这是最硬的一层，但需要真实用户/数据才体现价值 |
| OTS 锚定 | 半真 | 证明时间优先权（法律证据），不阻止复制 |
| **透明日志（v3）** | **真（有条件）** | 让集成方可验证"这凭证确由官方签发"；克隆者自签进不了官方签名链 |

## 2. v3 核心：透明日志（Sigstore / Certificate Transparency 思想）

`guard/transparency.py`：append-only Merkle 日志 + Ed25519 签名 checkpoint。

```
所有官方凭证签发（license / rulepack / verdict）
        ↓ append
append-only Merkle 日志（域隔离 SHA256(0x00||entry) / SHA256(0x01||L||R)）
        ↓ checkpoint
签名树头 {size, root, prev_sig, ts} + Ed25519 签名
        ↓ 公开 API
/api/log/checkpoint  /api/log/prove  /api/log/consistency  /api/log/entries
```

**三份 Agent 共识的技术要点**：
- 前沿密码工程 Agent：透明日志可行性 9/10，"克隆者能复制代码，复制不了绑定身份的签发历史——历史才是护城河"；
- 必须同时有 inclusion proof（凭证在日志中）与一致性保证（防 split-view 分叉）——本项目用**签名 checkpoint 链**（`prev_sig` 链接前序 checkpoint）实现，安全等价于 RFC 6962 路径证明，更适合小规模日志；
- 域隔离防第二原像攻击；公开审计端点允许任何人镜像监视。

**安全边界（诚实）**：单运营者日志无共识机制，完整性靠签名 + 外部见证者监视。个人阶段可把关键 checkpoint 额外提交公共 Rekor（`rekor.sigstore.dev`）获得第三方见证（未实施，列为后续）。

## 3. v2 已落地机制（保留）

- 决策数据外置：真实阈值/权重只在服务端运行时从 `SENTINEL_RULEPACK_JSON` 注入，公开文件只有演示默认值
- License 门控：Ed25519 token（tenant/tier/features/exp/nonce），验签→钉公钥→拒demo→有效期→功能位
- 可插拔后端：`load_backend()`，无 license → ReferenceBackend（演示阈值），有 license+签名规则包 → ProductionBackend
- 服务端判定：`/api/cts/decide`，判定状态机在服务端；实测 demo STOP@6 vs 生产 STOP@5
- 能力矩阵：`/api/capabilities` 公开分层边界

## 4. v3 新增：标准占位与数据飞轮（Agent 建议，0 用户阶段最高杠杆）

标准与生态 Agent 的结论：**fork 协议与 adapter 不可避免也不必阻止，不可 fork 的是服务端判定 API、官方 schema registry + 签名 + 版本协商、conformance 认证、数据飞轮、标准地位**。

0 用户阶段可执行：
1. CTS schema 固定 `$id` + 版本化静态托管，用 Ed25519 签名 manifest（复用信任根）——fork 的 schema 无官方签名 → 判定 API 拒收 → 无法互操作
2. adapter 声明 `cts_version`，服务端按 supported 列表协商（仿 MCP 版本协商）
3. CTS-compliant L1/L2/L3 兼容矩阵 + conformance golden 用例，先给 5 个官方 adapter 授级制造从众
4. 数据飞轮种子不靠用户数据：用合成对抗样本生成初始循环模式库；误报 reason code 一键回流；只上传哈希指纹/聚合统计，原始 prompt 不出本地

## 5. 明确不做（Agent 一致结论）

- **TEE / 远程证明（2/10）**：威胁模型错配（防的是不可信平台运营者，而运营者就是你自己），零运维无硬件不可行
- **零知识判定证明（1/10）**：过度工程——真实规则本就在服务端、从不公开，没有隐私对象可证明
- **Cython/Nuitka 编译混淆**：编译强≠授权强（验签结果可被模块字典替换），0 用户 ROI 极低
- **Macaroon/Biscuit capability token（7/10，可选）**：除非有多级委托真实客户，当前 Ed25519 token + 细分 claims 已够

## 6. 导购闭环 + 真正的增长优先级

技术侧：透明日志验真 → 能力矩阵展示分层 → CTS schema/认证占位 → `/subscribe` 承接。

**但按终局审计，0 用户阶段的真正优先级是**：
1. 找到第一个愿意为产品付费的人（验证付费意愿——这是所有护城河的前提）
2. 公开构建（build in public）积累品牌与社区（Cursor/Lovable 的路径）
3. 用合成数据启动循环模式库飞轮
4. 技术锁作为"基础设施"存在即可，不再追加投入

## 7. 部署

生产模式环境变量：`SENTINEL_SIGNING_KEY`（私钥种子）、`SENTINEL_RULEPACK_JSON/FILE`（真实决策数据）、`SENTINEL_TRUST_PUBLIC_KEY`（客户端信任锚）、`SENTINEL_LOG_FILE`（透明日志持久化路径）。缺省降级 demo（签名带 DEMO: 前缀、验真端拒绝）——安全地失败。
