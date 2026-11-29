<!--
SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
SPDX-License-Identifier: MIT
SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
File-ID: 1296eef08482528e
-->

## 改动动机

<!-- 关联 issue，如 Closes #12。说明为什么需要这个改动。 -->

## 改动内容

<!-- 简述改了哪些模块。 -->

## 验证方式

<!-- 如何验证正确性？贴上命令与关键输出。 -->

```bash
PYTHONPATH=. python -m pytest -q tests/
```

## 对检测的影响（如涉及检测逻辑）

- 误报风险：
  <!-- 新信号是否可能误杀正常等待？ -->
- 新增测试：
  <!-- 列出新增的正样本（应放行）与负样本（应拦截） -->

## 清单

- [ ] 已运行测试且全部通过
- [ ] 新增逻辑附带正/负样本测试
- [ ] 未包含任何密钥、token 或个人敏感信息
