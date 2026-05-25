# Link Checker Skill - 使用指南

## 📦 安装位置

```
{当前工作目录}/.opencode/skills/link-checker/
├── SKILL.md          # 详细技能说明
├── README.md         # 快速开始指南
├── scan_links.py     # 扫描脚本
└── fix_links.sh      # 修复脚本
```

> **路径规则**：所有路径默认基于**当前工作目录**。例如：
> - 当前工作目录为 `/path/to/project/`，仓库名为 `ops-transformer`
> - 则扫描路径 = `/path/to/project/ops-transformer/`

## 🚀 快速使用

### 1. 扫描仓库断链

```bash
# 在任意包含 ops-transformer/ 目录的工作目录下执行
python3 .opencode/skills/link-checker/scan_links.py ops-transformer

# 或指定绝对路径
python3 .opencode/skills/link-checker/scan_links.py ops-nn --repo_root /path/to/ops-nn

# 扫描其他仓库
python3 .opencode/skills/link-checker/scan_links.py ops-nn
python3 .opencode/skills/link-checker/scan_links.py ops-cv
python3 .opencode/skills/link-checker/scan_links.py ops-math
```

### 2. 修复断链

```bash
# 修复断链（会提示确认）
bash .opencode/skills/link-checker/fix_links.sh ops-math
bash .opencode/skills/link-checker/fix_links.sh ops-transformer
```

## 📊 扫描结果示例

```
================================================================================
扫描统计
================================================================================
扫描md文件数: 722个
检查链接数: 3393个
发现断链数: 98个
断链率: 2.89%

================================================================================
断链分类统计
================================================================================
URL编码问题: 84个 (85.7%)
路径错误(缺少zh层级): 12个 (12.2%)
源码文件不存在: 2个 (2.0%)
```

## 🔧 支持修复的问题

| 问题类型 | 修复方式 | 示例 |
|---------|---------|------|
| **URL编码** | 自动修复 | `%26` → `&` |
| **缺少zh层级** | 自动修复 | `docs/context/` → `docs/zh/context/` |
| **context路径错误** | 自动修复 | `context/quick_install` → `install/quick_install` |
| **双斜杠** | 自动修复 | `//zh` → `/zh` |
| **文件缺失** | 手动处理 | 需要创建缺失的文件 |

## 📈 各仓库扫描结果

| 仓库 | md文件数 | 断链数 | 断链率 | 质量评级 |
|------|---------|--------|--------|---------|
| ops-cv | 138 | 0 | 0% | ⭐⭐⭐⭐⭐ 优秀 |
| ops-nn | 819 | 5 | 0.17% | ⭐⭐⭐⭐ 良好 |
| ops-transformer | 420 | 31 | 2.1% | ⭐⭐⭐ 中等 |
| ops-math | 722 | 98 | 2.89% | ⭐⭐ 需改进 |

## 💡 使用技巧

### 批量扫描所有仓库

```bash
#!/bin/bash
for repo in ops-transformer ops-nn ops-cv ops-math; do
    echo "扫描 $repo..."
    python3 .opencode/skills/link-checker/scan_links.py $repo
    echo ""
done
```

### 批量修复所有仓库

```bash
#!/bin/bash
for repo in ops-transformer ops-nn ops-math; do
    echo "修复 $repo..."
    echo "y" | bash .opencode/skills/link-checker/fix_links.sh $repo
done
```

## 📝 报告位置

扫描报告会保存在：
- 控制台输出：实时显示
- 文件报告：`/tmp/{仓库名}_broken_links_report.txt`

## ⚠️ 注意事项

1. **修复前备份**：建议先提交代码或创建备份
2. **验证结果**：修复后重新扫描确认
3. **手动检查**：部分问题需要手动处理
4. **测试环境**：建议在测试分支先验证修复效果

## 🆘 常见问题

**Q: 为什么有些断链无法修复？**  
A: 源码文件缺失、目录不存在等问题需要手动创建对应文件。

**Q: 修复后如何验证？**  
A: 重新运行扫描脚本，检查断链数是否减少。

**Q: 可以撤销修复吗？**  
A: 可以使用 `git checkout -- .` 撤销未提交的修改。

## 📚 相关文档

- 详细技能说明：`SKILL.md`
- 扫描脚本：`scan_links.py`
- 修复脚本：`fix_links.sh`

---

**创建时间**: 2026-04-09  
**维护者**: OpenCode Team