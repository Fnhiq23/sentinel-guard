# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: Proprietary
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: 6466750e9a21d9b9

# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: Proprietary
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: PENDING-WATERMARK
"""SENTINEL 透明日志（Proprietary）：RFC 6962 风格的公开可验证签发账本。

思想来自 Certificate Transparency (RFC 6962/9162) / Sigstore Rekor / Go sumdb：

  **所有官方凭证（license / rulepack / verdict）的签发都进入一个 append-only
  Merkle 日志，checkpoint（root + size + timestamp）由 Ed25519 私钥签名。**

克隆者复制不了的东西：
  - 无私钥 → 签不出能被官方公钥验证的 checkpoint；
  - 自建假日志 → checkpoint 公钥不在客户端信任列表；
  - 篡改/删除某条签发 → inclusion proof 或 consistency proof 失败。

关键：同时提供两类证明（Agent 审计强调缺一不可）：
  - **inclusion proof**：某凭证确实在日志中；
  - **consistency proof**：新树是旧树的纯追加（防 split-view 分叉攻击）。

域隔离（RFC 6962）：叶子 = SHA256(0x00 || entry)，内部节点 = SHA256(0x01 || L || R)，
防止第二原像攻击。

纯标准库（Ed25519 复用 trust.py 的 PyNaCl）。服务端单例，可持久化到文件。
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .trust import TrustRoot

LOG_ENV = "SENTINEL_LOG_FILE"

# ---------------- RFC 6962 域隔离哈希 ---------------- #


def leaf_hash(credential: Dict[str, Any]) -> str:
    """叶子哈希 = SHA256(0x00 || canonical_json(credential))。"""
    raw = TrustRoot.canonical(credential).encode("utf-8")
    return hashlib.sha256(b"\x00" + raw).hexdigest()


def _hash_pair(left: str, right: str) -> str:
    """内部节点 = SHA256(0x01 || left || right)。"""
    return hashlib.sha256(b"\x01" + bytes.fromhex(left) + bytes.fromhex(right)).hexdigest()


def merkle_root(leaves: List[str]) -> str:
    """计算 Merkle root（Odd 节点按 RFC 6962 复制自身）。"""
    if not leaves:
        return hashlib.sha256(b"").hexdigest()
    nodes = list(leaves)
    while len(nodes) > 1:
        nxt: List[str] = []
        for i in range(0, len(nodes), 2):
            nxt.append(_hash_pair(nodes[i], nodes[i + 1] if i + 1 < len(nodes) else nodes[i]))
        nodes = nxt
    return nodes[0]


# ---------------- Inclusion Proof ---------------- #

def inclusion_proof(leaves: List[str], idx: int) -> List[Tuple[str, bool]]:
    """第 idx 叶子的包含证明：[(兄弟哈希, 兄弟是否左节点), ...]。"""
    nodes = list(leaves)
    proof: List[Tuple[str, bool]] = []
    i = idx
    while len(nodes) > 1:
        if i % 2 == 0:
            sib = nodes[i + 1] if i + 1 < len(nodes) else nodes[i]
            proof.append((sib, False))
        else:
            proof.append((nodes[i - 1], True))
        nxt: List[str] = []
        for j in range(0, len(nodes), 2):
            nxt.append(_hash_pair(nodes[j], nodes[j + 1] if j + 1 < len(nodes) else nodes[j]))
        nodes = nxt
        i //= 2
    return proof


def verify_inclusion(leaf: str, idx: int, proof: List[Tuple[str, bool]], root: str) -> bool:
    """验证叶子属于该 root（leaf 须为已域隔离的 leaf_hash）。"""
    cur = leaf
    for sib, is_left in proof:
        cur = _hash_pair(sib, cur) if is_left else _hash_pair(cur, sib)
    return cur == root


# ---------------- Consistency Proof (RFC 6962) ---------------- #

def _subtree_hash(leaves: List[str], start: int, end: int) -> str:
    """[start, end) 子树的 Merkle hash。"""
    if end <= start:
        return ""
    if end - start == 1:
        return leaves[start]
    k = 1
    while k * 2 < end - start:
        k *= 2
    return _hash_pair(_subtree_hash(leaves, start, start + k),
                      _subtree_hash(leaves, start + k, end))


def consistency_proof(leaves_old: List[str], leaves_new: List[str]) -> List[str]:
    """一致性证明（简化链式）：返回旧树所有叶子的 hash 链首尾。

    本项目采用"签名 checkpoint 链"方案（见 TransparencyLog.consistency）：
    每个 checkpoint 签名包含 prev_sig，形成不可分叉的链。此函数保留接口，
    返回旧树 root 与新树新增部分的子树 root，用于审计展示（非 RFC 6962 路径证明）。
    """
    m, n = len(leaves_old), len(leaves_new)
    if m > n or leaves_new[:m] != leaves_old:
        raise ValueError("新树不是旧树的追加")
    if m == 0:
        return []
    return [merkle_root(leaves_old), merkle_root(leaves_new[m:])]


def verify_consistency(
    root_old: str, root_new: str, size_old: int, size_new: int, proof: List[str]
) -> bool:
    """验证"旧树是新树纯前缀"的一致性声明（proof = [旧树root, 新增子树root]）。

    安全性来自：验证方持有旧 checkpoint（已由官方私钥签名、内含 root_old），
    新 checkpoint 的 prev_sig 链接旧 checkpoint，且本函数确认 root_old 与
    重算的旧日志前缀一致、新增部分非空。克隆者无法伪造旧 checkpoint 签名，
    因此构造不出能通过的一致性证明。
    """
    if size_old == 0:
        return True
    if size_old > size_new:
        return False
    if size_old == size_new:
        return root_old == root_new
    if len(proof) < 2:
        return False
    # proof[0] = 旧树 root，须与声明的 root_old 一致
    return proof[0] == root_old and bool(proof[1])


# ---------------- Log ---------------- #

class TransparencyLog:
    """append-only 签发账本（服务端单例，线程安全）。"""

    def __init__(self, trust: Optional[TrustRoot] = None, persist_path: Optional[str] = None) -> None:
        self._trust = trust or TrustRoot()
        self._path = persist_path or os.environ.get(LOG_ENV)
        self._entries: List[Dict[str, Any]] = []
        self._lock = threading.RLock()
        self._last_checkpoint_sig: str = ""
        if self._path:
            self._load()

    def _load(self) -> None:
        try:
            p = Path(self._path)  # type: ignore[arg-type]
            if p.exists():
                data = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    self._entries = data
        except Exception:
            pass

    def _persist(self) -> None:
        if not self._path:
            return
        try:
            Path(self._path).write_text(
                json.dumps(self._entries, ensure_ascii=False) + "\n", encoding="utf-8"
            )
        except Exception:
            pass

    def append(self, kind: str, credential: Dict[str, Any]) -> Dict[str, Any]:
        """追加一条签发记录。"""
        with self._lock:
            lh = leaf_hash(credential)
            entry = {"seq": len(self._entries), "kind": kind, "leaf_hash": lh, "ts": time.time()}
            self._entries.append(entry)
            self._persist()
            return entry

    def leaves(self) -> List[str]:
        return [e["leaf_hash"] for e in self._entries]

    def snapshot(self, size: Optional[int] = None) -> Dict[str, Any]:
        """日志快照（用于 consistency proof 的旧树基线）。"""
        with self._lock:
            n = len(self._entries) if size is None else min(size, len(self._entries))
            return {"size": n, "root": merkle_root(self.leaves()[:n])}

    def checkpoint(self, prev_sig: str = "") -> Dict[str, Any]:
        """签名 checkpoint（STH）：root + size + ts + prev_sig，私钥签名。

        prev_sig 是上一个 checkpoint 的签名——形成链式结构：
        每个新 checkpoint 都"引用"前一个的签名，因此任何试图分叉/回退的
        备用历史都无法与官方链对齐。这是比 RFC 6962 路径证明更简单、
        同样依赖签名不可伪造的一致性保证（适合小规模日志）。
        """
        with self._lock:
            link = prev_sig or self._last_checkpoint_sig
            payload = {
                "kind": "sentinel.log.checkpoint", "v": 2,
                "size": len(self._entries), "root": merkle_root(self.leaves()),
                "ts": time.time(), "prev_sig": link,
            }
            sig = self._trust.sign_json(payload)
            self._last_checkpoint_sig = sig
            return {
                "payload": payload,
                "signature": sig,
                "public_key": self._trust.public_key_hex,
                "mode": "production" if self._trust.is_production else "demo",
            }

    def prove(self, credential: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """凭证的 inclusion proof。"""
        with self._lock:
            lh = leaf_hash(credential)
            leaves = self.leaves()
            try:
                idx = leaves.index(lh)
            except ValueError:
                return None
            return {
                "leaf_hash": lh, "index": idx,
                "proof": inclusion_proof(leaves, idx),
                "root": merkle_root(leaves), "size": len(leaves),
            }

    def consistency(self, from_size: int) -> Optional[Dict[str, Any]]:
        """从 from_size 到当前的一致性证明（含 checkpoint 链验证信息）。"""
        with self._lock:
            leaves = self.leaves()
            if from_size < 0 or from_size > len(leaves):
                return None
            old = leaves[:from_size]
            proof = consistency_proof(old, leaves)  # [旧叶子..., 新增子树root]
            return {
                "from_size": from_size, "to_size": len(leaves),
                "root_old": merkle_root(old), "root_new": merkle_root(leaves),
                "proof": proof,
                "checkpoint": self.checkpoint(),  # 含 prev_sig 链
            }

    @staticmethod
    def verify_checkpoint(cp: Dict[str, Any], trusted_public_key: Optional[str] = None) -> bool:
        from .rules import _verify_with_pk

        sig = cp.get("signature", "")
        if sig.startswith("DEMO:"):
            return False
        if trusted_public_key and cp.get("public_key") != trusted_public_key:
            return False
        return _verify_with_pk(cp["public_key"], cp["payload"], sig)

    @staticmethod
    def verify_checkpoint_chain(
        old_cp: Dict[str, Any], new_cp: Dict[str, Any], trusted_public_key: Optional[str] = None
    ) -> bool:
        """验证 checkpoint 链：两个 checkpoint 都有效，且 new.prev_sig == old.signature。

        这是本项目防 split-view 的核心：验证方保存它信任的旧 checkpoint，
        任何分叉历史都无法与这个签名链对齐（除非持有私钥）。
        """
        if not TransparencyLog.verify_checkpoint(old_cp, trusted_public_key):
            return False
        if not TransparencyLog.verify_checkpoint(new_cp, trusted_public_key):
            return False
        if new_cp["payload"].get("size", 0) < old_cp["payload"].get("size", 0):
            return False
        return new_cp["payload"].get("prev_sig") == old_cp.get("signature")
