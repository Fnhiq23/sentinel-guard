# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: MIT
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: 00e9934c0bfd9539

"""tools.watermark 离线测试：全部使用 tempfile，绝不触碰真实项目文件。"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

from tools import watermark as wm

REPO_ROOT = Path(__file__).resolve().parent.parent
FILE_ID_RE = re.compile(
    r"^(?:# |// |-- )?File-ID:\s*([0-9a-f]{16})\s*$", re.MULTILINE
)


def _header_file_id(content: str) -> str:
    match = FILE_ID_RE.search(content)
    assert match is not None, "水印头中应有 File-ID"
    return match.group(1)


def test_apply_idempotent(tmp_path: Path) -> None:
    """apply 两次内容保持不变（幂等），--force 在无正文变化时也不产生改动。"""
    target = tmp_path / "a.py"
    original = 'print("hello")\n'
    target.write_text(original, encoding="utf-8")

    assert wm.main(["apply", "--root", str(tmp_path)]) == 0
    first = target.read_bytes()
    assert wm.has_watermark(first.decode("utf-8"), ".py")

    assert wm.main(["apply", "--root", str(tmp_path)]) == 0
    assert target.read_bytes() == first

    assert wm.main(["apply", "--root", str(tmp_path), "--force"]) == 0
    assert target.read_bytes() == first


def test_strip_header_restores_body_and_matches_file_id(tmp_path: Path) -> None:
    """strip_header 精确还原正文，且 File-ID 等于正文的 SHA-256 前 16 位。"""
    original = "# 中文注释\nvalue = 42\n"
    injected = wm.inject_header(original, ".py")

    assert wm.strip_header(injected, ".py") == original
    assert _header_file_id(injected) == wm.compute_file_id(original)
    assert wm.verify_text(injected, ".py") == (True, [])
    # 无水印时原样返回
    assert wm.strip_header(original, ".py") == original


def test_comment_styles_by_language() -> None:
    """Python/YAML 用 # ，Markdown/HTML 用 HTML 注释整块包裹。"""
    for ext in (".py", ".yaml", ".yml", ".toml", ".sh"):
        injected = wm.inject_header("body\n", ext)
        assert injected.startswith("# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>\n")
        assert "# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23\n" in injected
        assert wm.strip_header(injected, ext) == "body\n"

    for ext in (".md", ".html"):
        injected = wm.inject_header("body\n", ext)
        assert injected.startswith("<!--\nSPDX-FileCopyrightText:")
        assert "-->\n\nbody\n" in injected
        assert wm.strip_header(injected, ext) == "body\n"

    assert wm.inject_header("x\n", ".sql").startswith("-- SPDX-FileCopyrightText:")
    assert wm.inject_header("x\n", ".go").startswith("// SPDX-FileCopyrightText:")
    # JSON 无合法注释语法，原样返回
    assert wm.inject_header('{"a": 1}\n', ".json") == '{"a": 1}\n'


def test_merkle_root_deterministic() -> None:
    """同输入同输出，顺序无关，不同输入不同，奇数节点也能收敛。"""
    ids = ["a" * 16, "b" * 16, "c" * 16]
    assert wm.merkle_root(ids) == wm.merkle_root(ids)
    assert wm.merkle_root(ids) == wm.merkle_root(list(reversed(ids)))
    assert wm.merkle_root(ids) != wm.merkle_root(ids + ["d" * 16])
    assert len(wm.merkle_root(ids)) == 64
    assert wm.merkle_root([]) == wm.merkle_root([])
    assert wm.merkle_root(["z" * 16]) != wm.merkle_root([])


def test_verify_detects_body_tampering(tmp_path: Path) -> None:
    """正文改动后 verify_text 与 CLI verify 都必须失败。"""
    target = tmp_path / "a.py"
    target.write_text('print("hello")\n', encoding="utf-8")
    assert wm.main(["apply", "--root", str(tmp_path)]) == 0

    ok, errors = wm.verify_text(target.read_text(encoding="utf-8"), ".py")
    assert ok and not errors

    target.write_text(
        target.read_text(encoding="utf-8").replace('print("hello")', 'print("tampered")'),
        encoding="utf-8",
    )
    ok, errors = wm.verify_text(target.read_text(encoding="utf-8"), ".py")
    assert not ok
    assert any("File-ID 不匹配" in error for error in errors)
    assert wm.main(["verify", "--root", str(tmp_path)]) == 1


