---
name: examples-test-report
description: Ascend C 算子仓库全量 examples 测试执行与报告生成技能。用于执行 ops-math/ops-nn/ops-transformer/ops-cv 仓库的全量算子 examples 测试（test_aclnn_*.cpp/test_geir_*.cpp），记录测试结果，识别失败问题，按标准格式生成测试报告，自动为失败问题生成 Issue 文件。当用户需要执行全量 examples 测试、分析测试失败原因、生成 examples 测试报告时使用。
---

# 仓库全量 Examples 测试报告

## 概述

本技能用于执行 Ascend C 算子仓库的全量 examples 测试，并按标准格式生成测试报告，帮助：
- 扫描仓库下所有算子的 examples 目录，获取算子列表
- 执行算子样例测试（使用 `bash build.sh --run_example` 命令）
- 收集测试结果（成功/失败）
- 生成测试报告，包含统计信息、问题列表
- **自动生成 Issue 文件**（针对失败问题）

---

## 输出目录结构

```
reports/
└── examples-test-report/                            # 本 Skill 专属目录
    ├── {repo}_examples_test_report_{timestamp}.md  # 测试报告
    ├── issues/
    │   └── {repo}_examples_failure_issue_{timestamp}.md # Issue 文件
    └── his/                                         # 历史报告归档
```

---

## 入口参数

| 参数名 | 含义 | 取值约束 | 初值推断 |
|-------|------|---------|---------|
| repo_type | 仓库类型 | 枚举值["ops-math", "ops-nn", "ops-transformer", "ops-cv"] | 根据用户指定或工作目录推断 |
| repo_root | 仓库根目录 | 绝对路径 | 默认为 `{repo_type}/` |
| output_path | 报告输出路径 | 绝对路径 | 默认为 `reports/examples-test-report/{repo}_examples_test_report_{timestamp}.md` |
| test_mode | 测试模式 | 枚举值["eager", "graph", "all"] | 默认 "eager"（aclnn 测试） |
| skip_ops | 跳过的算子列表 | 正则表达式 | 默认为空 |
| timestamp | 时间戳 | YYYYMMDD_HHMMSS | 默认自动获取当前时间 |

**时间戳获取**：
```bash
timestamp=$(date +"%Y%m%d_%H%M%S")
# 例：20260429_093045
```

---

## Examples 测试类型

`bash build.sh --run_example` 会执行以下测试：

| 测试类型 | 命令格式 | 测试内容 | 测试文件位置 | simulator 支持 |
|---------|---------|---------|-------------|---------------|
| eager 测试 | `bash build.sh --run_example {op} eager` | ACLNN 接口调用测试 | `{算子目录}/examples/test_aclnn_*.cpp` | ✅ 支持 |
| graph 测试 | `bash build.sh --run_example {op} graph` | GEIR 图引擎调用测试 | `{算子目录}/examples/test_geir_*.cpp` | ❌ **不支持** |

> **重要限制**：
> - `--simulator` **仅支持 eager 模式**，graph 模式不支持 simulator
> - graph 模式需要真实的 GE 图引擎运行环境，无法仿真
> - 如果当前 NPU 不支持某算子的 graph 模式，该算子 graph 测试应跳过或需要匹配的 NPU 环境

**测试模式说明**：
| 模式 | 说明 | 测试范围 | simulator |
|------|------|---------|-----------|
| eager | 仅执行 ACLNN 测试 | 所有 test_aclnn_*.cpp | ✅ 可用 |
| graph | 仅执行 GEIR 测试 | 所有 test_geir_*.cpp | ❌ 不可用 |
| all | 执行所有类型测试 | eager + graph | 仅 eager 可用 |

---

## 执行流程

### Step 1：扫描算子 examples 目录

扫描仓库下所有算子的 examples 目录，获取待测试算子列表。

