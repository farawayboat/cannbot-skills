---
name: cannsim-example
description: cannsim 性能仿真技能。用于编译和运行 ACLNN API 测试用例、执行 cannsim 性能仿真、分析性能报告。触发关键词：cannsim、ACLNN 仿真、算子性能仿真、单算子仿真、性能验证。
---

# cannsim 性能仿真

快速执行 ACLNN API 测试用例的编译和性能仿真。

## 技能内容

### 核心知识点

1. **cannsim 工具理解**
   - cannsim 是 CANN 提供的算子性能仿真工具
   - 支持在 CPU 上模拟 NPU 执行，无需真实硬件
   - 生成 Chrome Tracing 格式的性能报告

2. **ACLNN API 测试用例编译**
   - 需要链接预编译的算子库（libopapi_nn.so）
   - 不需要编译整个 ops-nn-t 工程
   - 使用标准 C++ 编译器和 CMake

3. **仿真流程**
   - 准备测试用例
   - 配置编译环境
   - 编译生成可执行文件
   - 执行 cannsim record
   - 分析性能报告

4. **性能报告分析**
   - 使用 Chrome 浏览器可视化
   - 识别性能瓶颈（内存访问、计算密度）
   - 评估算子执行效率

### 工作流程

#### Step 1: 环境检查

检查 CANN 环境是否配置完成：

```bash
# 检查 toolkit 安装（使用环境变量）
cat ${ASCEND_HOME_PATH:-$HOME/Ascend/cann}/x86_64-linux/ascend_toolkit_install.info

# 检查 ops 包安装
cat ${ASCEND_HOME_PATH:-$HOME/Ascend/cann}/x86_64-linux/ascend_ops_install.info

# 检查 cannsim 工具
which cannsim

# 配置环境变量（根据实际安装路径调整）
source ${ASCEND_HOME_PATH:-$HOME/Ascend/cann}/set_env.sh
```

**说明**：
- `ASCEND_HOME_PATH` 为 CANN 安装路径环境变量
- 若未设置，默认使用 `$HOME/Ascend/cann`
- 请根据实际安装路径调整（如 `/usr/local/Ascend/cann-9.0.0`）

#### Step 2: 编译测试用例

在 example 目录下创建 `cannsim` 子文件夹，用于存放所有编译和仿真产物：

```bash
# 进入目标算子的 examples 目录
# 例如：activation/softmax_v2、norm/layer_norm 等
cd <your_operator_path>/examples

# 创建 cannsim 工作目录
mkdir -p cannsim

# 创建 CMakeLists.txt（参考 templates/CMakeLists.txt.template）
# 文件放在 cannsim 目录下

# 在 cannsim 目录下编译
cd cannsim
cmake -B . -S . -DEXAMPLE_SRC_DIR=..
make -j
```

**示例路径**（根据实际情况调整）：
- softmax_v2: `activation/softmax_v2/examples`
- layer_norm: `norm/layer_norm/examples`
- swi_glu: `activation/swi_glu/examples`

编译完成后，目录结构：
```
examples/
├── test_aclnn_softmax_v2.cpp      # 源码（原有）
└── cannsim/                       # 工作目录（新建）
    ├── CMakeLists.txt             # 编译配置
    ├── test_aclnn_softmax_v2      # 可执行文件
    ├── CMakeFiles/                # CMake 缓存
    ├── Makefile                   # 构建脚本
    ├── cmake_install.cmake        # 安装脚本
    ├── CMakeCache.txt             # CMake 配置
    └── .gitignore                 # 忽略文件
```

#### Step 3: 执行仿真

运行 cannsim record（仿真结果也在 cannsim 目录）：

```bash
# 在 cannsim 目录下执行仿真
# 使用相对路径，确保已 cd 到 cannsim 目录
cannsim record ./test_aclnn_{OP_NAME} \
    -s Ascend950 \
    -o ./cannsim_output \
    --gen-report
```

**参数说明**：
- `{OP_NAME}`：替换为实际算子名称（如 softmax_v2、swi_glu）
- `-s Ascend950`：目标芯片型号（根据 ops 包调整）
- `-o ./cannsim_output`：仿真输出目录（相对路径）
- `--gen-report`：自动生成性能报告

仿真完成后，cannsim 目录新增：
```
cannsim/
├── cannsim_output/                # 仿真输出目录（生成）
│   └── cannsim_YYYYMMDDHHMMSS_test_aclnn_{OP_NAME}/
│       ├── cannsim.log            # 仿真日志
│       └── report/
│           └── trace_core0.json   # 性能报告
└── ...（其他编译产物）
```

#### Step 4: 分析报告

查看性能报告：

