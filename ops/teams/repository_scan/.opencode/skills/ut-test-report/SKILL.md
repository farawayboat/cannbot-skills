---

name: ut-test-report
description: Ascend C 算子仓库全量 UT 测试执行与报告生成技能。用于执行 ops-math/ops-nn/ops-transformer/ops-cv 仓库的全量 UT 测试（op_host/op_api/op_kernel），记录测试结果，识别阻塞问题，按标准格式生成测试报告，自动为阻塞问题生成 Issue 文件。当用户需要执行全量 UT 测试、分析测试失败原因、生成 UT 测试报告时使用。
---

# 仓库全量 UT 测试报告

## 概述

本技能用于执行 Ascend C 算子仓库的全量 UT 测试，并按标准格式生成测试报告，帮助：
- 执行全量 UT 测试并收集结果
- 识别阻塞和非阻塞问题
- 提供问题解决方案和修复建议
- 输出结构化测试报告
- **自动生成 Issue 文件**（针对阻塞问题）

---

## 输出目录结构

```
reports/
└── ut-test-report/                               # 本 Skill 专属目录
    ├── {repo}_ut_test_report_{timestamp}.md      # 测试报告
    ├── issues/
    │   └── {repo}_ut_failure_issue_{timestamp}.md # Issue 文件
    └── his/                                      # 历史报告归档
```

---

## 入口参数

| 参数名 | 含义 | 取值约束 | 初值推断 |
|-------|------|---------|---------|
| repo_type | 仓库类型 | 枚举值["ops-math", "ops-nn", "ops-transformer", "ops-cv"] | 根据用户指定或工作目录推断 |
| repo_root | 仓库根目录 | 绝对路径 | 默认为 `{repo_type}/` |
| output_path | 报告输出路径 | 绝对路径 | 默认为 `reports/ut-test-report/{repo}_ut_test_report_{timestamp}.md` |
| skip_tests | 跳过的测试套件 | 正则表达式 | 默认为空，遇到段错误时动态添加 |
| timestamp | 时间戳 | YYYYMMDD_HHMMSS | 默认自动获取当前时间 |

**时间戳获取**：
```bash
timestamp=$(date +"%Y%m%d_%H%M%S")
# 例：20260427_173045
```

---

## UT 测试类型

`bash build.sh -u` 会触发以下 4 种 UT 测试：

| UT 类型 | 目标名称 | 测试内容 | 测试文件位置 | 依赖环境 |
|---------|---------|---------|-------------|---------|
| op_host_ut | `{repo}_op_host_ut` | tiling 参数推导 + infershape shape 推导 | `tests/ut/op_host/` | BUILD_PATH 环境变量 |
| op_api_ut | `{repo}_op_api_ut` | aclnn 接口调用测试 | `tests/ut/op_api/` | ACLNN 库 |
| op_kernel_ut | `{repo}_op_kernel_ut` | AscendC kernel 实现（需 NPU） | `tests/ut/op_kernel/` | NPU 硬件或仿真器 |
| aicpu_op_kernel_ut | `{repo}_aicpu_op_kernel_ut` | AICPU kernel 实现 | `tests/ut/op_kernel_aicpu/` | AICPU 环境 |

---

## 执行流程

### Step 1：环境准备

```bash
# 清理旧的构建目录和 gcov 数据
cd {repo_root}
rm -rf build
```

### Step 2：构建 UT 测试

**重要**：必须设置 `CANN_3RD_LIB_PATH` 到仓库内部的 `third_party/` 目录，避免第三方依赖污染 git status。

```bash
# 禁用自动执行测试，只构建
cd {repo_root}/build

# 设置 CANN_3RD_LIB_PATH（关键：指向仓库内部 third_party/ 目录）
cmake -DENABLE_TEST=ON \
      -DENABLE_UT_EXEC=OFF \
      -DTESTS_UT_OPS_TEST=ON \
      -DOP_HOST_UT=ON \
      -DCANN_3RD_LIB_PATH="$(pwd)/../third_party" \
      ..

# 注意：不同仓库的 UT 目标名称可能不同
# ops-math: ops_math_op_host_ut
# ops-nn: ops_nn_op_host_ut  
# ops-transformer: transformer_op_host_ut (而非 ops_transformer_op_host_ut)
make {repo}_op_host_ut -j8
```