```bash
# 扫描 examples 目录
cd {repo_root}
find . -type d -name "examples" | grep -v third_party | grep -v build | grep -v experimental

# 获取算子列表（带分类）
timestamp=$(date +"%Y%m%d_%H%M%S")
output_file="reports/examples-test-report/{repo}_operator_list.txt"

echo "# {repo} 算子 examples 列表" > ${output_file}
echo "# 生成时间: ${timestamp}" >> ${output_file}
echo "# 格式: 算子名,分类" >> ${output_file}

find . -type d -name "examples" | grep -v third_party | grep -v build | grep -v experimental | while read dir; do
    op_name=$(basename $(dirname $dir))
    if [[ "$op_name" != "." && "$op_name" != "examples" ]]; then
        category=$(basename $(dirname $(dirname $dir)))
        if [[ "$category" != "." ]]; then
            echo "${op_name},${category}"
        fi
    fi
done | sort | uniq >> ${output_file}
```

> **重要**：输出文件必须带仓库名前缀（如 `ops-cv_operator_list.txt`），避免多仓库扫描时文件冲突。

### Step 2：检查 examples 文件

检查每个算子的 examples 目录下是否有测试文件。

```bash
timestamp=$(date +"%Y%m%d_%H%M%S")
output_csv="reports/examples-test-report/{repo}_examples_list.csv"

echo "# {repo} examples 文件列表" > ${output_csv}
echo "# 生成时间: ${timestamp}" >> ${output_csv}
echo "test_type,op_name,file_path" >> ${output_csv}

# 收集 ACLNN examples
find . -path "*examples*" -name "test_aclnn_*.cpp" | grep -v third_party | grep -v build | grep -v experimental | while read f; do
    # 提取算子名
    op=$(echo "$f" | sed -n 's|.*/\([^/]+\)/examples/.*|\1|p')
    echo "aclnn,$op,$f"
done >> ${output_csv}

# 收集 GEIR examples
find . -path "*examples*" -name "test_geir_*.cpp" | grep -v third_party | grep -v build | grep -v experimental | while read f; do
    op=$(echo "$f" | sed -n 's|.*/\([^/]+\)/examples/.*|\1|p')
    echo "geir,$op,$f"
done >> ${output_csv}
```

> **重要**：CSV 文件命名格式为 `{repo}_examples_list.csv`，避免多仓库文件冲突。

### Step 3：检查芯片型号兼容性（关键步骤）

**重要**：每个算子的 README.md 包含"产品支持情况"表格，列出支持的芯片型号。如果当前 NPU 设备与算子支持的型号不匹配，需要使用 simulator 模式仿真。

#### 3.1 获取当前 NPU 设备型号

```bash
# 获取 NPU 设备型号
npu_device=$(npu-smi info | grep -E "^[0-9]+" | awk '{print $2}' | head -1)

# NPU 型号映射到 soc 参数
case "$npu_device" in
    "910B3"|"910B") soc_type="ascend910b" ;;
    "910_93") soc_type="ascend910_93" ;;
    "950"|"950PR"|"950DT") soc_type="ascend950" ;;
    "310P") soc_type="ascend310p" ;;
    "310B") soc_type="ascend310b" ;;
    *) soc_type="unknown" ;;
esac

echo "当前 NPU 设备: $npu_device → $soc_type"
```

#### 3.2 解析算子 README 支持的芯片型号

```bash
# 解析 README 中的产品支持情况表格
readme_path="{算子目录}/README.md"

# 检查是否支持当前芯片
check_chip_support() {
    local readme=$1
    local target_soc=$2
    
    # 提取产品支持情况表格
    support_section=$(grep -A 20 "## 产品支持情况" $readme | grep -E "<term>|√|×")
    
    # 产品名称到 soc 的映射
    # Atlas A2 系列 → ascend910b
    # Atlas A3 系列 → ascend910_93
    # Ascend 950 系列 → ascend950
    # Atlas 推理系列 → ascend310p
    # Kirin X90 → kirinx90
    
    # 检查目标芯片是否在支持列表中（标记为 √）
    case "$target_soc" in
        "ascend910b")
            # 检查 Atlas A2 系列是否标记为 √
            if echo "$support_section" | grep -q "Atlas A2.*√"; then
                return 0  # 支持
            fi
            ;;
        "ascend910_93")
            if echo "$support_section" | grep -q "Atlas A3.*√"; then
                return 0
            fi
            ;;
        "ascend950")
            if echo "$support_section" | grep -q "Ascend 950.*√"; then
                return 0
            fi
            ;;
        "ascend310p")
            if echo "$support_section" | grep -q "Atlas 推理.*√"; then
                return 0
            fi
            ;;
    esac
    
    return 1  # 不支持
}
```