```bash
# 确保在 cannsim 目录下
cd <your_operator_path>/examples/cannsim

# 报告位置（使用通配符匹配时间戳）
ls cannsim_output/cannsim_*/report/trace_core*.json

# 使用 Chrome 查看（替换为实际路径）
google-chrome cannsim_output/cannsim_YYYYMMDDHHMMSS_test_aclnn_{OP_NAME}/report/trace_core0.json

# 或使用 cannsim report 重新生成报告
cannsim report -e ./cannsim_output/cannsim_YYYYMMDDHHMMSS_test_aclnn_{OP_NAME}
```

### 目录结构说明

完整的 example 目录结构：

```
examples/
├── test_aclnn_xxx.cpp             # ACLNN API 测试用例源码（原有）
└── cannsim/                       # 编译和仿真工作目录（新建）
    ├── CMakeLists.txt             # 编译配置文件（新建）
    ├── test_aclnn_xxx             # 可执行文件（生成）
    ├── CMakeFiles/                # CMake 临时文件（生成）
    ├── cmake_install.cmake        # CMake 安装脚本（生成）
    ├── Makefile                   # 构建脚本（生成）
    ├── CMakeCache.txt             # CMake 配置（生成）
    ├── .gitignore                 # 忽略编译和仿真产物（新建）
    └── cannsim_output/            # 仿真输出目录（生成）
        └── cannsim_YYYYMMDDHHMMSS_test_aclnn_xxx/
            ├── cannsim.log        # 仿真运行日志
            ├── log_ca/            # 指令缓存
            └── report/
                ├── trace_core0.json   # Core 0 性能报告
                ├── trace_core1.json   # Core 1 性能报告（如有）
                └── ...
```

**设计理念**：
- example 目录保持干净，仅保留源码和 cannsim 工作目录
- 所有编译和仿真产物集中在 `cannsim/` 子文件夹
- 方便清理（直接删除 cannsim/ 目录即可）

### 关键文件说明

| 文件类型 | 来源 | 位置 | 说明 |
|---------|------|------|------|
| test_aclnn_xxx.cpp | 原有 | `examples/` | ACLNN API 测试用例源码 |
| CMakeLists.txt | **新建** | `examples/cannsim/` | 编译配置文件（需手动创建） |
| test_aclnn_xxx | 生成 | `examples/cannsim/` | 可执行文件，用于仿真执行 |
| trace_core*.json | 生成 | `examples/cannsim/cannsim_output/` | Chrome Tracing 性能报告 |
| cannsim.log | 生成 | `examples/cannsim/cannsim_output/` | 仿真运行日志 |

### .gitignore 建议

在 `examples/cannsim/` 目录下创建 `.gitignore`：

```gitignore
# cannsim 工作目录下的所有生成文件
# 位于 examples/cannsim/.gitignore

# 编译产物
test_aclnn_*
CMakeFiles/
cmake_install.cmake
Makefile
CMakeCache.txt

# 仿真输出
cannsim_output/
cannsim_*/
```

或者在 `examples/` 目录下创建 `.gitignore`（简化版）：

```gitignore
# 位于 examples/.gitignore
# 排除整个 cannsim 工作目录

cannsim/
```

### 预编译算子库

CANN 算子库位置（使用环境变量 `$ASCEND_HOME_PATH`）：

| 库名 | 路径（相对 `$ASCEND_HOME_PATH`） | 说明 |
|------|--------------------------------|------|
| libopapi_nn.so | `x86_64-linux/lib64/libopapi_nn.so` | NN 算子 API 库 |
| libopapi_math.so | `x86_64-linux/lib64/libopapi_math.so` | Math 算子 API 库 |
| libopapi.so | `x86_64-linux/lib64/libopapi.so` | 算子 API 总入口 |
| libnnopbase.so | `x86_64-linux/lib64/libnnopbase.so` | 算子基础库 |
| libacl_op_executor.so | `x86_64-linux/lib64/libacl_op_executor.so` | 算子执行器 |
| libacl_rt.so | `x86_64-linux/lib64/libacl_rt.so` | ACL Runtime 库 |

> ⚠️ **注意**：官方环境变量为 `ASCEND_HOME_PATH`（不是 `ASCEND_HOME`）

**CMake 链接配置示例**：

```cmake
# 设置 CANN 路径（使用环境变量）
set(ASCEND_HOME "$ENV{ASCEND_HOME_PATH}")
set(ASCEND_LIB "${ASCEND_HOME}/x86_64-linux/lib64")
set(ASCEND_INC "${ASCEND_HOME}/include")

# 链接算子库
target_link_libraries(test_aclnn_{OP_NAME} PRIVATE
    ${ASCEND_LIB}/libopapi_nn.so
    ${ASCEND_LIB}/libopapi_math.so
    ${ASCEND_LIB}/libacl_op_executor.so
    ${ASCEND_LIB}/libacl_rt.so
    ${ASCEND_LIB}/libnnopbase.so
)
```

### 常见问题诊断

#### 问题 1：编译时找不到 ACLNN API 函数

**症状**：链接阶段报错 `undefined reference to 'aclnnXxxGetWorkspaceSize'`