**CANN_3RD_LIB_PATH 配置说明**：
- 正确路径：`{repo_root}/third_party` - 依赖下载到仓库内部，已在 .gitignore 中忽略
- 错误路径：当前工作目录或任意目录 - 会导致 gtest/json/pkg 等目录污染 git status

### Step 3：执行测试并记录结果

```bash
# 设置必要的环境变量
export BUILD_PATH="{repo_root}/build"

# 执行测试
cd tests/ut/op_host
./{repo}_op_host_ut 2>&1 | tee /tmp/ut_output.txt
```

### Step 4：问题识别与分类

遇到问题时按以下逻辑处理：

| 问题类型 | 处理方式 | 记录位置 |
|---------|---------|---------|
| 🔴 阻塞问题（段错误） | 尝试修复；无法修复时记录并跳过 | 问题详情记录 |
| 🟡 非阻塞问题（警告） | 记录问题和解决方案 | 问题详情记录 |
| ❌ 单个测试失败 | 记录失败测试名称 | 测试统计表格 |

### Step 5：生成报告

使用模板生成标准化报告，输出到固定位置。

---

## 问题分类体系

### 问题严重程度

| 级别 | 标识 | 说明 | 处理优先级 |
|:---:|:---:|-----|:---------:|
| 阻塞 | 🔴 | 导致测试无法执行或中断 | 高 |
| 非阻塞 | 🟡 | 不影响测试执行，但产生警告 | 中 |
| 信息 | 🟢 | 可忽略的提示信息 | 低 |

### 问题状态

| 状态 | 标识 | 说明 |
|:---:|:---:|-----|
| 已解决 | ✅ | 问题已修复，测试可正常执行 |
| 未解决 | ❌ | 问题待修复，提供临时规避方案 |

---

## 问题记录格式

每个问题按以下结构记录：

### 执行命令

```bash
# 触发问题的具体命令
cd {repo_root} && bash build.sh -u
```

### 问题描述

- **错误输出**：实际的错误信息
- **根因分析**：问题的根本原因
- **影响范围**：受影响的测试套件/测试用例数量

### 问题解决方案（已解决）

- **临时解决方法**：立即可用的解决方案
- **验证结果**：解决后的执行结果

### 问题修复建议（未解决）

- **临时规避方案**：跳过问题继续执行的方案
- **排查建议**：定位问题的具体步骤
- **永久修复建议**：根本性修复方案（可选）

---

## 常见问题类型

### 1. BUILD_PATH 环境变量缺失

| 字段 | 内容 |
|-----|------|
| 问题描述 | 测试可执行文件依赖 BUILD_PATH 环境变量，但 CMake 未正确传递 |
| 错误输出 | `getenv BUILD_PATH failed.` + `Segmentation fault` |
| 根因 | CMakeLists.txt 的 POST_BUILD 命令遗漏环境变量传递 |
| 解决方案 | 手动设置 `export BUILD_PATH="{repo_root}/build"` 或修改 CMakeLists.txt |

### 2. 段错误阻塞测试

| 字段 | 内容 |
|-----|------|
| 问题描述 | 特定测试套件执行时触发段错误 |
| 错误输出 | `Segmentation fault` |
| 影响范围 | 阻塞后续测试执行 |
| 规避方案 | 使用 `--gtest_filter="-{TestSuite}*"` 跳过 |
| 排查建议 | 使用 gdb 定位崩溃位置 |

### 3. gcov 版本不匹配

| 字段 | 内容 |
|-----|------|
| 问题描述 | build 目录残留旧版本 GCC 的覆盖率数据 |
| 错误输出 | `libgcov profiling error: Version mismatch` |
| 解决方案 | 清理 build 目录后重新构建 |

### 4. UT 顺序执行阻塞

|| 字段 | 内容 |
|-----|------|
|| 问题描述 | build.sh 的 for 循环顺序执行，第一个失败后终止 |
|| 根因 | build.sh 第 1349-1352 行无错误容忍机制 |
|| 规避方案 | 单独构建和运行各 UT 目标 |

