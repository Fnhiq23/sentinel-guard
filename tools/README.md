<!--
SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
SPDX-License-Identifier: MIT
SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
File-ID: d8a332bb2f7234c3
-->

# SENTINEL 溯源水印工具（`tools.watermark`）

纯标准库（仅 `hashlib` / `json` / `argparse` 等），**import 与运行都不发起网络请求**。
本工具只负责"打标 + 自证"，由主 agent 在所有专员交付后统一对全仓库执行，模块自身不会自动改动项目文件。

## 1. 显式 SPDX 水印

`apply` 会在每个受管文件顶部写入（注释符按语言替换）：

```
SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
SPDX-License-Identifier: MIT
SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
File-ID: <正文 SHA-256 前 16 位>
```

- Python / YAML / TOML / Shell → `# `；JS / TS / CSS / Go / Java 等 → `// `；SQL → `-- `；
  HTML / Markdown 等 → `<!-- ... -->` 整块包裹（HTML 注释在 Markdown 中不渲染，安全）。
- **幂等**：文件顶部已有结构完整的水印头时跳过；`--force` 可按当前正文重新生成。
- **许可分层保留**：`--force` 重注时会读取原文件的 `SPDX-License-Identifier` 并原样保留——标为 `Proprietary` 的专有核心不会被错误冲成 `MIT`。`MANIFEST.json` 的 `license` 字段同步记录每个文件的真实许可（见 `LICENSING.md`）。
- **File-ID 防篡改**：File-ID = *去掉水印头后的正文* 的 SHA-256 前 16 位。`verify` 会重新剥离头部并计算哈希，
  正文一旦被改动即报告 `File-ID 不匹配`。对应 API：`strip_header(content, ext) -> body`。
- 有 shebang 的文件会把水印头放在 shebang 之后；UTF-8 BOM 与 CRLF 均被保留。

### 跳过规则

以下对象不注入、不计入 manifest：

| 类别 | 对象 | 原因 |
| --- | --- | --- |
| 目录 | `.git/`、`__pycache__/`、`.pytest_cache/`、`.mypy_cache/`、`.ruff_cache/`、`.venv/`、`venv/`、`node_modules/` | 元数据/缓存/依赖 |
| 文件 | `LICENSE`、`NOTICE`、`requirements.txt` | 许可证原文与依赖清单不适合加注释 |
| 扩展名 | `.json`（含 `MANIFEST.json`）、`.txt`、无扩展名文件 | JSON 等格式无合法注释语法；manifest 是生成物，避免自引用 |
| 追加 | `--exclude PATTERN`（可重复） | 匹配相对路径、文件名或 glob，如 `--exclude 'web/*'` |

## 2. CLI 用法

```bash
# 只报告会改哪些文件，不写盘
python -m tools.watermark apply --root . --dry-run

# 实际注入
python -m tools.watermark apply --root .

# 重新生成已有水印（正文变化后同步 File-ID）
python -m tools.watermark apply --root . --force

# 校验水印；若根目录存在 MANIFEST.json 会一并校验
python -m tools.watermark verify --root .

# 生成优先权清单（UTF-8，indent=2，ensure_ascii=False）
python -m tools.watermark manifest --root .

# Markdown / HTML 追加不可见溯源标签（可选，默认关闭）
python -m tools.watermark embed-tag --root . --embed-tag 'SENTINEL-2026-FNHIQ23'
```

等价的扁平写法也支持：`python -m tools.watermark --root . --apply` / `--verify` / `--manifest`，
以及 `--root . --dry-run`（默认按 `apply --dry-run` 处理）。

退出码：`0` 表示成功；`1` 表示发现校验错误或读写错误；`2` 表示参数错误。

## 3. 优先权证明 manifest

`MANIFEST.json` 结构：

```json
{
  "tool": "sentinel-watermark",
  "version": "1.0.0",
  "generated_at": "2026-01-01T00:00:00+00:00",
  "protocol": "SENTINEL-CREATIVE-2026-FNHIQ23",
  "merkle_root": "...",
  "file_count": 0,
  "files": [
    {"path": "guard/policy.py", "file_id": "...", "size": 0,
     "sha256": "...", "license": "MIT", "watermarked": true}
  ]
}
```

- `merkle_root(ids)`：把所有 `file_id` 排序，逐层两两 SHA-256 合并；奇数个节点复制最后一个；
  空集合返回 `SHA-256(b"")`。相同输入必定得到相同 root。
- `build_manifest(root) -> dict` 遍历受管文件，记录 `file_id`、**含完整水印的** `size` / `sha256`、
  `license` 与 `watermarked` 状态。
- `verify_manifest(root, manifest) -> (ok, errors)` 逐项复核 File-ID、文件哈希、大小、水印状态与 Merkle root，
  并拒绝 `..` 路径穿越（manifest 按不可信输入处理）。
- **用途**：把 `merkle_root` 写进 GitHub commit 消息、GitHub Release 说明，或提交到第三方时间戳服务，
  即形成"在此时刻我已拥有这些文件及其内容"的可证明证据。之后任何文件的正文改动都会破坏校验链。
- **外部锚定（✅ 已实施）**：`PROVENANCE-ANCHOR.json` + `.ots` 把当前 root 提交到 OpenTimestamps 公共日历，
  形成带比特币区块哈希的时间戳证据。重建流程：改完代码 → `watermark apply --force` → `watermark manifest`
  → 重新生成 `PROVENANCE-ANCHOR.json` → `ots stamp PROVENANCE-ANCHOR.json`。验真 API：`/api/ip/seal`、`/api/trust/verify`。

## 4. 零宽字符水印（可选，诚实说明）

`embed_zwsp(text, tag)` 把 tag 的 UTF-8 比特流用 U+200B（0）/ U+200C（1）编码，
首尾以 U+FEFF 标记，追加到文本末尾；`extract_zwsp(text) -> tag` 解码；重复嵌入会先移除旧标签，幂等。
仅用于 Markdown / HTML 等文档，**不用于 Python 代码**（避免语法破坏）。

> 这只是**溯源威慑手段**：复制、重新排版、格式化或有意清洗都可能移除这些字符。
> 它不能替代 SPDX 显式声明，也不能替代 manifest + Merkle root 的时间证明。
> 真正的"可证明优先权"来自公开可验证的 Merkle root 与第三方时间戳。

## 5. Python API

```python
from tools.watermark import (
    build_manifest, compute_file_id, embed_zwsp, extract_zwsp, has_watermark,
    inject_header, merkle_root, strip_header, verify_manifest, verify_text,
)

body = strip_header(content, ".py")
assert compute_file_id(body) == "0123456789abcdef"  # 与头部 File-ID 一致
ok, errors = verify_text(content, ".py")
manifest = build_manifest(".")
ok, errors = verify_manifest(".", manifest)
```

`inject_header` / `embed_zwsp` 均返回新文本、不修改输入；`iter_managed_files(root, excludes)`
返回排序后的受管文件路径列表，方便批处理。