**原因**：未正确链接算子库

**解决**：
```cmake
target_link_libraries(test_xxx PRIVATE
    ascendcl
    acl_op_executor
    opapi_nn
    nnopbase
    ops_base
)
```

#### 问题 2：仿真时出现 UNDEF isa 错误

**症状**：大量 `[ERROR] decode_instr_to_ib UNDEF isa` 日志

**原因**：编译架构参数不匹配

**解决**：
- Ascend950 使用 `--npu-arch=dav-3510`
- Atlas A2/A3 使用 `--npu-arch=dav-2201`
- 注意：ACLNN API 测试用例不涉及此参数

#### 问题 3：cannsim 工具找不到

**症状**：`which cannsim` 无输出

**原因**：未配置环境变量

**解决**：
```bash
# 配置 CANN 环境变量（根据实际安装路径调整）
source ${ASCEND_HOME_PATH}/set_env.sh

# 或使用默认路径（若 ASCEND_HOME_PATH 未设置）
source $HOME/Ascend/cann/set_env.sh
```

#### 问题 4：缺少 CANN ops 包

**症状**：仿真失败，提示算子库缺失

**原因**：未安装对应芯片的 ops 包

**解决**：参考 `scripts/install_cann.sh` 安装

### 性能分析要点

1. **关键指标**
   - Task Duration：任务总时长
   - Hardware Sim Time：硬件仿真时间
   - 主导流水：最耗时的执行阶段

2. **性能瓶颈识别**
   - 内存访问模式（UB/GM）
   - 计算密度（Vector/Cube 利用率）
   - 同步等待时间

3. **优化方向**
   - Tiling 策略优化
   - 内存访问优化
   - 流水并行优化

## 资源清单

### 模板文件

- `templates/CMakeLists.txt.template`: ACLNN API 测试用例编译模板
- `scripts/run_cannsim.sh`: cannsim 执行脚本模板

### 示例路径

典型的算子 examples 目录（相对 ops-nn-t 工程根目录）：

| 算子类型 | examples 目录路径 |
|---------|------------------|
| softmax_v2 | `activation/softmax_v2/examples/` |
| swi_glu | `activation/swi_glu/examples/` |
| layer_norm | `norm/layer_norm/examples/` |
| gelu | `activation/gelu/examples/` |
| Ascend C 示例 | `asc-devkit/examples/` |

> 注：具体路径根据 ops-nn-t 工程结构调整

### 参考文档

- CANN 安装指南: https://www.hiascend.com/document/redirect/CannCommunityInstWizard
- ACLNN API 文档: https://www.hiascend.com/document
- Ascend C 编程指南: https://hiascend.com/document/redirect/CannCommunityOpdevAscendC

### 相关 Skills

- `ascendc-env-check`: 环境检查技能
- `ops-profiling`: NPU 性能采集与分析
- `ascendc-runtime-debug`: 运行时错误调试

## 最佳实践

1. **编译前检查环境**
   - 确认 toolkit 和 ops 包已安装
   - 验证环境变量已配置

2. **使用正确的编译配置**
   - 参考 CMakeLists.txt.template
   - 正确链接预编译算子库
   - CMakeLists.txt 放在 `cannsim/` 子目录

3. **仿真参数选择**
   - 目标芯片型号与 ops 包匹配
   - 使用 `-o ./cannsim_output` 指定输出目录（相对于 cannsim 目录）
   - 使用 `-g` 自动生成报告

4. **文件管理**
   - 创建 `cannsim/` 子目录集中管理编译和仿真产物
   - example 目录保持干净（仅源码和 cannsim/ 文件夹）
   - 使用 .gitignore 排除整个 cannsim/ 目录或其内部生成文件

5. **性能报告保存**
   - 保存 cannsim/cannsim_output 目录
   - 便于后续对比分析
   - 报告文件可用 Chrome 浏览器可视化

6. **清理工作目录**
   - 删除整个 `cannsim/` 目录即可清理所有生成文件
   - 重新创建 cannsim/ 目录重新开始

7. **问题排查顺序**
   - 环境变量 → 编译配置 → 仿真参数 → 性能报告

## 注意事项

1. **不需要编译整个工程**
   - ACLNN API 测试用例可独立编译
   - 直接链接预编译算子库

2. **所有产物集中在 cannsim 目录**
   - 编译产物：test_aclnn_xxx、CMakeFiles/、Makefile 等
   - 仿真产物：cannsim_output/ 目录
   - example 目录保持干净（仅源码和 cannsim/）

3. **仿真时间差异**
   - CPU 仿真比真实硬件慢
   - 不同算子耗时差异较大

4. **报告分析工具**
   - Chrome 浏览器最佳（chrome://tracing）
   - 也可使用文本工具查看 JSON

5. **环境一致性**
   - toolkit 和 ops 包版本需匹配
   - 使用同一安装路径