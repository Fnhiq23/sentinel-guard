# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: Proprietary
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: fd1854a7843769e2

# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: Proprietary
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: PENDING-WATERMARK
"""可插拔判定后端：开源参考实现 vs license 门控的生产后端。

深度融合的架构核心：

  Gateway 不再硬编码 CompletionDetector，而是通过 :func:`load_backend` 选择后端。
  - 无有效 license → ReferenceBackend：公开算法 + 演示阈值（能跑 demo，判不准新攻击）
  - 有有效 license + 签名规则包 → ProductionBackend：注入生产决策数据

克隆者拿到公开仓库，只能得到 ReferenceBackend——算法一样，但决策数据是演示值，
且拿不到服务端签名的生产规则包（无私钥）。这就是"能 clone、判不准"的缺腿设计。

诚实边界：ReferenceBackend 用纯 Python 开源算法，ProductionBackend 也是同一算法
+ 签名规则数据（不做 Cython/Nuitka 编译混淆——Agent 扫描结论：0 用户阶段 ROI 极低，
且验签结果可被模块字典替换，编译强≠授权强）。真正的护城河是决策数据与验真权在服务端。
"""
from __future__ import annotations

from typing import Any, Dict, Optional, Protocol, runtime_checkable

from .detector import CompletionDetector, Verdict
from .providers import GuardEvent
from .rules import effective_rulepack, is_production_rules, to_detector_kwargs, verify_rulepack
from .license import load_local_license, verify_license, features_of


@runtime_checkable
class DecisionBackend(Protocol):
    """判定后端接口。observe 逐条事件返回 Verdict。"""

    def observe(self, event: GuardEvent) -> Verdict: ...

    @property
    def mode(self) -> str: ...


class ReferenceBackend:
    """开源参考后端：完整公开算法 + 演示/公开默认阈值。

    功能完整、可离线演示，但阈值是演示基线，不含生产调优的决策数据。
    """

    def __init__(self, task_text: str = "") -> None:
        self._d = CompletionDetector(task_text)

    def observe(self, event: GuardEvent) -> Verdict:
        return self._d.observe(event)

    @property
    def mode(self) -> str:
        return "reference"


class ProductionBackend:
    """生产后端：license + 签名规则包注入生产决策数据。

    仅当 load_backend 验证通过后才创建；直接实例化也要求传入已验签的 pack。
    """

    def __init__(self, task_text: str, pack: Dict[str, Any]) -> None:
        kw = to_detector_kwargs(pack)
        self._d = CompletionDetector(task_text, **kw)
        self._pack = pack

    def observe(self, event: GuardEvent) -> Verdict:
        return self._d.observe(event)

    @property
    def mode(self) -> str:
        return f"production:{self._pack.get('version', '?')}"


def load_backend(
    task_text: str = "",
    rulepack_envelope: Optional[Dict[str, Any]] = None,
    license_token: Optional[str] = None,
) -> DecisionBackend:
    """工厂：根据 license + 签名规则包选择后端。

    判定顺序（任一失败即降级 ReferenceBackend）：
      1. 本地 license token（环境变量/文件）存在且验签通过；
      2. license 含 production_rules 功能位；
      3. 规则包（传入或服务端签发）验签通过且为 production；
      4. 创建 ProductionBackend。

    fork 无私钥 → 签不出合法 license → 永远只能拿到 ReferenceBackend。
    """
    token = license_token or load_local_license()
    if not token:
        return ReferenceBackend(task_text)

    ok, payload, _ = verify_license(token, require_production=True)
    if not ok or "production_rules" not in features_of(payload):
        return ReferenceBackend(task_text)

    pack_env = rulepack_envelope
    if pack_env is None:
        # 未显式传入时，用服务端运行时注入的规则包自签（服务端路径）
        from .rules import issue_rulepack
        from .trust import TrustRoot

        pack_env = issue_rulepack(TrustRoot())

    if not verify_rulepack(pack_env):
        return ReferenceBackend(task_text)

    return ProductionBackend(task_text, pack_env["pack"])
