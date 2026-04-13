---
name: memory
description: 使用于开发、调试、测试和知识沉淀场景，帮助 Agent 在项目中初始化、维护和验证三层 memory wiki。
---

# Memory Wiki

把项目级长期记忆维护成一份可直接编辑的 markdown wiki，而不是数据库或检索服务。

## 适用场景

- 需要给项目新建 `memory/` 目录并初始化固定三层结构
- 需要把稳定知识写成 L1 core 条目
- 需要把调试经验、踩坑和决策写成 L2 experience 条目
- 需要在写入后做 lint 和 `CATALOG.md` 重建
- 需要通过技能目录下的 `config.yaml` 配置 `memory_root`
- 需要执行 `memory_import.py scan/apply` 完成旧知识导入

## 工作协议

1. 查询时先 `Grep memory/`，主题较宽再读 `memory/CATALOG.md`
2. 写入前先检查是否已有同主题条目，优先直接编辑
3. 只有找不到合适条目时才运行 `scripts/memory_new.py`
4. 新建或编辑后运行 `scripts/memory_lint.py`
5. 变更条目、链接或状态后运行 `scripts/memory_rebuild_catalog.py`

## 配置

技能目录下的 `config.yaml` 只保留 memory 自身的长期配置，当前只使用：

```yaml
paths:
  memory_root: "memory"
```

`memory_root` 按 project root 相对路径解释，不写死在脚本里。

## 导入工作流

旧知识导入走 `scripts/memory_import.py` 的两阶段流程：

1. `scan` 扫描旧 `docs/knowledge/notes/`，生成 manifest、unresolved 报告和分类报告，不修改 `memory/`
2. `apply` 读取 manifest，在一个全新的目标 `memory/` 中落库，然后执行 lint 和 `CATALOG.md` 重建

导入范围、类别映射和 unresolved 规则见 `references/import.md`。

## 脚本入口

```bash
python skills/memory/scripts/memory_init.py --project-root /path/to/project
python skills/memory/scripts/memory_new.py --memory-root /path/to/project/memory ...
python skills/memory/scripts/memory_lint.py --memory-root /path/to/project/memory
python skills/memory/scripts/memory_rebuild_catalog.py --memory-root /path/to/project/memory
```

## 参考

- frontmatter 规则：`references/frontmatter.md`
- wikilink 规则：`references/wikilinks.md`
- 分层判断：`references/layering.md`
- 写作建议：`references/writing.md`
