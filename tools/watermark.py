# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: MIT
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: b11f5c8052db48cd

"""显式 SPDX 水印 + 可证明优先权（Merkle manifest）工具。

纯标准库实现，import 与运行均不发起任何网络请求。

两层机制：
  1. 显式水印：在受管文件头部写入 SPDX 声明 + ``SENTINEL provenance marker``
     + ``File-ID``（正文 SHA-256 前 16 位）。``--verify`` 重新计算正文哈希，
     可发现水印写入之后的正文篡改。
  2. 优先权证明：``MANIFEST.json`` 汇总所有文件的 File-ID / 文件哈希，
     并给出 Merkle root。把该 root 发布到 GitHub commit 消息或第三方时间戳，
     即形成"在此时刻我已拥有这些文件"的可证明证据。

典型用法::

    python -m tools.watermark apply --root . --dry-run
    python -m tools.watermark apply --root .
    python -m tools.watermark verify --root .
    python -m tools.watermark manifest --root .
"""
from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import re
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple, Union

# --------------------------------------------------------------------------- #
# 常量
# --------------------------------------------------------------------------- #

TOOL_NAME = "sentinel-watermark"
VERSION = "1.0.0"
PROTOCOL = "SENTINEL-CREATIVE-2026-FNHIQ23"
COPYRIGHT_TEXT = "2026 Fnhiq23 <80306495@qq.com>"
LICENSE_ID = "MIT"
MARKER_TOKEN = "SENTINEL provenance marker"
MANIFEST_FILENAME = "MANIFEST.json"
FILE_ID_LEN = 16

_LABEL_COPYRIGHT = "SPDX-FileCopyrightText:"
_LABEL_LICENSE = "SPDX-License-Identifier:"
_LABEL_MARKER = "SENTINEL provenance marker:"
_LABEL_FILE_ID = "File-ID:"

# 不适合水印的目录与文件：版本控制元数据、字节码缓存、第三方依赖元数据、
# 许可证原文、依赖清单，以及本工具自身生成的 manifest（避免自引用）。
_SKIP_DIRS = frozenset(
    {".git", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".venv", "venv", "node_modules"}
)
_SKIP_NAMES = frozenset({"license", "notice", "requirements.txt", "manifest.json"})

