# NPU 模型推理优化迁移说明

NPU 模型推理优化 team 已迁移到 plugin 结构：

```text
plugins-official/model-infer-optimize/
```

## 推荐使用方式

Claude Code plugin 安装：

```text
/plugin marketplace add https://gitcode.com/cann/cannbot-skills.git
/plugin install model-infer-optimize@cannbot
/reload-plugins
```

脚本安装：

```bash
cd plugins-official/model-infer-optimize
bash init.sh project opencode
bash init.sh project claude
bash init.sh project trae
bash init.sh project cursor
```

旧目录仅保留兼容指引，workflow 正本不再放在 `model/teams/infer-model-optimize-team/`。