#### 3.3 芯片型号兼容性矩阵

| 产品名称（README） | soc 参数 | NPU 型号 |
|-------------------|---------|---------|
| Atlas A2 训练/推理系列 | ascend910b | 910B, 910B3 |
| Atlas A3 训练/推理系列 | ascend910_93 | 910_93 |
| Ascend 950PR/950DT | ascend950 | 950PR, 950DT |
| Atlas 推理系列 | ascend310p | 310P |
| Atlas 200I/500 A2 推理产品 | ascend310b | 310B |
| Kirin X90 处理器系列 | kirinx90 | - |
| Kirin 9030 处理器系列 | kirin9030 | - |

#### 3.4 选择测试模式

```bash
# 判断是否需要 simulator
if check_chip_support "$readme_path" "$soc_type"; then
    # 当前 NPU 支持，直接测试
    test_cmd="bash build.sh --run_example {op_name} {test_mode}"
    use_simulator=false
else
    # 当前 NPU 不支持，需要特殊处理
    supported_soc=$(get_first_supported_soc "$readme_path")
    
    if [[ "{test_mode}" == "eager" ]]; then
        # eager 模式可使用 simulator
        test_cmd="bash build.sh --run_example {op_name} eager --simulator --soc=${supported_soc}"
        use_simulator=true
        echo "⚠️ 当前 NPU ($soc_type) 不支持 {op_name}, 使用 simulator --soc=${supported_soc}"
    elif [[ "{test_mode}" == "graph" ]]; then
        # graph 模式不支持 simulator，跳过测试
        test_cmd=""
        use_simulator=false
        skip_reason="graph 模式不支持 simulator，当前 NPU ($soc_type) 不支持 {op_name}"
        echo "⚠️ $skip_reason - 跳过测试"
    fi
fi
```

> **关键限制**：
> - **eager 模式**：NPU 不支持时可用 simulator 仿真
> - **graph 模式**：NPU 不支持时 **无法测试**，只能跳过（graph 不支持 simulator）

---

### Step 4：执行 examples 测试

根据芯片兼容性检查结果，选择正确的测试命令执行。

```bash
cd {repo_root}

# 情况1: 当前 NPU 支持 → 直接测试
bash build.sh --run_example {op_name} eager

# 情况2: 当前 NPU 不支持 → simulator 模式仿真
bash build.sh --run_example {op_name} eager --simulator --soc={算子支持的芯片型号}

# 执行 graph 模式测试
bash build.sh --run_example {op_name} graph
```

**测试结果判定**：
| 输出内容 | 状态判定 |
|---------|---------|
| 无报错、执行完成 | ✅ 成功 |
| `[ERROR]` 输出 | ❌ 失败 |
| `Segmentation fault` | ❌ 失败（阻塞） |
| `ERROR: do not have eager examples` | ⚠️ 无测试文件 |
| `芯片型号不匹配` | ⚠️ 需要 simulator 模式 |

### Step 5：收集测试结果

收集每个算子的测试结果，记录到结果文件。

**输出文件**：`reports/examples-test-report/{repo}_test_results.csv`

> **重要**：结果文件带仓库名前缀，避免多仓库冲突。

**结果记录格式**：
```csv
op_name,test_type,result,use_simulator,soc_used,error_message
abs,eager,success,false,,
add,eager,success,false,,
grid_sample,eager,success,true,ascend950,
aipp,graph,failure,true,ascend950,编译失败
crop_and_resize,graph,success,false,,
```

> **新增字段**：`use_simulator` 和 `soc_used` 记录是否使用 simulator 及仿真芯片型号

### Step 6：生成测试报告

汇总测试结果，生成标准化报告。

**报告内容**：
1. 测试执行状态（成功/失败/部分成功）
2. 测试统计结果（总数/成功/失败/跳过）
3. 问题详情列表（失败算子的详细信息）
4. 分类统计表格

