---
description: Scan operator documentation completeness (README.md + aclnn API docs)
---

执行算子文档完备性扫描，分析目标：$ARGUMENTS

如果没有指定仓库，默认扫描 ops-cv。

支持的仓库类型：
- ops-math
- ops-nn
- ops-transformer
- ops-cv

---

## 报告与 Issue 输出规范

> **遵循统一规范**: 详见 `templates/issue_workflow_spec.md`

### 目录结构

```
reports/
└── {YYYYMMDD}/                           # 日期目录
    └── {repo}/                           # 仓库目录
        ├── scan-op-doc-completeness_report_{HHMMSS}.md
        └── issues/
            ├── readme_missing_issue_{HHMMSS}.md
            └── aclnn_doc_missing_issue_{HHMMSS}.md
```

### Issue 自动生成规则

**触发时机**: 扫描完成后，发现文档缺失

| 问题类型 | Issue 类型 | 自动生成 |
|---------|-----------|---------|
| README.md 缺失 | Documentation | ✅ **所有缺失自动生成** |
| aclnn API 文档缺失 | Documentation | ✅ **所有缺失自动生成** |

---

## 判断规则

### README.md 判断规则

| 场景 | README内容要求 |
|-----|---------------|
| 有算子源码（存在 op_host/op_kernel 等） | 介绍算子规格：功能说明、输入输出、数据类型支持等 |
| 无算子源码（仅有空目录结构） | 固定一句话引导用户贡献算子源码 |

### aclnn API文档判断规则

| ACLNNTYPE | op_api/aclnn | 是否需要docs/aclnn*.md |
|-----------|-------------|----------------------|
| `aclnn` 或 `aclnn_inner` | CMake自动生成 | ✅ 必须有 |
| `aclnn_exclude` + 有 `aclnn_*.cpp` | 手动实现 | ✅ 必须有 |
| `aclnn_exclude` + 无 `aclnn_*.cpp` | 无aclnn接口 | ❌ 无需 |

---

## 报告格式要求

采用 Issue 友好格式，便于直接转换为 GitCode Issue 提交：

### 报告结构

```
一、扫描概览
- 统计摘要表格

二、缺失详情汇总表
- README.md 缺失详情
- aclnn API文档缺失详情
- 不应存在的占位文档

三、问题详情（Issue格式）
- 每个缺失项按 Issue 模板组织

四、判断规则说明
```

### Issue 格式字段

| 字段 | 内容 |
|------|------|
| **标题** | `[Documentation|文档反馈]: 补充/删除 {算子名} 的 {文档类型}` |
| **Document Link** | 缺失文档的预期路径 |
| **Issues Section** | 当前状态描述 |
| **Existing Issues** | 文档缺失的影响 |
| **Expected Behavior** | 应创建的文档内容要求 |
| **Suggested Fix** | 参考文档或具体操作建议 |

---

## 执行流程

Step 1: 扫描算子目录
Step 2: 检查 ACLNNTYPE
Step 3: 检查 op_api/aclnn 文件
Step 4: 检查文档状态
Step 5: 综合判定并生成报告（Issue格式）

---

## 完成后确认

- [ ] 已输出判断规则说明
- [ ] 已输出统计摘要表格
- [ ] 已输出 README 缺失详情
- [ ] 已输出 aclnn 文档缺失详情
- [ ] 已输出不应存在的占位文档（如有）
- [ ] 已生成报告 `reports/{date}/{repo}/scan-op-doc-completeness_report_{time}.md`
- [ ] 已生成 Issue 文件（所有缺失自动生成）
- [ ] 问题详情已按 Issue 格式组织
- [ ] 已遵循统一规范 `templates/issue_workflow_spec.md`

示例用法：
- `/scan-op-doc-completeness ops-cv` - 扫描 ops-cv 算子文档完备性
- `/scan-op-doc-completeness ops-nn` - 扫描 ops-nn 算子文档完备性
- `/scan-op-doc-completeness` - 默认扫描 ops-cv