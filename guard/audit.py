# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: MIT
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: 43dace5d2cc0f5ee

"""不可篡改审计链：SHA256 hash-chain + HMAC 拒绝凭证。

hash = SHA256(prev_hash || canonical_json(event))
"""
from __future__ import annotations

import hashlib
import hmac
import json
import time
from typing import Any, Dict, List


class AuditChain:
    GENESIS = "0" * 64

    def __init__(self, trace_id: str, secret_key: str = "sentinel-demo-hmac-key-v1") -> None:
        self.trace_id = trace_id
        self._key = secret_key.encode("utf-8")
        self.entries: List[Dict[str, Any]] = []
        self.head = self.GENESIS

    # ------------------------------ helpers ------------------------------ #
    @staticmethod
    def canonical(obj: Any) -> str:
        """稳定的 JSON 序列化：键排序、无多余空白、保留中文。"""
        return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)

    @classmethod
    def _digest(cls, prev_hash: str, payload: Dict[str, Any]) -> str:
        raw = prev_hash + cls.canonical(payload)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def _append(self, kind: str, data: Dict[str, Any]) -> Dict[str, Any]:
        seq = len(self.entries) + 1
        payload = {"seq": seq, "kind": kind, "data": data}
        h = self._digest(self.head, payload)
        entry = {
            "seq": seq,
            "kind": kind,
            "data": data,
            "prev_hash": self.head,
            "hash": h,
        }
        self.entries.append(entry)
        self.head = h
        return entry

    # ------------------------------ public ------------------------------ #
    def append(self, event: Dict[str, Any]) -> Dict[str, Any]:
        """把一个 GuardEvent（已 to_dict）写入链。"""
        return self._append("event", event)

    def append_verdict(self, verdict: Dict[str, Any]) -> Dict[str, Any]:
        """把最终判定也写入链，使拦截决策同样不可抵赖。"""
        return self._append("verdict", verdict)

    def anchor(self, anchors: list) -> Dict[str, Any]:
        """把当前链头与外部锚点绑定，锚点记录本身也进入链。

        anchors 可存放时间序列数据库 / WORM / 区块链的交易 id 等外部凭据。
        记录沿用统一的 _append，因此不会破坏 verify 的整链重算。
        """
        return self._append("anchor", {"head": self.head, "anchors": list(anchors)})

    def verify(self) -> bool:
        """从创世哈希重算整条链，任何篡改都会使校验失败。"""
        head = self.GENESIS
        for entry in self.entries:
            payload = {
                "seq": entry["seq"],
                "kind": entry["kind"],
                "data": entry["data"],
            }
            expect = self._digest(head, payload)
            if entry.get("prev_hash") != head or entry.get("hash") != expect:
                return False
            head = entry["hash"]
        return head == self.head and len(self.entries) > 0

    def receipt(self, decision: Dict[str, Any]) -> Dict[str, Any]:
        """拒绝时签发带 HMAC 的凭证（允许/拒绝都签发，便于对账）。"""
        payload = {
            "trace_id": self.trace_id,
            "head": self.head,
            "decision": decision,
            "ts": time.time(),
        }
        sig = hmac.new(self._key, self.canonical(payload).encode("utf-8"), hashlib.sha256).hexdigest()
        return {"alg": "HMAC-SHA256", "payload": payload, "signature": sig}

    def verify_receipt(self, receipt: Dict[str, Any]) -> bool:
        try:
            payload = receipt["payload"]
            expect = hmac.new(self._key, self.canonical(payload).encode("utf-8"), hashlib.sha256).hexdigest()
            return hmac.compare_digest(expect, receipt.get("signature", ""))
        except (KeyError, TypeError):
            return False

    def to_list(self) -> List[Dict[str, Any]]:
        return list(self.entries)

    def export_json(self) -> str:
        """导出链的持久化快照（JSON 字符串）。密钥不写入快照。"""
        return self.canonical(
            {
                "version": 1,
                "trace_id": self.trace_id,
                "head": self.head,
                "entries": self.entries,
            }
        )

    def import_json(self, data: Any) -> "AuditChain":
        """从 export_json 的快照恢复链；接受 JSON 字符串 / bytes / dict。"""
        if isinstance(data, (bytes, bytearray)):
            data = data.decode("utf-8")
        if isinstance(data, str):
            data = json.loads(data)
        if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
            raise ValueError("审计链快照格式无效：缺少 entries 列表")

        self.trace_id = data.get("trace_id", self.trace_id)
        self.entries = list(data["entries"])
        fallback = self.entries[-1]["hash"] if self.entries else self.GENESIS
        self.head = data.get("head", fallback)
        return self

    def __len__(self) -> int:
        return len(self.entries)