### Step 7：生成 Issue 文件

为失败的算子生成 Issue 文件，存放到 `reports/examples-test-report/issues/`。

---

## 问题分类体系

### 问题严重程度

| 级别 | 标识 | 说明 | 处理优先级 |
|:---:|:---:|-----|:---------:|
| 阻塞 | 🔴 | 导致测试无法执行或中断（段错误等） | 高 |
| 失败 | 🟠 | 测试执行但结果不符合预期 | 中 |
| 警告 | 🟡 | 不影响测试执行，但产生警告 | 低 |
| 信息 | 🟢 | 可忽略的提示信息 | 低 |

### 问题状态

| 状态 | 标识 | 说明 |
|:---:|:---:|-----|
| 已解决 | ✅ | 问题已修复，测试可正常执行 |
| 未解决 | ❌ | 问题待修复 |
| 跳过 | ⏭️ | 因环境或依赖问题跳过测试 |

---

## 问题记录格式

每个失败问题按以下结构记录：

### 执行命令

```bash
# 触发问题的具体命令
cd {repo_root} && bash build.sh --run_example {op_name} eager
```

### 问题描述

- **算子名称**：失败的算子
- **测试类型**：eager/graph
- **错误输出**：实际的错误信息
- **根因分析**：问题的根本原因（如可分析）
- **影响范围**：算子 examples 功能验证

### 问题修复建议

- **临时规避方案**：跳过该算子测试
- **排查建议**：定位问题的具体步骤
- **永久修复建议**：根本性修复方案

---

## 常见问题类型

### 1. 无 examples 测试文件

| 字段 | 内容 |
|-----|------|
| 问题类型 | 警告 |
| 错误输出 | `ERROR: {op_name} do not have eager examples` |
| 原因 | 算子缺少 examples 目录或测试文件 |
| 处理 | 记录到跳过列表，不影响整体测试 |

### 2. 段错误阻塞测试

| 字段 | 内容 |
|-----|------|
| 问题类型 | 阻塞 |
| 错误输出 | `Segmentation fault` |
| 影响 | 阻塞后续测试执行 |
| 规避方案 | 添加到 `skip_ops` 列表 |

### 3. 编译失败

| 字段 | 内容 |
|-----|------|
| 问题类型 | 失败 |
| 错误输出 | `error: ...` |
| 厸因 | examples 文件代码问题或依赖缺失 |
| 排查建议 | 检查 examples 文件语法、确认 CANN 环境 |

### 4. 运行时错误

| 字段 | 内容 |
|-----|------|
| 问题类型 | 失败 |
| 错误输出 | `ACL error: ...` 或 `GE error: ...` |
| 厸因 | ACL/GE 运行时环境问题 |
| 排查建议 | 检查 CANN 安装、确认 NPU 可用 |

### 5. 依赖库缺失

| 字段 | 内容 |
|-----|------|
| 问题类型 | 阻塞 |
| 错误输出 | `cannot find -lascendcl` 或类似 |
| 厸因 | CANN 环境未正确配置 |
| 解决方案 | 检查 ASCEND_HOME_PATH 环境变量 |

---

## 报告输出规范

### 报告路径

```
reports/examples-test-report/{repo}_examples_test_report_{timestamp}.md
```

### 报告结构

```
1. 报告标题与元信息
2. 测试执行状态与问题汇总
3. 测试统计结果（按分类统计）
4. 问题详情记录（失败算子详情）
5. 跳过测试说明
6. 报告元信息
```

---

## 输出模板

### 统一报告模板

本 Skill 使用统一报告模板，详见 `templates/examples_test_report_template.md`。

**本 Skill 特殊字段**：

| 字段名称 | 内容说明 |
|---------|---------|
| 测试统计结果 | 按测试类型统计表格（类型/总数/成功/失败/跳过） |
| 分类统计表格 | 按算子分类统计（分类/总数/成功/失败） |
| 失败问题详情 | 失败算子的详细问题记录 |

---

## 快速使用

### 命令格式

```
/examples-test-report {repo} [options]
```

### 参数说明

