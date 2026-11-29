# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: MIT
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: f241fdbaadd0df3b

"""SENTINEL 溯源水印工具包。

纯标准库、零网络。核心功能见 :mod:`tools.watermark`：:

    python -m tools.watermark apply --root .
    python -m tools.watermark verify --root .
    python -m tools.watermark manifest --root .

这里不重导出子模块内容，避免 ``python -m tools.watermark`` 触发重复导入警告。
"""
from __future__ import annotations