def test_build_and_verify_manifest(tmp_path: Path) -> None:
    """manifest 只含受管文件；篡改正文后 verify_manifest 报错。"""
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "note.md").write_text("# 标题\n\n正文\n", encoding="utf-8")
    (tmp_path / "LICENSE").write_text("MIT\n", encoding="utf-8")
    (tmp_path / "requirements.txt").write_text("pytest\n", encoding="utf-8")
    (tmp_path / "prices.json").write_text('{"a": 1}\n', encoding="utf-8")
    cache = tmp_path / "__pycache__"
    cache.mkdir()
    (cache / "ignored.py").write_text("y = 2\n", encoding="utf-8")

    assert wm.main(["apply", "--root", str(tmp_path)]) == 0
    manifest = wm.build_manifest(tmp_path)

    assert manifest["tool"] == "sentinel-watermark"
    assert manifest["version"] == "1.0.0"
    assert manifest["protocol"] == "SENTINEL-CREATIVE-2026-FNHIQ23"
    assert manifest["file_count"] == 2
    assert [record["path"] for record in manifest["files"]] == ["a.py", "docs/note.md"]
    assert wm.merkle_root([r["file_id"] for r in manifest["files"]]) == manifest["merkle_root"]
    assert all(record["watermarked"] for record in manifest["files"])
    assert all(record["license"] == "MIT" for record in manifest["files"])
    for record in manifest["files"]:
        raw = (tmp_path / record["path"]).read_bytes()
        assert record["size"] == len(raw)
        assert record["sha256"] == wm.hashlib.sha256(raw).hexdigest()

    written = wm.write_manifest(manifest, tmp_path)
    assert written.exists()
    on_disk = json.loads(written.read_text(encoding="utf-8"))
    assert on_disk == manifest
    assert wm.verify_manifest(tmp_path, on_disk) == (True, [])
    assert wm.main(["verify", "--root", str(tmp_path)]) == 0

    target = tmp_path / "a.py"
    target.write_bytes(target.read_bytes().replace(b"x = 1", b"x = 999"))
    ok, errors = wm.verify_manifest(tmp_path, on_disk)
    assert not ok
    assert any("File-ID" in error for error in errors)
    assert any("SHA-256" in error for error in errors)


def test_zwsp_roundtrip_and_idempotency() -> None:
    """零宽标签可逆、幂等，且不影响正文 File-ID 的校验。"""
    tag = "SENTINEL-溯源-2026"
    text = "# 文档\n\n正文\n"
    embedded = wm.embed_zwsp(text, tag)

    assert embedded.startswith(text)
    assert wm.ZWSP in embedded and wm.ZWNJ in embedded
    assert wm.extract_zwsp(embedded) == tag
    assert wm.strip_zwsp(embedded) == text
    assert wm.embed_zwsp(embedded, tag) == embedded
    assert wm.extract_zwsp(text) == ""

    injected = wm.inject_header(text, ".md", tag=tag)
    assert wm.extract_zwsp(injected) == tag
    body = wm.strip_header(injected, ".md")
    assert wm.strip_zwsp(body) == text
    assert _header_file_id(injected) == wm.compute_file_id(body)
    assert wm.verify_text(injected, ".md") == (True, [])


def test_cli_dry_run_and_exclude(tmp_path: Path) -> None:
    """--dry-run 不写盘，--exclude 可排除指定文件。"""
    for rel in ("a.py", "b.py", "web/c.html"):
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("content\n", encoding="utf-8")

    assert wm.main(["apply", "--root", str(tmp_path), "--dry-run", "--exclude", "b.py"]) == 0
    assert not wm.has_watermark((tmp_path / "a.py").read_text(encoding="utf-8"), ".py")

    assert wm.main(["apply", "--root", str(tmp_path), "--exclude", "b.py"]) == 0
    assert wm.has_watermark((tmp_path / "a.py").read_text(encoding="utf-8"), ".py")
    assert not wm.has_watermark((tmp_path / "b.py").read_text(encoding="utf-8"), ".py")
    assert wm.has_watermark((tmp_path / "web/c.html").read_text(encoding="utf-8"), ".html")

    assert wm.main(["manifest", "--root", str(tmp_path), "--dry-run"]) == 0
    assert not (tmp_path / "MANIFEST.json").exists()


def test_import_and_run_without_network(tmp_path: Path) -> None:
    """禁止 socket 后仍能 import 模块并计算 Merkle root（零网络）。"""
    script = """
import socket

def blocked(*args, **kwargs):
    raise RuntimeError("network is disabled in this test")

socket.socket = blocked
socket.create_connection = blocked
from tools import watermark
assert len(watermark.merkle_root(["a" * 16])) == 64
assert watermark.extract_zwsp(watermark.embed_zwsp("x", "tag")) == "tag"
print("offline-ok")
"""
    env = os.environ.copy()
    env["PYTHONPATH"] = str(REPO_ROOT)
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=str(tmp_path),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "offline-ok" in result.stdout


def test_html_doctype_stays_first_line(tmp_path: Path) -> None:
    """HTML 水印头必须放在 DOCTYPE 之后，否则浏览器进入 quirks mode。"""
    html = "<!DOCTYPE html>\n<html lang=\"zh-CN\">\n<head></head>\n<body>hi</body>\n</html>\n"
    f = tmp_path / "page.html"
    f.write_text(html, encoding="utf-8")
    wm.apply_to_file(f, ".html") if hasattr(wm, "apply_to_file") else None
    # 用 CLI apply 保证走真实路径
    import subprocess as _sp
    _sp.run([sys.executable, "-m", "tools.watermark", "apply", "--root", str(tmp_path)],
            env={**os.environ, "PYTHONPATH": str(REPO_ROOT)}, capture_output=True, text=True)
    out = f.read_text(encoding="utf-8")
    assert out.startswith("<!DOCTYPE html>"), "DOCTYPE 必须保持首行"
    assert "SENTINEL provenance marker" in out, "应注入水印头"
    ok, errs = wm.verify_text(out, ".html")
    assert ok, errs