### 5. GCC 15.2 缺少 `<algorithm>` 头文件（系统性问题）

|| 字段 | 内容 |
|-----|------|
|| 问题描述 | GCC 15.2 对 `<algorithm>` 头文件依赖更严格，使用 `std::find`、`std::sort`、`std::unique`、`std::any_of` 等函数但未显式包含头文件的代码编译失败 |
|| 错误输出 | `error: 'sort' is not a member of 'std'` 或 `error: no matching function for call to 'find(...)'` |
|| 根因分析 | GCC 15.2 不再通过 `<vector>`、`<list>` 等头文件间接包含 `<algorithm>`，需显式添加 |
|| 影响范围 | 系统性问题，影响 500+ 文件（ops-nn、ops-math 等仓库） |
|| 解决方案 | 添加 `#include <algorithm>` 到受影响文件 |

**修复脚本**：
```bash
# 批量修复缺少 <algorithm> 的文件
cd {repo_root}
for f in $(grep -rE "std::(find|sort|any_of|all_of|unique|find_if|count|count_if|lower_bound|upper_bound)" --include="*.cpp" --include="*.h" -l | grep -v third_party); do
  if ! grep -q "#include <algorithm>" "$f"; then
    sed -i '0,/#include/s/#include/#include <algorithm>\n#include/' "$f"
  fi
done
```

**已确认受影响的文件示例**：
- `math/bias_add_grad/op_host/bias_add_grad_infershape.cpp` (ops-math)
- `conversion/unsqueezev3/op_host/unsqueezev3_infershape.cpp` (ops-math)
- `matmul/mat_mul_v3/op_host/op_tiling/matmul_v3_platform_common.h` (ops-nn)
- `conv/common/op_host/op_tiling/arch35/conv_base_numblocks_decision.cpp` (ops-nn)

---

## 报告输出规范

### 报告路径

```
reports/ut-test-report/{repo}_ut_test_report_{timestamp}.md
```

### 报告结构

```
1. 报告标题与元信息
2. 测试执行状态与问题汇总
3. 问题详情记录（按执行命令-问题描述-解决方案/修复建议格式）
4. 测试统计结果（测试套件表格 + 总体统计）
5. UT 测试类型说明
6. 报告元信息
```

---

## 输出模板

### 统一报告模板

本 Skill 使用统一报告模板，详见 `templates/unified_report_template.md`。

**本 Skill 特殊字段**（在 `{Skill特殊字段区域}` 增加）：

| 字段名称 | 内容说明 |
|---------|---------|
| 测试统计结果 | 测试套件表格（套件名/用例数/通过数/状态） |
| 被跳过测试表格 | 类型/测试内容/原因/测试数量 |
| UT测试类型说明 | 4种UT类型说明表格（类型/内容/位置/依赖） |

### 详细模板

详见 `templates/ut_test_report_template.md`

---

## 快速使用

```opencode
# 执行 ops-cv 仓库全量 UT 测试
/ut-test-report ops-cv

# 执行 ops-nn 仓库全量 UT 测试
/ut-test-report ops-nn
```

---

## 报告示例

```markdown
# ops-cv 仓库全量 UT 测试报告

**测试日期**: 2026-04-27
**仓库**: ops-cv
**测试命令**: `bash build.sh -u`

## 测试执行状态：部分成功（存在阻塞问题）

### 问题汇总

| 序号 | 问题 | 严重程度 | 状态 |
|:---:|-----|:-------:|:----:|
| 1 | BUILD_PATH 环境变量缺失 | 🔴 阻塞 | ✅ 已解决 |
| 2 | ResizeNearestNeighborV2 段错误 | 🔴 阻塞 | ❌ 未解决 |

## 问题详情记录

### 问题 1：BUILD_PATH 环境变量缺失（已解决）
...
```

---

## 技能文件结构

```
.opencode/skills/ut-test-report/
├── SKILL.md                           # 技能描述与流程
└── templates/
    └── ut_test_report_template.md     # 报告模板
```