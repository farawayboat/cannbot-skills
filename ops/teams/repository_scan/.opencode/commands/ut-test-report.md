---
description: Execute full UT test for specified repository and generate test report
---

执行全量 UT 测试，分析目标：$ARGUMENTS

如果没有指定仓库，默认测试 ops-nn。

---

## 报告格式要求

按标准化格式生成测试报告，包含问题详情和解决方案：

### 报告结构

```
一、报告标题与元信息
- 测试日期、仓库、测试命令

二、测试执行状态与问题汇总
- 问题汇总表格（序号、问题、严重程度、状态）

三、问题详情记录（每个问题按以下格式）
- 执行命令
- 问题描述（错误输出、根因分析、影响范围）
- 问题解决方案（已解决）：临时解决方法 + 验证结果
- 问题修复建议（未解决）：临时规避方案 + 排查建议 + 永久修复建议

四、测试统计结果
- 测试套件表格（测试套件、测试用例数、通过数、状态）
- 总体统计表格
- 被跳过/未执行的测试说明

五、UT 测试类型说明
- op_host_ut / op_api_ut / op_kernel_ut / aicpu_op_kernel_ut

六、报告元信息
- 报告路径、测试环境、测试结果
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

### 5. 生成报告

使用模板生成标准化报告：
- 模板路径：`.opencode/skills/ut-test-report/templates/ut_test_report_template.md`
- 输出路径：`reports/$ARGUMENTS_ut_test_report_{date}.md`

---

## 完成后确认

- [ ] 已清理 build 目录
- [ ] 已设置 BUILD_PATH 环境变量
- [ ] 已执行全量 UT 测试
- [ ] 已识别并分类所有问题（阻塞/非阻塞、已解决/未解决）
- [ ] 已按标准格式记录问题详情
- [ ] 已统计测试结果（测试套件、通过数、失败数）
- [ ] 已生成 `reports/$ARGUMENTS_ut_test_report_{date}.md`

---

## 示例用法

- `/ut-test-report ops-cv` - 执行 ops-cv 全量 UT 测试并生成报告
- `/ut-test-report ops-nn` - 执行 ops-nn 全量 UT 测试并生成报告
- `/ut-test-report ops-transformer` - 执行 ops-transformer 全量 UT 测试并生成报告

---

## 输出报告路径

`reports/$ARGUMENTS_ut_test_report_{YYYY-MM-DD}.md`

例如：`reports/ops_cv_ut_test_report_2026-04-27.md`