# 行注释：# / // / --
_LINE_HASH_EXTS = frozenset({".py", ".yaml", ".yml", ".toml", ".sh", ".bash", ".zsh", ".fish"})
_LINE_SLASH_EXTS = frozenset(
    {".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".css", ".scss", ".less", ".go", ".java", ".rs", ".c", ".h", ".cpp", ".hpp", ".kt", ".swift"}
)
_LINE_DASH_EXTS = frozenset({".sql"})
# 块注释：HTML 注释在 Markdown 中不渲染，两种格式共用。
_BLOCK_EXTS = frozenset({".html", ".htm", ".xml", ".svg", ".vue", ".md", ".markdown", ".mdx"})

# 零宽字符水印：U+200B 表示 0，U+200C 表示 1，U+FEFF 标记起止。
ZWSP = "\u200b"
ZWNJ = "\u200c"
ZW_MARK = "\ufeff"


# --------------------------------------------------------------------------- #
# 数据类型
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class CommentStyle:
    """一种文件扩展名对应的注释语法。"""

    kind: str  # "line" 或 "block"
    prefix: str = ""  # 行注释前缀，例如 "# "
    opener: str = ""  # 块注释起始，例如 "<!--"
    closer: str = ""  # 块注释结束，例如 "-->"


@dataclass(frozen=True)
class HeaderInfo:
    """已识别的水印头信息。"""

    end_line: int  # 水印头之后正文的起始行下标
    file_id: str  # 头部记录的 File-ID


@dataclass(frozen=True)
class FileRecord:
    """MANIFEST.json 中单个文件的记录。"""

    path: str
    file_id: str
    size: int
    sha256: str
    license: str
    watermarked: bool


def comment_style(ext: str) -> Optional[CommentStyle]:
    """按扩展名返回注释语法；不支持的扩展名（如 .json）返回 ``None``。"""
    ext = ext.lower()
    if not ext.startswith("."):
        ext = "." + ext
    if ext in _LINE_HASH_EXTS:
        return CommentStyle("line", prefix="# ")
    if ext in _LINE_SLASH_EXTS:
        return CommentStyle("line", prefix="// ")
    if ext in _LINE_DASH_EXTS:
        return CommentStyle("line", prefix="-- ")
    if ext in _BLOCK_EXTS:
        return CommentStyle("block", opener="<!--", closer="-->")
    return None


# --------------------------------------------------------------------------- #
# 水印头：生成 / 识别 / 剥离 / 校验
# --------------------------------------------------------------------------- #


def compute_file_id(body: str) -> str:
    """File-ID = 正文（已去掉水印头）UTF-8 字节的 SHA-256 前 16 位。"""
    return hashlib.sha256(body.encode("utf-8")).hexdigest()[:FILE_ID_LEN]


def build_header(file_id: str, ext: str, license_id: str = LICENSE_ID) -> str:
    """生成水印头文本（以换行结尾，不含与正文之间的空行）。

    ``license_id`` 允许按文件保留其真实许可（如专有核心标 Proprietary），
    避免 --force 重注时把非 MIT 文件的许可标识错误覆盖为 MIT。
    """
    style = comment_style(ext)
    if style is None:
        raise ValueError(f"不支持为扩展名 {ext!r} 生成注释水印")
    if not re.fullmatch(r"[0-9a-f]{%d}" % FILE_ID_LEN, file_id):
        raise ValueError(f"file_id 必须是 {FILE_ID_LEN} 位小写十六进制字符串")
    lines = [
        f"{_LABEL_COPYRIGHT} {COPYRIGHT_TEXT}",
        f"{_LABEL_LICENSE} {license_id}",
        f"{_LABEL_MARKER} {PROTOCOL}",
        f"{_LABEL_FILE_ID} {file_id}",
    ]
    if style.kind == "block":
        return style.opener + "\n" + "\n".join(lines) + "\n" + style.closer + "\n"
    return "".join(f"{style.prefix}{line}\n" for line in lines)


def _line_text(line: str) -> str:
    """去掉行尾换行符，保留其余内容。"""
    return line.rstrip("\r\n")


def _split_bom(text: str) -> Tuple[str, str]:
    """把开头的 UTF-8 BOM 与正文分开。"""
    if text.startswith(ZW_MARK):
        return ZW_MARK, text[1:]
    return "", text


def _header_start(lines: Sequence[str]) -> int:
    """水印头插入位置：shebang 之后；HTML/XML 的 DOCTYPE 之后。

    HTML 注释若出现在 <!DOCTYPE html> 之前，会让浏览器进入quirks mode（怪异模式），
    破坏页面渲染。因此这类文件必须把水印头放在 DOCTYPE 声明行之后。
    """
    start = 0
    if lines and _line_text(lines[0]).startswith("#!"):
        start = 1
    # DOCTYPE 可能紧随 shebang（罕见但合法），也可能在第 0 行
    if start < len(lines) and _line_text(lines[start]).lstrip().upper().startswith("<!DOCTYPE"):
        start += 1
    return start


def _find_header(content: str, ext: str) -> Optional[HeaderInfo]:
    """在文件顶部识别结构完整的水印头；未找到返回 ``None``。

    只检查文件开头（允许 shebang / BOM 在前），避免在正文或文档中提及
    ``SENTINEL provenance marker`` 时被误判为已注入。
    """
    style = comment_style(ext)
    if style is None:
        return None
    _, plain = _split_bom(content)
    lines = plain.splitlines(keepends=True)
    start = _header_start(lines)

    if style.kind == "block":
        if len(lines) < start + 6:
            return None
        if _line_text(lines[start]).strip() != style.opener:
            return None
        if _line_text(lines[start + 5]).strip() != style.closer:
            return None
        declared = [_line_text(lines[start + i]) for i in range(1, 5)]
        end_line = start + 6
    else:
        if len(lines) < start + 4:
            return None
        declared = []
        for i in range(4):
            line = _line_text(lines[start + i])
            if not line.startswith(style.prefix):
                return None
            declared.append(line[len(style.prefix) :])
        end_line = start + 4

    for line, label in zip(
        declared,
        (_LABEL_COPYRIGHT, _LABEL_LICENSE, _LABEL_MARKER, _LABEL_FILE_ID),
    ):
        if not line.startswith(label):
            return None
    if not declared[0][len(_LABEL_COPYRIGHT) :].strip():
        return None
    if MARKER_TOKEN not in declared[2] or PROTOCOL not in declared[2]:
        return None
    file_id = declared[3][len(_LABEL_FILE_ID) :].strip()
    if not re.fullmatch(r"[0-9a-f]{%d}" % FILE_ID_LEN, file_id):
        return None
    return HeaderInfo(end_line=end_line, file_id=file_id)


def detect_license_id(content: str, ext: str) -> str:
    """探测已有水印头中的许可标识；无头或非标准许可时回退到默认 LICENSE_ID。

    用于 --force 重注时保留文件的真实许可（如 Proprietary），
    分层许可结构（LICENSING.md）依赖此行为不被破坏。
    """
    style = comment_style(ext)
    if style is None:
        return LICENSE_ID
    _, plain = _split_bom(content)
    lines = plain.splitlines(keepends=True)
    start = _header_start(lines)
    # 许可行是头部第 2 行（index start+1）；兼容 block / line 两种注释风格。
    if style.kind == "block":
        cand_idx = start + 2
    else:
        cand_idx = start + 1
    if cand_idx < len(lines):
        line = _line_text(lines[cand_idx])
        prefix = "" if style.kind == "block" else style.prefix
        text = line.strip() if style.kind == "block" else line[len(prefix):] if line.startswith(prefix) else ""
        if text.startswith(_LABEL_LICENSE):
            value = text[len(_LABEL_LICENSE):].strip()
            if value:
                return value
    return LICENSE_ID


def has_watermark(content: str, ext: str) -> bool:
    """文件顶部是否存在结构完整的水印头。"""
    return _find_header(content, ext) is not None


def strip_header(content: str, ext: str) -> str:
    """去掉水印头（及其后一个分隔空行），还原注入前的正文。

    没有水印头或扩展名不受支持时原样返回。File-ID 正是基于本函数的结果
    计算的，因此 verify 时重新计算即可发现正文篡改。
    """
    info = _find_header(content, ext)
    if info is None:
        return content
    bom, plain = _split_bom(content)
    lines = plain.splitlines(keepends=True)
    # header 之前可能有 DOCTYPE / shebang 前缀行，必须原样保留，
    # 否则 strip 后的正文与注入时计算 File-ID 的正文不一致（verify 会误报篡改）。
    prefix_end = _header_start(lines)
    end = info.end_line
    if end < len(lines) and _line_text(lines[end]).strip() == "":
        end += 1
    return bom + "".join(lines[:prefix_end]) + "".join(lines[end:])


def inject_header(
    content: str,
    ext: str,
    *,
    force: bool = False,
    tag: Optional[str] = None,
) -> str:
    """注入水印头，返回新文本；不改变输入。

    Args:
        content: 原始文件内容。
        ext: 文件扩展名（用于选择注释语法）。
        force: 已有水印头时重新生成（File-ID 按当前正文重算）。
        tag: 仅对 Markdown / HTML 生效的零宽字符溯源标签。

    不支持的扩展名原样返回；已有水印且未指定 ``force`` 时原样返回。
    """
    if comment_style(ext) is None:
        return content
    if has_watermark(content, ext) and not force:
        return content

    # force 重注时保留原许可标识（分层许可：专有核心不能被冲成 MIT）
    license_id = detect_license_id(content, ext)
    body = strip_header(content, ext)
    if tag and ext.lower() in {".md", ".markdown", ".mdx", ".html", ".htm", ".xml", ".svg", ".vue"}:
        body = embed_zwsp(body, tag)

    file_id = compute_file_id(body)
    header = build_header(file_id, ext, license_id=license_id)
    bom, plain = _split_bom(body)
    lines = plain.splitlines(keepends=True)
    start = _header_start(lines)
    return bom + "".join(lines[:start]) + header + "\n" + "".join(lines[start:])


def verify_text(content: str, ext: str) -> Tuple[bool, List[str]]:
    """校验单个文件的水印头与正文 File-ID 是否一致。"""
    if comment_style(ext) is None:
        return True, []
    info = _find_header(content, ext)
    if info is None:
        return False, ["缺少完整的水印头"]
    errors: List[str] = []
    current = compute_file_id(strip_header(content, ext))
    if current != info.file_id:
        errors.append(f"File-ID 不匹配：头部 {info.file_id}，正文计算 {current}（正文可能被篡改）")
    return not errors, errors


# --------------------------------------------------------------------------- #
# Merkle tree 与 manifest
# --------------------------------------------------------------------------- #


def merkle_root(ids: Iterable[str]) -> str:
    """标准 Merkle root：ids 排序后逐层两两 SHA-256 合并，奇数节点复制。

    空集合返回 SHA-256(b"")，保证任何输入都有确定性的非空结果。
    """
    nodes = [hashlib.sha256(value.encode("utf-8")).hexdigest() for value in sorted(ids)]
    if not nodes:
        return hashlib.sha256(b"").hexdigest()
    while len(nodes) > 1:
        if len(nodes) % 2:
            nodes.append(nodes[-1])
        nodes = [
            hashlib.sha256((nodes[i] + nodes[i + 1]).encode("utf-8")).hexdigest()
            for i in range(0, len(nodes), 2)
        ]
    return nodes[0]


def _is_excluded(rel_posix: str, name: str, excludes: Sequence[str]) -> bool:
    for pattern in excludes:
        pattern = pattern.strip()
        if not pattern:
            continue
        pattern = pattern.rstrip("/")
        if fnmatch.fnmatch(rel_posix, pattern) or fnmatch.fnmatch(name, pattern):
            return True
        if rel_posix.startswith(pattern + "/"):
            return True
    return False


def iter_managed_files(root: Union[str, Path], excludes: Sequence[str] = ()) -> List[Path]:
    """按相对路径排序返回所有受管文件（不修改任何文件）。"""
    root = Path(root)
    result: List[Path] = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        if any(part in _SKIP_DIRS for part in rel.parts[:-1]):
            continue
        if path.name.lower() in _SKIP_NAMES:
            continue
        if comment_style(path.suffix) is None:
            continue
        if _is_excluded(rel.as_posix(), path.name, excludes):
            continue
        result.append(path)
    return sorted(result, key=lambda p: p.relative_to(root).as_posix())


def _read_text(path: Path) -> str:
    """按原始字节解码 UTF-8，避免通用换行符转换改变文件内容。"""
    return path.read_bytes().decode("utf-8")


def build_manifest(root: Union[str, Path], excludes: Sequence[str] = ()) -> Dict[str, Any]:
    """遍历受管文件，构造带 Merkle root 的优先权证明 manifest。"""
    root = Path(root)
    files: List[Dict[str, Any]] = []
    for path in iter_managed_files(root, excludes):
        try:
            raw = path.read_bytes()
            text = raw.decode("utf-8")
        except (OSError, UnicodeDecodeError):
            continue  # 无法读取/非 UTF-8 的文件不纳入 manifest
        ext = path.suffix
        files.append(
            asdict(
                FileRecord(
                    path=path.relative_to(root).as_posix(),
                    file_id=compute_file_id(strip_header(text, ext)),
                    size=len(raw),
                    sha256=hashlib.sha256(raw).hexdigest(),
                    license=detect_license_id(text, ext),
                    watermarked=has_watermark(text, ext),
                )
            )
        )

    return {
        "tool": TOOL_NAME,
        "version": VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "protocol": PROTOCOL,
        "merkle_root": merkle_root([record["file_id"] for record in files]),
        "file_count": len(files),
        "files": files,
    }


def write_manifest(
    manifest: Mapping[str, Any],
    root: Union[str, Path],
    output: Optional[Union[str, Path]] = None,
) -> Path:
    """把 manifest 写为 UTF-8 JSON（indent=2, ensure_ascii=False）。"""
    target = Path(output) if output is not None else Path(root) / MANIFEST_FILENAME
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return target


def _safe_path(root: Path, rel: Any) -> Optional[Path]:
    """拒绝绝对路径与 ``..`` 穿越，manifest 视为不可信输入。"""
    if not isinstance(rel, str):
        return None
    candidate = Path(rel)
    if candidate.is_absolute() or ".." in candidate.parts:
        return None
    return root / candidate


def verify_manifest(
    root: Union[str, Path], manifest: Mapping[str, Any]
) -> Tuple[bool, List[str]]:
    """逐项校验 manifest 与磁盘文件是否一致，返回 ``(ok, errors)``。"""
    root = Path(root)
    errors: List[str] = []

    if not isinstance(manifest, Mapping):
        return False, ["manifest 顶层必须是 JSON 对象"]
    for key in ("tool", "version", "protocol", "merkle_root", "file_count", "files"):
        if key not in manifest:
            errors.append(f"manifest 缺少字段: {key}")
    if errors:
        return False, errors
    if manifest["tool"] != TOOL_NAME:
        errors.append(f"tool 应为 {TOOL_NAME}")
    if manifest["protocol"] != PROTOCOL:
        errors.append(f"protocol 应为 {PROTOCOL}")

    files = manifest["files"]
    if not isinstance(files, list):
        return False, errors + ["files 必须是数组"]
    if manifest["file_count"] != len(files):
        errors.append(f"file_count 不匹配：记录 {manifest['file_count']}，实际 {len(files)}")

    recorded_ids: List[str] = []
    for index, record in enumerate(files):
        label = f"files[{index}]"
        if not isinstance(record, Mapping):
            errors.append(f"{label} 必须是对象")
            continue
        for key in FileRecord.__dataclass_fields__:
            if key not in record:
                errors.append(f"{label} 缺少字段: {key}")
                continue
        path = _safe_path(root, record.get("path"))
        if path is None:
            errors.append(f"{label} 的 path 非法: {record.get('path')!r}")
            continue
        rel = str(record["path"])
        if not path.is_file():
            errors.append(f"文件缺失: {rel}")
            continue
        try:
            raw = path.read_bytes()
            text = raw.decode("utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            errors.append(f"无法读取 {rel}: {exc}")
            continue

        ext = path.suffix
        current_id = compute_file_id(strip_header(text, ext))
        if current_id != record.get("file_id"):
            errors.append(f"{rel}: File-ID 不匹配（正文可能被篡改）")
        actual_sha = hashlib.sha256(raw).hexdigest()
        if actual_sha != record.get("sha256"):
            errors.append(f"{rel}: 文件 SHA-256 不匹配")
        if len(raw) != record.get("size"):
            errors.append(f"{rel}: 文件大小不匹配")
        if has_watermark(text, ext) != record.get("watermarked"):
            errors.append(f"{rel}: 水印状态不匹配")
        info = _find_header(text, ext)
        if info is not None and info.file_id != record.get("file_id"):
            errors.append(f"{rel}: 头部 File-ID 与 manifest 不一致")
        recorded_ids.append(str(record.get("file_id", "")))

    if merkle_root(recorded_ids) != manifest["merkle_root"]:
        errors.append("Merkle root 不匹配（文件集合或 File-ID 被改动）")
    return not errors, errors


# --------------------------------------------------------------------------- #
# 零宽字符水印（仅用于 Markdown / HTML 等文档，属于威慑而非证明）
# --------------------------------------------------------------------------- #


def _decode_zwsp(text: str) -> Tuple[str, str]:
    """拆出末尾的零宽标签，返回 ``(去掉标签的文本, 标签)``。"""
    if not text.endswith(ZW_MARK):
        return text, ""
    end = len(text) - 1
    start = text.rfind(ZW_MARK, 0, end)
    if start < 0:
        return text, ""
    payload = text[start + 1 : end]
    if not payload or len(payload) % 8:
        return text, ""
    bits: List[str] = []
    for char in payload:
        if char == ZWSP:
            bits.append("0")
        elif char == ZWNJ:
            bits.append("1")
        else:
            return text, ""
    raw = bytes(int("".join(bits[i : i + 8]), 2) for i in range(0, len(bits), 8))
    try:
        tag = raw.decode("utf-8")
    except UnicodeDecodeError:
        return text, ""
    return text[:start], tag


def embed_zwsp(text: str, tag: str) -> str:
    """把 tag 的 UTF-8 比特流用零宽字符编码，追加到文本末尾（幂等）。"""
    clean, _ = _decode_zwsp(text)
    if not tag:
        return clean
    bits = "".join(f"{byte:08b}" for byte in tag.encode("utf-8"))
    payload = "".join(ZWSP if bit == "0" else ZWNJ for bit in bits)
    return clean + ZW_MARK + payload + ZW_MARK


def extract_zwsp(text: str) -> str:
    """解出文本末尾的零宽标签；不存在或格式损坏时返回空字符串。"""
    return _decode_zwsp(text)[1]


def strip_zwsp(text: str) -> str:
    """去掉文本末尾的零宽标签，保留其余内容。"""
    return _decode_zwsp(text)[0]


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #


def _add_common_options(parser: argparse.ArgumentParser, suppress: bool = False) -> None:
    """为顶层解析器与子命令添加相同选项。

    子命令使用 ``SUPPRESS`` 默认值，避免覆盖顶层显式给出的 ``--root`` 等参数。
    """
    def default(value: Any) -> Any:
        return argparse.SUPPRESS if suppress else value

    parser.add_argument("--root", default=default("."), help="项目根目录（默认当前目录）")
    parser.add_argument("--dry-run", action="store_true", default=default(False), help="只报告，不写文件")
    parser.add_argument("--force", action="store_true", default=default(False), help="已有水印时重新生成")
    parser.add_argument(
        "--exclude",
        action="append",
        default=default([]),
        metavar="PATTERN",
        help="追加排除规则（相对路径/文件名/glob），可重复",
    )
    parser.add_argument(
        "--embed-tag",
        default=default(None),
        metavar="TAG",
        help="对 Markdown/HTML 追加零宽溯源标签（默认关闭）",
    )
    parser.add_argument(
        "--output",
        default=default(None),
        metavar="PATH",
        help="manifest 输出路径（默认 <root>/MANIFEST.json）",
    )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m tools.watermark",
        description="SENTINEL 显式 SPDX 水印与可证明优先权工具（纯标准库、零网络）",
    )
    _add_common_options(parser)
    parser.add_argument("--apply", action="store_true", help="注入水印（等价于 apply 子命令）")
    parser.add_argument("--verify", action="store_true", help="校验水印（等价于 verify 子命令）")
    parser.add_argument("--manifest", action="store_true", help="生成清单（等价于 manifest 子命令）")

    subparsers = parser.add_subparsers(dest="command", metavar="{apply,verify,manifest,embed-tag}")
    for name, help_text in (
        ("apply", "注入显式水印"),
        ("verify", "校验水印与 manifest"),
        ("manifest", "生成 MANIFEST.json"),
        ("embed-tag", "注入水印并附加零宽标签"),
    ):
        sub = subparsers.add_parser(name, help=help_text)
        _add_common_options(sub, suppress=True)
    return parser


def _normalize_argv(argv: List[str]) -> List[str]:
    """允许 ``--apply`` / ``--verify`` / ``--manifest`` 这种扁平写法。"""
    if not argv or argv[0] in {"apply", "verify", "manifest", "embed-tag"}:
        return argv
    flat_commands = {"--apply": "apply", "--verify": "verify", "--manifest": "manifest"}
    for index, token in enumerate(argv):
        if token in flat_commands:
            return [flat_commands[token]] + argv[:index] + argv[index + 1 :]
    if any(token in argv for token in ("--dry-run", "--force", "--embed-tag")):
        return ["embed-tag" if "--embed-tag" in argv else "apply"] + argv
    return argv


def _option(args: argparse.Namespace, name: str, fallback: Any) -> Any:
    return getattr(args, name, fallback)


def _cmd_apply(args: argparse.Namespace) -> int:
    root = Path(_option(args, "root", "."))
    excludes = list(_option(args, "exclude", []) or [])
    dry_run = bool(_option(args, "dry_run", False))
    force = bool(_option(args, "force", False))
    tag = _option(args, "embed_tag", None)
    counts = {"injected": 0, "skipped": 0, "unchanged": 0, "errors": 0}

    for path in iter_managed_files(root, excludes):
        rel = path.relative_to(root).as_posix()
        try:
            text = _read_text(path)
            if has_watermark(text, path.suffix) and not force:
                counts["skipped"] += 1
                continue
            updated = inject_header(text, path.suffix, force=force, tag=tag)
            if updated == text:
                counts["unchanged"] += 1
                continue
            if not dry_run:
                path.write_bytes(updated.encode("utf-8"))
            counts["injected"] += 1
            verb = "would inject" if dry_run else "injected"
            print(f"[{verb}] {rel}")
        except (OSError, UnicodeDecodeError, ValueError) as exc:
            counts["errors"] += 1
            print(f"[error] {rel}: {exc}", file=sys.stderr)

    print(
        f"apply: injected={counts['injected']} skipped={counts['skipped']} "
        f"unchanged={counts['unchanged']} errors={counts['errors']}"
    )
    return 1 if counts["errors"] else 0


def _cmd_verify(args: argparse.Namespace) -> int:
    root = Path(_option(args, "root", "."))
    excludes = list(_option(args, "exclude", []) or [])
    failures = 0
    checked = 0

    for path in iter_managed_files(root, excludes):
        rel = path.relative_to(root).as_posix()
        try:
            ok, errors = verify_text(_read_text(path), path.suffix)
        except (OSError, UnicodeDecodeError) as exc:
            ok, errors = False, [str(exc)]
        checked += 1
        if ok:
            print(f"[ok] {rel}")
        else:
            failures += 1
            print(f"[FAIL] {rel}: {'; '.join(errors)}")

    manifest_path = root / MANIFEST_FILENAME
    if manifest_path.is_file():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            ok, errors = verify_manifest(root, manifest)
            if ok:
                print(f"[ok] {MANIFEST_FILENAME}: merkle root 与全部记录一致")
            else:
                failures += 1
                for error in errors:
                    print(f"[FAIL] {MANIFEST_FILENAME}: {error}")
        except (OSError, json.JSONDecodeError) as exc:
            failures += 1
            print(f"[FAIL] 无法读取 {MANIFEST_FILENAME}: {exc}")

    print(f"verify: checked={checked} failures={failures}")
    return 1 if failures else 0


def _cmd_manifest(args: argparse.Namespace) -> int:
    root = Path(_option(args, "root", "."))
    excludes = list(_option(args, "exclude", []) or [])
    dry_run = bool(_option(args, "dry_run", False))
    manifest = build_manifest(root, excludes)
    if not dry_run:
        target = write_manifest(manifest, root, _option(args, "output", None))
        print(f"written: {target}")
    print(f"manifest: files={manifest['file_count']} merkle_root={manifest['merkle_root']}")
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    """CLI 入口；返回进程退出码（0 成功，1 发现错误）。"""
    args_list = list(sys.argv[1:] if argv is None else argv)
    parser = _build_parser()
    args = parser.parse_args(_normalize_argv(args_list))
    command = args.command
    if command is None:
        # 兼容 ``python -m tools.watermark --root . --dry-run`` 这类扁平写法。
        if _option(args, "dry_run", False):
            command = "apply"
        elif _option(args, "force", False):
            command = "apply"
        else:
            parser.print_help()
            return 0
    if command in ("apply", "embed-tag"):
        if command == "embed-tag" and not _option(args, "embed_tag", None):
            print("embed-tag 需要 --embed-tag TAG", file=sys.stderr)
            return 2
        return _cmd_apply(args)
    if command == "verify":
        return _cmd_verify(args)
    if command == "manifest":
        return _cmd_manifest(args)
    parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