| 参数 | 说明 | 必填 | 示例 |
|------|------|:---:|------|
| `repo` | 仓库名称 | ✅ | ops-cv, ops-math, ops-nn, ops-transformer |
| `--mode {type}` | 测试模式 | ❌ | eager, graph（默认 all） |
| `--simulator` | 使用 simulator | ❌ | 需配合 `--soc` |
| `--soc={version}` | 仿真芯片型号 | ❌ | ascend950, ascend910b, ascend310p |
| `skip-sim` | 跳过 simulator | ❌ | 只测支持当前 NPU 的算子 |

### 测试模式说明

| 模式 | 测试范围 | 说明 |
|------|---------|------|
| `all`（默认） | eager + graph | 全量测试 |
| `eager` | 仅 ACLNN 测试 | test_aclnn_*.cpp |
| `graph` | 仅 GEIR 测试 | test_geir_*.cpp |

### 使用示例

```opencode
# 全量测试（默认 all 模式），自动判断是否用 simulator
/examples-test-report ops-cv
/examples-test-report ops-math
/examples-test-report ops-nn
/examples-test-report ops-transformer

# 仅 eager 测试
/examples-test-report ops-cv --mode eager

# 仅 graph 测试
/examples-test-report ops-cv --mode graph

# 使用 simulator 仿真（指定芯片型号）
/examples-test-report ops-cv --simulator --soc=ascend950
/examples-test-report ops-nn --mode eager --simulator --soc=ascend910b

# 跳过 simulator，只测试支持当前 NPU 的算子
/examples-test-report ops-cv skip-sim
/examples-test-report ops-nn skip-sim
```

### 模式行为矩阵

| 命令模式 | 当前 NPU 支持 | 当前 NPU 不支持 | simulator |
|---------|:---:|:---:|:---:|
| 默认（无参数） | 直接测试 | 自动 simulator | ✅ 自动 |
| --simulator --soc=X | 强制 simulator | 跳过 | ✅ 强制 |
| skip-sim | 直接测试 | **跳过测试** | ❌ 禁用 |

### 前置条件

> **重要**：执行前必须 source CANN 环境变量

```bash
# source CANN 环境脚本
source ${ASCEND_HOME_PATH}/bin/setenv.bash

# 或手动设置
export ASCEND_HOME_PATH=/usr/local/Ascend/ascend-toolkit
export ASCEND_OPP_PATH=${ASCEND_HOME_PATH}/opp
```

### simulator 支持的芯片

| soc 参数 | simulator 版本 | 说明 |
|---------|---------------|------|
| ascend910b | dav_2201 | 910B 系列 |
| ascend910_93 | dav_2201 | 910A 系列 |
| ascend310p | dav_2002 | 310P 系列 |
| ascend310b | dav_3002 | 310B 系列 |
| ascend950 | dav_3510 | 950 系列 |
| ascend910 | dav_1001 | 910 系列 |
/examples-test-report {repo} [socVersion|skip-sim]
```

### 参数说明

| 参数 | 说明 | 必填 | 示例 |
|------|------|:---:|------|
| `repo` | 仓库名称 | ✅ | ops-cv, ops-math, ops-nn, ops-transformer |
| `socVersion` | 仿真芯片型号 | ❌ | ascend950, ascend910b, ascend310p 等 |
| `skip-sim` | 跳过 simulator 测试 | ❌ | 只测试支持当前 NPU 的算子 |

### 三种执行模式

| 模式 | 命令示例 | 说明 |
|------|---------|------|
| **自动判断** | `/examples-test-report ops-cv` | 检查当前 NPU，不支持的算子自动使用 simulator |
| **指定仿真芯片** | `/examples-test-report ops-cv ascend950` | 所有支持 950 的算子使用 simulator 测试 |
| **跳过 simulator** | `/examples-test-report ops-cv skip-sim` | 只测试支持当前 NPU 的算子，跳过不支持的 |

### 使用示例

```opencode
# 自动判断模式：检查当前 NPU，自动决定是否用 simulator
/examples-test-report ops-cv
/examples-test-report ops-math
/examples-test-report ops-nn
/examples-test-report ops-transformer

