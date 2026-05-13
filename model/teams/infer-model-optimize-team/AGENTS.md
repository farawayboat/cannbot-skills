---
name: infer-model-optimize-team
description: 已迁移到 plugins-official/model-infer-optimize 的兼容入口。
mode: primary
skills:
  - model-infer-optimize
permission:
  external_directory: allow
---

# NPU 模型推理优化已迁移

本旧 team 目录已迁移到：

```text
plugins-official/model-infer-optimize/
```

请优先使用新的 plugin 入口：

```bash
cd plugins-official/model-infer-optimize
bash init.sh project <opencode|claude|trae|cursor>
```

Claude Code plugin 安装入口：

```text
/plugin install model-infer-optimize@cannbot
```

旧目录仅保留兼容指引，不再维护独立 workflow 正本。
