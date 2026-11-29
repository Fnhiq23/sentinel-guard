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

    def __len__(self) -> int:
        return len(self.entries)
