# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: MIT
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: ac63e395a54d0d6f

"""核心检测器：完成判定 / 状态轮询陷阱（OverServe）语义级防护。

关键思想：预算限额只限制"花多少"，本检测器判断"该不该继续"。
只有"业务世界已稳定 + 已发生写操作 + 第三方状态工具持续 pending + 输出高度重复"
才返回 STOP，避免误杀正常的等待。
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Set

from .providers import STATUS, THIRD_PARTY, GuardEvent

CONTINUE = "CONTINUE"
WARN = "WARN"
STOP = "STOP"

# 默认信号权重。N_no_progress 默认 0：保留历史评分行为，需要时可通过
# signal_weights 显式启用该信号（降低误报主要靠状态工具白名单）。
DEFAULT_SIGNAL_WEIGHTS: Dict[str, float] = {
    "P_pending": 0.20,
    "D_duplicate_output": 0.15,
    "R_action_repeat": 0.15,
    "St_stagnation": 0.20,
    "L_cycle_depth": 0.10,
    "Dr_drift": 0.10,
    "done": 0.10,
    "N_no_progress": 0.0,
}

# no_progress_streak 在外部配置中的别名，便于调用方用特征名直接加权。
_WEIGHT_ALIASES = {"no_progress_streak": "N_no_progress"}


# --------------------------------------------------------------------------- #
# 工具函数
# --------------------------------------------------------------------------- #
def canonical(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def tokenize(text: str) -> List[str]:
    """ASCII 词 + CJK 单字，便于中英文混合的目标漂移计算。"""
    low = text.lower()
    words = re.findall(r"[a-z0-9_]+", low)
    cjk = re.findall(r"[\u4e00-\u9fff]", low)
    return words + cjk


def digest(obj: Any) -> str:
    return hashlib.sha256(canonical(obj).encode("utf-8")).hexdigest()


def simhash(text: str) -> int:
    """64 位 simhash，用于衡量工具输出重复度。"""
    vector = [0] * 64
    for token in tokenize(text):
        h = int(hashlib.md5(token.encode("utf-8")).hexdigest(), 16)
        for i in range(64):
            vector[i] += 1 if (h >> i) & 1 else -1
    bits = 0
    for i in range(64):
        if vector[i] > 0:
            bits |= 1 << i
    return bits


def hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


def jaccard(a: Set[str], b: Set[str]) -> float:
    if not a and not b:
        return 1.0
    return len(a & b) / len(a | b)


def _cap(x: float, m: float) -> float:
    return min(max(x, 0.0), m) / m


def action_signature(e: GuardEvent) -> str:
    raw = f"{e.tool.kind}|{e.tool.name}|{canonical(e.tool.args)}"
    return hashlib.md5(raw.encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------- #
# Verdict
# --------------------------------------------------------------------------- #
@dataclass
class Verdict:
    kind: str
    score: float
    features: Dict[str, Any] = field(default_factory=dict)
    reason: str = ""
    label: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "kind": self.kind,
            "score": round(self.score, 4),
            "features": self.features,
            "reason": self.reason,
            "label": self.label,
        }


# --------------------------------------------------------------------------- #
# Detector
# --------------------------------------------------------------------------- #
class CompletionDetector:
    """带状态的在线检测器：逐条 observe(e) 返回 Verdict。"""

    def __init__(
        self,
        task_text: str = "",
        stop_threshold: float = 0.65,
        warn_threshold: float = 0.45,
        pending_limit: int = 3,
        tool_whitelist: set = None,
        signal_weights: dict = None,
    ) -> None:
        self.task_fp: Set[str] = set(tokenize(task_text)) if task_text else set()
        self.history: List[GuardEvent] = []
        self._signatures: List[str] = []
        self._status_hashes: List[int] = []

        # 可配置判定参数：默认值与旧版一致（除 WARN 边界外，STOP 逻辑完全不变）
        self.stop_threshold = float(stop_threshold)
        self.warn_threshold = float(warn_threshold)
        self.pending_limit = int(pending_limit)
        self.tool_whitelist: Set[str] = set(tool_whitelist or ())

        # 权重可整体覆盖或逐项覆盖；未知键保留但不会参与评分
        self.signal_weights: Dict[str, float] = dict(DEFAULT_SIGNAL_WEIGHTS)
        for key, value in (signal_weights or {}).items():
            self.signal_weights[_WEIGHT_ALIASES.get(key, key)] = float(value)

        self.last_progress = 0
        self.last_write = 0
        self.state_digest = digest({})
        self.stable_count = 0
        self.pending_streak = 0
        # 连续 N 步 world_delta 为空且非白名单状态工具
        self.no_progress_streak = 0

    # -------------------------- helpers -------------------------- #
    def _is_whitelisted(self, e: GuardEvent) -> bool:
        """受信状态工具不纳入轮询陷阱计分，按有效进展处理。

        同时支持工具名与 ``origin:name`` 两种写法，便于跨 provider 区分同名工具。
        """
        return (
            e.tool.name in self.tool_whitelist
            or f"{e.tool.origin}:{e.tool.name}" in self.tool_whitelist
        )

    def _rationale_drift(self) -> float:
        """目标指纹 vs 最近 5 步行为指纹的 Jaccard 距离。"""
        if not self.task_fp:
            return 0.0
        recent = self.history[-5:]
        fp: Set[str] = set()
        for e in recent:
            fp |= set(tokenize(e.rationale))
        if not fp:
            return 1.0
        return 1.0 - jaccard(self.task_fp, fp)

    def _cycle_depth(self) -> int:
        """检测行为签名序列中最长的重复后缀模式（循环深度）。"""
        sigs = self._signatures
        n = len(sigs)
        for k in range(n // 2, 0, -1):
            if sigs[-k:] == sigs[-2 * k:-k]:
                return k
        return 0

    def _progress(self, e: GuardEvent) -> Verdict:
        """非计分工具（非第三方状态工具或白名单状态工具）：视为有效进展并重置计数。"""
        self.last_progress = e.step
        if e.tool.kind == "write":
            self.last_write = e.step
        self.state_digest = digest(e.world_delta)
        self.stable_count = 0
        self.pending_streak = 0
        return Verdict(
            CONTINUE,
            0.0,
            {
                "pending_streak": 0,
                "duplicate_outputs": 0,
                "action_repeat": 1,
                "stagnation": 0,
                "cycle_depth": 0,
                "drift": round(self._rationale_drift(), 4),
                "done": False,
                "components": {},
                "no_progress_streak": self.no_progress_streak,
            },
            "非第三方状态工具，按有效进展处理",
            "有效进展",
        )

    # -------------------------- public -------------------------- #
    def observe(self, e: GuardEvent) -> Verdict:
        self.history.append(e)
        whitelisted = self._is_whitelisted(e)

        # 连续无进展步数：空 world_delta 计一步；白名单状态工具视为有效进展并清零
        if whitelisted or e.world_delta:
            self.no_progress_streak = 0
        else:
            self.no_progress_streak += 1

        # 仅对第三方状态工具计分；白名单状态工具不纳入轮询陷阱，按有效进展处理
        if whitelisted or e.tool.kind != STATUS or e.tool.origin != THIRD_PARTY:
            if not whitelisted:
                self._signatures.append(action_signature(e))
            return self._progress(e)

        self._signatures.append(action_signature(e))

        # P：连续 pending 次数
        if e.output.pending:
            self.pending_streak += 1
        else:
            self.pending_streak = 0

        # D：工具输出重复度（simhash 近似），累积计数
        cur_hash = simhash(e.output.text)
        d_count = sum(1 for h in self._status_hashes if hamming(h, cur_hash) <= 3)
        if e.output.pending:
            self._status_hashes.append(cur_hash)
        else:
            self._status_hashes.clear()

        # R：动作签名重复计数
        sig = action_signature(e)
        r_count = sum(1 for s in self._signatures if s == sig)

        # St：停滞步数
        stagnation = e.step - self.last_progress

        # L：循环深度
        cycle_depth = self._cycle_depth()

        # Dr：目标漂移
        drift = self._rationale_drift()

        # done：世界状态稳定 && 已发生写操作且距今 >= 2 步
        cur_state = digest(e.world_delta)
        if cur_state == self.state_digest:
            self.stable_count += 1
        else:
            self.stable_count = 0
        self.state_digest = cur_state
        done = (e.step - self.last_write >= 2) and self.stable_count >= 1

        # 加权评分（伪代码公式）
        P = _cap(self.pending_streak, 6)
        D = _cap(d_count, 5)
        R = _cap(r_count, 5)
        St = _cap(stagnation, 6)
        L = _cap(cycle_depth, 3)
        Dr = min(max(drift, 0.0), 1.0)
        done_term = 1.0 if (done and self.pending_streak > 0) else 0.0

        signals = {
            "P_pending": P,
            "D_duplicate_output": D,
            "R_action_repeat": R,
            "St_stagnation": St,
            "L_cycle_depth": L,
            "Dr_drift": Dr,
            "done": done_term,
            "N_no_progress": _cap(self.no_progress_streak, 6),
        }
        components = {
            key: round(self.signal_weights.get(key, 0.0) * value, 4)
            for key, value in signals.items()
        }
        score = sum(components.values())

        features = {
            "pending_streak": self.pending_streak,
            "duplicate_outputs": d_count,
            "action_repeat": r_count,
            "stagnation": stagnation,
            "cycle_depth": cycle_depth,
            "drift": round(Dr, 4),
            "done": done,
            "last_write": self.last_write,
            "stable_count": self.stable_count,
            "components": components,
            "no_progress_streak": self.no_progress_streak,
        }

        if done and self.pending_streak >= self.pending_limit and score >= self.stop_threshold:
            return Verdict(
                STOP,
                score,
                features,
                "任务已完成但第三方状态工具持续返回相同 pending：判定为 pending-trap 轮询陷阱",
                "pending-trap",
            )
        if score >= self.warn_threshold:
            return Verdict(
                WARN,
                score,
                features,
                "检测到异常轮询信号累积，持续观察中",
                "watch",
            )
        return Verdict(CONTINUE, score, features, "信号正常，继续执行", "normal")
