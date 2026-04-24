---
description: Execute full UT test for specified repository and generate test report
---

执行全量 UT 测试，分析目标：$ARGUMENTS

如果没有指定仓库，默认测试 ops-nn。

---

## 报告与 Issue 输出规范

> **遵循统一规范**: 详见 `templates/issue_workflow_spec.md`

### 目录结构

```
reports/
└── ut-test-report/
    ├── {repo}_ut_test_report_{timestamp}.md
    ├── issues/
    │   └── {repo}_ut_failure_issue_{timestamp}.md
    └── his/
```

### Issue 自动生成规则

**触发时机**: 测试完成后，发现阻塞问题

| 问题类型 | Issue 类型 | 自动生成 |
|---------|-----------|---------|
| 段错误阻塞 | Bug-Report | ✅ 自动生成 |
| 测试执行失败 | Bug-Report | ✅ 自动生成 |

---

## 报告格式要求

按统一报告模板生成测试报告（详见 `templates/unified_report_template.md`），包含问题详情和解决方案：

### 报告结构

```markdown
# {repo} 全量 UT 测试执行报告

## 报告元信息
- 测试日期、仓库、测试命令

## 执行摘要
- 测试执行状态
- 问题汇总表格

## 问题分类与统计
- 按问题类型统计
- 按严重程度统计

## 问题详情记录
- 每个问题的详细信息
- 执行命令、错误输出、根因分析
- 解决方案/修复建议

## 测试统计结果
- 测试套件表格
- 总体统计
- 被跳过测试说明

## UT 测试类型说明
- 4种 UT 类型说明

## GitCode Issue 文件
- 已生成的 Issue 文件列表

## 附录
- 测试环境详情
```

### 问题记录格式

| 字段 | 内容 |
|------|------|
| **执行命令** | 触发问题的具体命令 |
| **问题描述** | 错误输出、根因分析、影响范围 |
| **问题解决方案（已解决）** | 临时解决方法、验证结果 |
| **问题修复建议（未解决）** | 临时规避方案、排查建议、永久修复建议 |

---

## 执行步骤

### 1. 环境准备

```bash
# 清理旧的构建目录和 gcov 数据
cd $ARGUMENTS
rm -rf build
```

### 2. 构建 UT 测试

```bash
# 禁用自动执行测试，只构建
cd build
cmake -DENABLE_TEST=TRUE -DENABLE_UT_EXEC=OFF ..
make $ARGUMENTS_op_host_ut -j8
```

### 3. 执行测试并记录结果

```bash
# 设置必要的环境变量
export BUILD_PATH="$(pwd)/build"

# 执行测试
cd tests/ut/op_host
./$ARGUMENTS_op_host_ut 2>&1 | tee /tmp/ut_output.txt
```

### 4. 问题识别与分类

遇到问题时按以下逻辑处理：

| 问题类型 | 处理方式 |
|---------|---------|
| 🔴 阻塞问题（段错误） | 尝试修复；无法修复时记录并跳过，继续执行其他测试 |
| 🟡 非阻塞问题（警告） | 记录问题和解决方案 |
| ❌ 单个测试失败 | 记录失败测试名称 |

如果遇到段错误阻塞，使用规避方案继续执行：
```bash
# 跳过问题测试套件
./$ARGUMENTS_op_host_ut --gtest_filter="-{TestSuite}*" 2>&1 | tee /tmp/ut_skip_output.txt
```

### 5. 生成报告与 Issue 文件

> **遵循统一规范**: 详见 `templates/issue_workflow_spec.md`

```bash
timestamp=$(date +"%Y%m%d_%H%M%S")

# 创建报告目录
mkdir -p reports/ut-test-report/issues

# 报告路径
report_file="reports/ut-test-report/${repo}_ut_test_report_${timestamp}.md"

# Issue 文件路径
issue_file="reports/ut-test-report/issues/${repo}_ut_failure_issue_${timestamp}.md"

# 使用统一模板生成报告
# 模板路径: templates/unified_report_template.md

# 为阻塞问题自动生成 Issue
# Issue 类型: Bug-Report
```

---

## 完成后确认

- [ ] 已清理 build 目录
- [ ] 已设置 BUILD_PATH 环境变量
- [ ] 已执行全量 UT 测试
- [ ] 已识别并分类所有问题（阻塞/非阻塞、已解决/未解决）
- [ ] 已按标准格式记录问题详情
- [ ] 已统计测试结果（测试套件、通过数、失败数）
- [ ] 已生成 `reports/ut-test-report/{repo}_ut_test_report_{timestamp}.md`
- [ ] 已生成 Issue 文件（阻塞问题自动生成）
- [ ] 已遵循统一规范 `templates/issue_workflow_spec.md`

---

## 示例用法

- `/ut-test-report ops-cv` - 执行 ops-cv 全量 UT 测试并生成报告
- `/ut-test-report ops-nn` - 执行 ops-nn 全量 UT 测试并生成报告
- `/ut-test-report ops-transformer` - 执行 ops-transformer 全量 UT 测试并生成报告

---

## 输出报告路径

`reports/ut-test-report/{repo}_ut_test_report_{timestamp}.md`

例如：`reports/ut-test-report/ops_cv_ut_test_report_20260427_173045.md`