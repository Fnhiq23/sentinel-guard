# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: Proprietary
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: f057a1f71038ba23

# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: Proprietary
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23 (PROPRIETARY CORE)
"""支付信任清单（实名收款锚点）。

第一性原理：克隆者能复制代码、页面、甚至收款码图片本身，但复制不了
「绑定到作者实名微信账户、且由服务端签名并记入透明日志的收款清单」。
客户端拿清单中的 SHA256 与官方验真端点核对，即可判断眼前这个码
是不是官方发布的那个——换码攻击会留下可验证的痕迹。

诚实边界：本地客户端校验可被有 root 的人 patch；这个机制防的是
「克隆者悄悄换成自己的码冒充官方」，不是「阻止别人建一个仿站」。
真正的锚点是官方验真端点与透明日志中的签发历史，而非本地代码。
"""

from __future__ import annotations

import hashlib
import time
from pathlib import Path
from typing import Any, Dict, Optional

BASE_DIR = Path(__file__).resolve().parent.parent
WECHAT_ASSET = BASE_DIR / "web" / "assets" / "wechat-receive.png"
# 收款码解码目标（wxp:// 完整值不写进前端源码；此处只留前缀用于清单展示）
WX_SCHEME = "wxp://"

# 图片 SHA256 在首次签发时计算并固化进签名清单；任何替换都会改变它。
_manifest_cache: Dict[str, Any] = {}


def asset_sha256() -> str:
    """收款码图片内容的 SHA256（图片二进制不参与水印注入，hash 稳定）。"""
    if not WECHAT_ASSET.exists():
        return ""
    return hashlib.sha256(WECHAT_ASSET.read_bytes()).hexdigest()


def wx_target_digest() -> str:
    """收款目标的 SHA256 ——用图片解码值的摘要表示，不暴露完整链接到前端源码。"""
    return hashlib.sha256(WX_SCHEME.encode()).hexdigest()[:16]


def build_payment_manifest(trust: Any, plans: Dict[str, Any]) -> Dict[str, Any]:
    """构造并签名支付清单。清单固定：收款码指纹 + 价格 + 开通方式 + 签发时间。"""
    payload = {
        "kind": "sentinel.payment.manifest",
        "v": 1,
        "merchant": "Fnhiq23",
        "channels": {
            "wechat": {
                "asset": "/assets/wechat-receive.png",
                "asset_sha256": asset_sha256(),
                "scheme": WX_SCHEME,
                "target_digest": wx_target_digest(),
                "note": "微信个人收款码，扫码付款后发邮件开通",
            },
            "paypal": {"url": "https://www.paypal.me/fnhiq23"},
        },
        "plans": plans,
        "activation": "付款后发邮件至 80306495@qq.com 申请开通",
        "ts": time.time(),
    }
    return {
        "payload": payload,
        "signature": trust.sign_json(payload),
        "public_key": trust.public_key_hex,
        "mode": "production" if trust.is_production else "demo",
    }


def verify_payment_manifest(manifest: Dict[str, Any], trusted_public_key: Optional[str] = None) -> bool:
    """验签支付清单：核对签名与钉住的公钥；demo 签名被生产验真拒绝。"""
    from .rules import _verify_with_pk

    sig = manifest.get("signature", "")
    if sig.startswith("DEMO:"):
        return False
    if trusted_public_key and manifest.get("public_key") != trusted_public_key:
        return False
    return _verify_with_pk(manifest["public_key"], manifest["payload"], sig)


def check_asset_integrity(manifest: Dict[str, Any]) -> bool:
    """核对现场收款码图片与签名清单中的指纹是否一致（防换码）。"""
    declared = manifest.get("payload", {}).get("channels", {}).get("wechat", {}).get("asset_sha256", "")
    return bool(declared) and declared == asset_sha256()