# 指定仿真芯片：测试支持该芯片的算子（使用 simulator）
/examples-test-report ops-cv ascend950
/examples-test-report ops-nn ascend910b
/examples-test-report ops-transformer ascend310p

# 跳过 simulator：只测试支持当前 NPU 的算子
/examples-test-report ops-cv skip-sim
/examples-test-report ops-nn skip-sim
```

### 模式对比

| 模式 | 当前 NPU 支持 | 当前 NPU 不支持 | simulator |
|------|:---:|:---:|:---:|
| 自动判断 | 直接测试 | 自动用 simulator | ✅ 自动启用 |
| 指定 socVersion | 强制 simulator | 跳过 | ✅ 强制启用 |
| skip-sim | 直接测试 | **跳过测试** | ❌ 禁用 |

### 前置条件

> **重要**：执行前必须 source CANN 环境变量

```bash
# source CANN 环境脚本
source ${ASCEND_HOME_PATH}/bin/setenv.bash

# 或手动设置
export ASCEND_HOME_PATH=/usr/local/Ascend/ascend-toolkit
export ASCEND_OPP_PATH=${ASCEND_HOME_PATH}/opp
```

---

## 报告示例

```markdown
# ops-cv 仓库全量 Examples 测试报告

**测试日期**: 2026-04-29
**仓库**: ops-cv (计算机视觉算子仓库)
**测试模式**: auto (自动判断)
**当前 NPU**: ascend910b
**测试命令**: `bash build.sh --run_example {op} eager`

---

## 测试执行状态：部分成功

### 问题汇总

| 序号 | 问题 | 严重程度 | 状态 |
|:---:|-----|:-------:|:----:|
| 1 | grid_sample 段错误 | 🔴 阻塞 | ❌ 未解决 |
| 2 | crop_and_resize 编译失败 | 🟠 失败 | ❌ 未解决 |
| 3 | aipp 不支持当前 NPU | 🟡 跳过 | ⏭️ skip-sim |

---

## 测试统计结果

### 按测试类型统计

| 测试类型 | 算子总数 | 成功 | 失败 | 跳过 |
|---------|:-------:|:---:|:---:|:---:|
| eager | 55 | 48 | 3 | 4 |
| graph | 12 | 10 | 1 | 1 |

### 总体统计

| 指标 | 数值 |
|-----|:----:|
| 扫描算子总数 | 55 |
| 有 examples 目录 | 55 |
| 成功测试 | 58 |
| 失败测试 | 4 |
| 跳过测试 | 5 |
| 成功率 | 93.5% |

### 按分类统计

| 分类 | 算子数 | 成功 | 失败 |
|------|:-----:|:---:|:---:|
| image | 45 | 41 | 4 |
| objdetect | 8 | 8 | 0 |
| common | 2 | 2 | 0 |

---

## 问题详情记录

### 问题 1：grid_sample 段错误（未解决）

#### 执行命令

```bash
cd ops-cv && bash build.sh --run_example grid_sample eager
```

#### 问题描述

- **算子名称**: grid_sample
- **测试类型**: eager
- **错误输出**: `Segmentation fault`
- **根因分析**: 待排查，可能是 NPU 资源问题
- **影响范围**: 阻塞该算子 examples 测试

#### 问题修复建议

**临时规避方案**：
```bash
# 跳过该算子测试
bash build.sh --run_example {其他算子} eager
```

**排查建议**：
1. 检查 NPU 设备状态：`npu-smi info`
2. 检查 CANN 环境：`echo $ASCEND_HOME_PATH`
3. 使用 gdb 定位崩溃位置

---

## 跳过测试说明

| 算子 | 测试类型 | 跳过原因 |
|-----|---------|---------|
| aipp | eager | 无 test_aclnn 文件，仅有 test_geir |
| non_max_suppression_v3 | eager | 无 test_aclnn 文件 |
...

---

## 报告元信息

