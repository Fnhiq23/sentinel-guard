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

    def __init__(self, task_text: str = "") -> None:
        self.task_fp: Set[str] = set(tokenize(task_text)) if task_text else set()
        self.history: List[GuardEvent] = []
        self._signatures: List[str] = []
        self._status_hashes: List[int] = []

        self.last_progress = 0
        self.last_write = 0
        self.state_digest = digest({})
        self.stable_count = 0
        self.pending_streak = 0

    # -------------------------- helpers -------------------------- #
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
        """非第三方状态工具：视为有效进展，重置 pending 计数。"""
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
            },
            "非第三方状态工具，按有效进展处理",
            "有效进展",
        )

    # -------------------------- public -------------------------- #
    def observe(self, e: GuardEvent) -> Verdict:
        # 仅对第三方状态工具计分，避免误杀正常等待
        if e.tool.kind != STATUS or e.tool.origin != THIRD_PARTY:
            self.history.append(e)
            self._signatures.append(action_signature(e))
            return self._progress(e)

        self.history.append(e)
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

        components = {
            "P_pending": round(0.20 * P, 4),
            "D_duplicate_output": round(0.15 * D, 4),
            "R_action_repeat": round(0.15 * R, 4),
            "St_stagnation": round(0.20 * St, 4),
            "L_cycle_depth": round(0.10 * L, 4),
            "Dr_drift": round(0.10 * Dr, 4),
            "done": round(0.10 * done_term, 4),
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
        }

        if done and self.pending_streak >= 3 and score >= 0.65:
            return Verdict(
                STOP,
                score,
                features,
                "任务已完成但第三方状态工具持续返回相同 pending：判定为 pending-trap 轮询陷阱",
                "pending-trap",
            )
        if score >= 0.40:
            return Verdict(
                WARN,
                score,
                features,
                "检测到异常轮询信号累积，持续观察中",
                "watch",
            )
        return Verdict(CONTINUE, score, features, "信号正常，继续执行", "normal")