| 字段 | 值 |
|-----|---|
| 报告生成时间 | 2026-04-29 09:30:45 |
| 报告路径 | `reports/examples-test-report/ops-cv_examples_test_report_20260429_093045.md` |
| 测试环境 | CANN 8.5.0, NPU ascend910b |
| 测试结果 | 部分成功（58/62 通过） |
```

---

## 技能文件结构

```
.opencode/skills/examples-test-report/
├── SKILL.md                                # 技能描述与流程
└── templates/                              # 模板已统一到 skills/templates/ 目录
```

> **模板位置**: `templates/examples_test_report_template.md`（统一模板目录）

---

## 与其他 Skill 的关系

| Skill | 关系 | 说明 |
|------|------|------|
| examples-analysis-guide | 前置分析 | 用于分析 examples 缺失情况 |
| gitcode-issue-creator | Issue 生成 | 测试完成后调用此 Skill 生成 Issue 文件 |
| ut-test-report | 类似功能 | UT 测试执行与报告（不同测试目标） |

---

## 报告与 Issue 输出规范

> **遵循统一规范**: 详见 `templates/issue_workflow_spec.md`

### 目录结构

```
reports/
└── examples-test-report/
    ├── {repo}_examples_test_report_{timestamp}.md
    ├── issues/
    │   └── {repo}_{op}_examples_failure_issue_{timestamp}.md
    └── his/
```

### Issue 自动生成规则

**触发时机**: 测试完成后，发现失败问题

| 问题类型 | Issue 类型 | 自动生成 |
|---------|-----------|---------|
| eager 测试失败 | Bug-Report | ✅ 自动生成 |
| graph 测试失败 | Bug-Report | ✅ 自动生成 |
| 段错误阻塞 | Bug-Report | ✅ 自动生成 |

**Issue 文件命名**: `{repo}_{op}_examples_failure_issue_{timestamp}.md`

---

## 测试环境要求

### 环境变量（执行前必须配置）

> **重要**：执行 `bash build.sh --run_example` 前必须先 source CANN 环境变量，否则编译会失败。

**必须配置的环境变量**：
| 变量名 | 说明 | 示例值 |
|-------|------|-------|
| `ASCEND_HOME_PATH` | CANN 安装路径 | `/usr/local/Ascend/ascend-toolkit` |
| `ASCEND_OPP_PATH` | OPP 路径 | `${ASCEND_HOME_PATH}/opp` |

**配置方法**：
```bash
# 方法1：source CANN 环境脚本
source /usr/local/Ascend/ascend-toolkit/bin/setenv.bash

# 方法2：手动设置环境变量
export ASCEND_HOME_PATH=/usr/local/Ascend/ascend-toolkit
export ASCEND_OPP_PATH=${ASCEND_HOME_PATH}/opp

# 验证环境变量
echo "ASCEND_HOME_PATH: $ASCEND_HOME_PATH"
echo "ASCEND_OPP_PATH: $ASCEND_OPP_PATH"
```

**验证环境可用性**：
```bash
# 检查关键目录是否存在
ls ${ASCEND_HOME_PATH}/include/aclnn  # ACLNN 头文件
ls ${ASCEND_HOME_PATH}/lib64          # ACLNN 库文件
ls ${ASCEND_HOME_PATH}/include/graph  # Graph 头文件（graph 模式需要）
```

### 硬件要求

| 模式 | 硬件需求 | 说明 |
|------|---------|------|
| eager | NPU 设备或 simulator | simulator 可仿真，无需真实 NPU |
| graph | **真实 GE 环境** | ❌ 不支持 simulator，必须真实 NPU |

> **注意**：graph 模式依赖 GE 图引擎（`-lgraph -lge_runner -lge_compiler`），无法使用 simulator 仿真。

### Simulator 模式

使用 simulator 模式可在无 NPU 环境下测试 **eager 模式**：

```bash
# 仅支持 eager 模式
bash build.sh --run_example {op} eager --simulator --soc=ascend950
```

**支持的 SoC（simulator）**：
| soc 参数 | simulator 版本 | 说明 |
|---------|---------------|------|
| `ascend910b` | dav_2201 | 910B 系列 |
| `ascend910_93` | dav_2201 | 910A 系列 |
| `ascend310p` | dav_2002 | 310P 系列 |
| `ascend310b` | dav_3002 | 310B 系列 |
| `ascend950` | dav_3510 | 950 系列 |
| `ascend910` | dav_1001 | 910 系列 |