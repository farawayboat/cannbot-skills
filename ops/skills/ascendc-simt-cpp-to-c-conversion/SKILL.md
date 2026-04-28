---
name: ascendc-simt-cpp-to-c-conversion
description: SIMT C++ 风格 API 到 C 风格 API 转化技能。指导将 Ascend C SIMT C++ 风格 API（AscendC::Simt 命名空间）转化为等效的 C 风格 API（全局函数）。
---

# SIMT C++ 风格 API 到 C 风格 API 转化技能

## 概述

本技能指导将 Ascend C SIMT C++ 风格 API（`AscendC::Simt` 命名空间）转化为等效的 C 风格 API（全局函数）。C++ API 提供模板化、类型安全的接口，而 C API 提供 CUDA 兼容的全局函数。

## 报告文件生成规则

**生成的分析报告文件（如 `*_simt_api_analysis.md`）必须存放在算子根目录下，禁止存放在 `op_kernel/` 或 `op_host/` 子目录中。**

例如，对于 `max_pool3d_with_argmax_v2` 算子：
- ✅ 正确：`max_pool3d_with_argmax_v2/max_pool3d_with_argmax_v2_simt_api_analysis.md`
- ❌ 错误：`max_pool3d_with_argmax_v2/op_kernel/arch35/max_pool3d_with_argmax_v2_simt_api_analysis.md`

## 转化流程

### ⚠️ 强制流程：用户确认后再修改

**所有转化任务必须遵循以下流程，禁止跳过用户确认步骤：**

1. **第一步：扫描文件**
   - 识别所有需要转化的 C++ 风格 API
   - 统计每种 API 的出现次数和位置
   - ⚠️⚠️⚠️ **强制检测公共头文件（仅针对需要修改的 Simt 文件）**：
     - ⚠️ 重要：只分析**需要修改的 Simt 文件**（包含 `Simt::` API 的文件），不分析所有 kernel 实现文件
     - 检测方法：`grep -l "Simt::" {op_root}/op_kernel/arch35/*.h` 获取需要修改的文件列表
     - 若需要修改的 Simt 文件数量 ≥ 2，必须检测这些文件是否存在公共头文件
     - 公共头文件定义：被多个需要修改的 Simt 文件共同 `#include` 的头文件
     - ⚠️ **公共头文件可能的存放位置（需扫描所有可能路径）**：
       - `op_kernel/arch35/` - 架构特定目录
       - `op_kernel/include/` - 公共 include 目录
       - `op_kernel/common/` - 公共工具目录
       - `op_kernel/` - kernel 根目录
       - `op_kernel/util/` - 工具函数目录
       - `op_kernel/utils/` - 工具函数目录
       - 其他自定义目录（根据算子实际结构）
     - 公共头文件特征：
       - 多个需要修改的 Simt 文件 `#include` 同一个头文件
       - 头文件中定义公共宏、结构体、辅助函数
       - 文件名包含 `common`、`shared`、`base`、`utils`、`helper` 等关键词

2. **第二步：公共头文件分析（多 Simt 文件修改时强制执行）**
    - ⚠️ **触发条件**：需要修改的 Simt 文件数量 ≥ 2 时强制执行
    - ⚠️ **检测范围**：仅分析需要修改的 Simt 文件，不涉及其他 kernel 文件
    - ⚠️ **若检测到公共头文件**：
      - 分析公共头文件是否被多个需要修改的 Simt 文件引用
      - 输出公共头文件检测结果（包含公共头文件路径、引用文件列表）
      - **使用 `question` 工具征求用户意见**：
        ```
        检测到公共头文件：{common_header_path}
        被以下需要修改的 Simt 文件引用：{simt_file_list}
        
        注意：仅分析需要修改的 Simt 文件，不涉及其他 kernel 实现文件
        
        头文件添加方案：
        1. 在公共头文件中添加 simt_api 头文件（推荐：所有需要修改的 Simt 文件共享）
        2. 在每个需要修改的 Simt 文件中单独添加 simt_api 头文件
        
        请选择头文件添加方案？
        ```
      - 根据用户选择执行头文件添加
    - ⚠️ **若未检测到公共头文件**：
      - 输出检测结果：未检测到公共头文件
      - **自动采用方案：在每个需要修改的 Simt 文件中单独添加头文件**
      - 输出执行方案给用户确认：
        ```
        未检测到公共头文件
        
        需要修改的 Simt 文件列表：{simt_file_list}
        
        执行方案：在每个需要修改的 Simt 文件中单独添加 simt_api 头文件
        
        是否确认执行？
        ```

3. **第三步：备份 before 编译产物**
    - ⚠️ **强制检测 `-g` 编译选项**：检查 `ascendc_impl_build.py` 中是否包含 `-g` 选项
    - 若没有 `-g`，**强制添加 `-g`** 后再编译（添加后不需要删除）
    - 编译原始代码（C++ 风格）：`bash build.sh --opkernel --soc=ascend950 --ops={op_name}`
    - 备份 .o 文件到 `before_o/` 目录
    - 输出备份位置

4. **第四步：生成转化方案**
    - 列出所有待转化的 API 及其目标映射
    - **使用 `question` 工具将完整方案提交用户确认**
    - 等待用户确认后才能执行修改

5. **第五步：执行转化**
     - ⚠️⚠️⚠️ **强制添加对应头文件**（根据 API 类型添加对应头文件，不添加会导致编译报错）
       - 必须添加：`#include "simt_api/asc_simt.h"`
       - bf16 转换必须添加：`#include "simt_api/asc_bf16.h"`
       - fp16/half 转换必须添加：`#include "simt_api/asc_fp16.h"`
       - float32 ↔ int/uint 转换必须添加：`#include "simt_api/device_functions.h"`
       - Atomic 操作必须同时添加：`device_atomic_functions.h` + `asc_fp16.h` + `asc_bf16.h`
     - ⚠️ **头文件必须放在 namespace 外部**
     - ⚠️ **添加头文件后不需要删除**
- ⚠️⚠️⚠️ **强制检测变量名与API重名**（API替换前必须检测，否则编译报错）
        - 检测变量名：`threadIdx`、`blockIdx`、`blockDim`、`gridDim`
        - 若发现重名变量，必须先修改变量名再替换API
        - 建议改为：`thread_idx`、`block_idx`、`block_dim`、`grid_dim`
        - ⚠️⚠️⚠️ **强制识别并修改所有引用**：检测到重名变量后，必须识别Simt文件中**所有引用该变量名的地方**并修改
          - 不仅修改变量定义处，还需修改所有变量引用处（赋值、运算、比较、传参等）
          - 使用 `grep -n` 列出所有引用行号，逐行确认修改
          - 使用 `\b` 边界匹配避免误替换（如 `threadIdx.x` 不应被替换为 `thread_idx.x`）
     - 使用 `sed` 工具执行 API 替换
     - 使用 `git diff` 验证结果

6. **第六步：生成 after 编译产物**
    - 编译转换后代码（C 风格）：`bash build.sh --opkernel --soc=ascend950 --ops={op_name}`
    - 备份 .o 文件到 `after_o/` 目录
    - 输出保存位置

7. **第七步：对比分析**
    - 对比 before/after .o 文件大小
    - 在报告中输出详细对比结果

### 编译产物备份与对比

**备份目录结构**：
```
{op_root}/
├── before_o/           # 转换前的编译产物
│   └── *.o             # Kernel 二进制文件
│   └── *.json          # Kernel 元数据
├── after_o/            # 转换后的编译产物
│   └── *.o             # Kernel 二进制文件
│   └── *.json          # Kernel 元数据
└── *_simt_api_conversion.md  # 转换报告（含对比）
```

**备份执行步骤**：

```bash
# Step 0: ⚠️⚠️⚠️ 强制检测并添加 -g 编译选项（必须在编译前执行！）
# 注意：ascendc_impl_build.py 位于算子仓的 scripts/util/ 目录下
# 路径格式：{ops_repo}/scripts/util/ascendc_impl_build.py（ops_repo 为算子所在仓库，不限于特定仓库）

# 根据算子所在仓库确定路径
OPS_REPO="/home/developer/skills/teams/{ops_repo}"  # 根据实际算子仓路径调整
BUILD_FILE="${OPS_REPO}/scripts/util/ascendc_impl_build.py"

# 检查是否包含 -g 选项
if ! grep -q "\-g" "${BUILD_FILE}"; then
    echo "⚠️ 未检测到 -g 编译选项，正在强制添加..."
    # ⚠️ 重要：将 -g 添加到 cflags 数组的最前面（第一个位置）
    # 原代码示例：cflags = ["-O2", "-Wall"]
    # 修改后示例：cflags = ["-g", "-O2", "-Wall"]
    sed -i 's/cflags\s*=\s*\[/cflags = ["-g", /' "${BUILD_FILE}"
    echo "✅ 已添加 -g 编译选项到 ${BUILD_FILE}（最前面位置）"
    # ⚠️⚠️⚠️ 重要：添加 -g 后不需要还原，永久保留该选项
else
    echo "✅ 已检测到 -g 编译选项，无需添加"
fi
# ⚠️⚠️⚠️ 重要：添加 -g 后不做还原操作，保持文件状态

# Step 0.5: ⚠️⚠️⚠️ 强制检测公共头文件（仅针对需要修改的 Simt 文件）
# ⚠️ 重要：只分析包含 Simt:: API 的文件，不分析所有 kernel 实现文件
# ⚠️ 重要：公共头文件可能在多个目录下，需扫描所有可能路径
echo "=== 检测需要修改的 Simt 文件（包含 Simt:: API 的文件） ==="

# ⚠️ 定义所有可能的 Simt 文件存放目录
KERNEL_DIRS=(
    "${OP_ROOT}/op_kernel/arch35/"
    "${OP_ROOT}/op_kernel/include/"
    "${OP_ROOT}/op_kernel/common/"
    "${OP_ROOT}/op_kernel/util/"
    "${OP_ROOT}/op_kernel/utils/"
    "${OP_ROOT}/op_kernel/"
)

# 在所有可能目录中搜索包含 Simt:: API 的文件
echo "扫描以下目录查找包含 Simt:: API 的文件："
for dir in "${KERNEL_DIRS[@]}"; do
    if [ -d "$dir" ]; then
        echo "  - $dir"
    fi
done

# 收集所有需要修改的 Simt 文件（包含 Simt:: API 的文件）
SIMT_FILES=""
for dir in "${KERNEL_DIRS[@]}"; do
    if [ -d "$dir" ]; then
        files=$(grep -l "Simt::" "$dir"*.h 2>/dev/null)
        if [ -n "$files" ]; then
            SIMT_FILES="${SIMT_FILES} ${files}"
        fi
    fi
done

# 去重并统计
SIMT_FILES=$(echo "${SIMT_FILES}" | tr ' ' '\n' | sort -u | grep -v '^$')
echo ""
echo "需要修改的 Simt 文件列表（仅包含 Simt:: API 的文件）："
echo "${SIMT_FILES}"
FILE_COUNT=$(echo "${SIMT_FILES}" | grep -c '.h' 2>/dev/null || echo "0")
echo "需要修改的 Simt 文件数量：${FILE_COUNT}"

# 若需要修改的 Simt 文件数量 ≥ 2，检测公共头文件
if [ ${FILE_COUNT} -gt 1 ]; then
    echo ""
    echo "⚠️ 检测到多个 Simt 文件需要修改，开始检测公共头文件..."
    echo "检测范围：仅分析上述 ${FILE_COUNT} 个需要修改的 Simt 文件"
    
    # 检测每个需要修改的 Simt 文件的 #include 列表
    echo ""
    echo "=== 分析需要修改的 Simt 文件引用关系 ==="
    for file in ${SIMT_FILES}; do
        echo "文件: $file"
        grep "^#include" $file | grep -v "kernel_operator.h" | grep -v "kernel_tiling" | head -5
    done
    
    # ⚠️ 重要：扫描所有可能目录查找公共头文件
    echo ""
    echo "=== 检测公共头文件（扫描所有可能目录） ==="
    echo "公共头文件可能存在于以下目录："
    for dir in "${KERNEL_DIRS[@]}"; do
        if [ -d "$dir" ]; then
            echo "  - $dir"
        fi
    done
    
    COMMON_HEADERS=""
    # 遍历所有可能目录
    for dir in "${KERNEL_DIRS[@]}"; do
        if [ ! -d "$dir" ]; then
            continue
        fi
        cd "$dir"
        # 检测此目录中的每个头文件是否被多个 Simt 文件引用
        for header in *.h 2>/dev/null; do
            if [ -z "$header" ]; then
                continue
            fi
            # 排除正在修改的 Simt 文件本身
            is_simt_file=0
            for simt_file in ${SIMT_FILES}; do
                if [[ "$simt_file" == *"$header" ]]; then
                    is_simt_file=1
                    break
                fi
            done
            if [ $is_simt_file -eq 1 ]; then
                continue
            fi
            # 检测此头文件是否被多个需要修改的 Simt 文件引用
            count=0
            ref_files=""
            for simt_file in ${SIMT_FILES}; do
                if grep -q "#include.*$header" "$simt_file" 2>/dev/null; then
                    count=$((count + 1))
                    ref_files="${ref_files} $simt_file"
                fi
            done
            if [ $count -gt 1 ]; then
                header_path="$dir$header"
                echo "✅ 检测到公共头文件: $header_path"
                echo "   被以下需要修改的 Simt 文件引用："
                echo "${ref_files}"
                COMMON_HEADERS="${COMMON_HEADERS} $header_path"
            fi
        done
        cd "${OP_ROOT}"
    done
    
    if [ -z "${COMMON_HEADERS}" ]; then
        echo "❌ 未检测到公共头文件"
        echo ""
        echo "⚠️⚠️⚠️ 重要：未检测到公共头文件时的处理方案"
        echo "自动采用方案：在每个需要修改的 Simt 文件中单独添加 simt_api 头文件"
        echo ""
        echo "需要修改的 Simt 文件列表："
        echo "${SIMT_FILES}"
        echo ""
        echo "执行方案："
        echo "for file in ${SIMT_FILES}; do"
        echo "    sed -i '20a #include \"simt_api/asc_simt.h\"' \$file"
        echo "    sed -i '21a #include \"simt_api/asc_bf16.h\"' \$file  # 根据需要添加"
        echo "done"
        echo ""
        echo "⚠️ 重要：将此检测结果和执行方案输出给用户确认！"
        echo "等待用户确认后再执行头文件添加"
    else
        echo ""
        echo "⚠️⚠️⚠️ 重要：检测完成后需要征求用户意见！"
        echo "检测到的公共头文件：${COMMON_HEADERS}"
        echo "请将检测结果输出给用户，询问头文件添加方案："
        echo "1. 在公共头文件中添加（推荐：所有需要修改的 Simt 文件共享）"
        echo "2. 在每个需要修改的 Simt 文件中单独添加"
        echo "注意：仅针对需要修改的 Simt 文件，不涉及其他 kernel 文件"
    fi
elif [ ${FILE_COUNT} -eq 1 ]; then
    echo "仅检测到 1 个需要修改的 Simt 文件，无需检测公共头文件"
    echo ""
    echo "需要修改的 Simt 文件：${SIMT_FILES}"
    echo ""
    echo "执行方案：在此 Simt 文件中单独添加 simt_api 头文件"
    echo "sed -i '20a #include \"simt_api/asc_simt.h\"' ${SIMT_FILES}"
    echo ""
    echo "⚠️ 重要：将此执行方案输出给用户确认后再执行"
else
    echo "❌ 未检测到需要修改的 Simt 文件"
fi

# Step 1: 定义路径变量
OP_ROOT="/home/developer/skills/teams/ops-nn/pooling/{op_name}"
BINARY_DIR="/home/developer/skills/teams/ops-nn/build/binary/ascend950/bin/ascend950/{op_name}"

# Step 2: 编译原始代码（before）
cd /home/developer/skills/teams/ops-nn
bash build.sh --opkernel --soc=ascend950 --ops={op_name}

# Step 3: 创建备份目录并备份 before .o
mkdir -p ${OP_ROOT}/before_o
cp -r ${BINARY_DIR}/*.o ${OP_ROOT}/before_o/
cp -r ${BINARY_DIR}/*.json ${OP_ROOT}/before_o/

# Step 4: 执行 API 转换（使用 sed 工具）

# Step 5: 编译转换后代码（after）
bash build.sh --opkernel --soc=ascend950 --ops={op_name}

# Step 6: 创建备份目录并备份 after .o
mkdir -p ${OP_ROOT}/after_o
cp -r ${BINARY_DIR}/*.o ${OP_ROOT}/after_o/
cp -r ${BINARY_DIR}/*.json ${OP_ROOT}/after_o/

# Step 7: 对比文件大小
echo "=== Before .o 文件 ===" && ls -la ${OP_ROOT}/before_o/*.o
echo "=== After .o 文件 ===" && ls -la ${OP_ROOT}/after_o/*.o
```

**报告必须包含的内容**：

| 内容 | 说明 |
|------|------|
| **公共头文件检测结果（强制）** | 检测是否存在公共头文件、引用关系、用户选择的添加方案（多文件修改时强制） |
| -g 编译选项检测结果 | 是否检测到 `-g`，是否需要添加 |
| **头文件添加记录（强制）** | 记录添加的所有头文件及添加位置（强制记录） |
| **变量名修改记录（强制检测）** | 检测变量名是否与API重名，记录修改情况（强制检测） |
| before_o 目录路径 | 转换前编译产物存放位置 |
| after_o 目录路径 | 转换后编译产物存放位置 |
| 文件大小对比表 | before vs after 每个文件的大小对比 |
| 编译命令 | 记录具体的编译命令 |

**报告模板示例**：

```markdown
## 编译产物对比

### 公共头文件检测（仅针对需要修改的 Simt 文件）
| 检测项 | 结果 |
|-------|------|
| 是否涉及多个 Simt 文件修改 | ✅ 是（共 N 个 Simt 文件包含 Simt:: API） / ❌ 否（仅 1 个 Simt 文件） |
| 需要修改的 Simt 文件列表 | kernel_1_simt.h、kernel_2_simt.h（仅包含 Simt:: API 的文件） |
| 检测范围说明 | ⚠️ 仅分析需要修改的 Simt 文件，不分析所有 kernel 实现文件 |
| 是否检测到公共头文件 | ✅ 是 / ❌ 否（未检测到公共头文件时，自动采用在每个 Simt 文件单独添加方案） |
| 公共头文件路径 | `{op_root}/op_kernel/arch35/common_header.h`（若存在） / 无（若未检测到） |
| 引用公共头文件的 Simt 文件 | kernel_1_simt.h、kernel_2_simt.h（仅需要修改的 Simt 文件） |
| 用户选择的头文件添加方案 | 方案 1：在公共头文件中添加 / 方案 2：每个 Simt 文件单独添加（若未检测到公共头文件则自动采用此方案） |
| 头文件添加执行位置 | 公共头文件 / 各 Simt 文件（根据检测结果和用户选择） |
| 用户确认状态 | ✅ 已确认 / ⚠️ 待确认（执行前必须征求用户确认） |

### -g 编译选项检测
| 检测项 | 结果 |
|-------|------|
| 是否检测到 -g | ✅ 已检测到 / ❌ 未检测到 |
| 是否需要添加 | 否 / 是（已添加） |
| 添加位置 | **最前面（cflags 数组第一个位置）** |
| 修改文件路径 | `{ops_repo}/scripts/util/ascendc_impl_build.py`（ops_repo 为算子所在仓库） |
| 是否还原 | ❌ 不还原（永久保留 -g 选项） |

**⚠️ 重要说明**：
- `-g` 选项添加到 cflags 数组的**最前面**（第一个位置），确保调试信息优先生成
- 添加后**不需要还原**，永久保留该选项，不影响后续编译

### 头文件添加记录（强制添加）
| 头文件 | 是否添加 | 添加位置 |
|-------|---------|---------|
| `simt_api/asc_simt.h` | ✅ 强制添加 | namespace 外部 |
| `simt_api/asc_bf16.h` | ✅/❌（根据是否有 bf16 转换） | namespace 外部 |
| `simt_api/asc_fp16.h` | ✅/❌（根据是否有 fp16/half 转换） | namespace 外部 |
| `simt_api/device_functions.h` | ✅/❌（根据是否有 float32 ↔ int/uint 转换） | namespace 外部 |
| `simt_api/device_atomic_functions.h` | ✅/❌（根据是否有 Atomic 操作） | namespace 外部 |

### 变量名修改记录（⚠️ 强制检测变量名冲突）
**⚠️ 重要：检测到变量名冲突时，必须识别并修改所有引用该变量名的地方**

#### 检测结果
| 变量名 | 是否检测到冲突 | 定义行号 | 引用行号（所有引用） |
|-------|--------------|---------|-------------------|
| `threadIdx` | ✅/❌ | 行号（定义处） | 行号列表（赋值、运算、比较、传参等所有引用） |
| `blockIdx` | ✅/❌ | 行号（定义处） | 行号列表（所有引用） |
| `blockDim` | ✅/❌ | 行号（定义处） | 行号列表（所有引用） |
| `gridDim` | ✅/❌ | 行号（定义处） | 行号列表（所有引用） |

**⚠️ 注意**：引用行号不含 API 调用（如 `threadIdx.x`、`blockDim.x` 等），仅列出用户定义变量的引用

#### 修改执行
| 原变量名 | 新变量名 | 是否修改 | 修改类型 | 修改行号 |
|---------|---------|---------|---------|---------|
| `threadIdx` | `thread_idx` | ✅/❌ | 定义+引用 | 定义行号 + 引用行号列表 |
| `blockIdx` | `block_idx` | ✅/❌ | 定义+引用 | 定义行号 + 引用行号列表 |
| `blockDim` | `block_dim` | ✅/❌ | 定义+引用 | 定义行号 + 引用行号列表 |
| `gridDim` | `grid_dim` | ✅/❌ | 定义+引用 | 定义行号 + 引用行号列表 |

#### 修改详情示例
```
检测到变量名冲突：threadIdx
- 定义行：第 23 行，int32_t threadIdx = ...
- 引用行（共 5 处）：
  - 第 45 行：index = threadIdx * blockDim.x + blockIdx.x;  → thread_idx
  - 第 67 行：if (threadIdx < limit) { ... }  → thread_idx
  - 第 89 行：result[threadIdx] = value;  → thread_idx
  - 第 112 行：offset += threadIdx;  → thread_idx
  - 第 134 行：return threadIdx;  → thread_idx
- ⚠️ 注意：第 156 行的 threadIdx.x 为 API 调用，不做修改

修改方案：将所有 6 处（1 定义 + 5 引用）修改为 thread_idx
是否确认执行修改？
```

### 备份位置
| 阶段 | 目录路径 |
|------|---------|
| before（C++风格） | `{op_root}/before_o/` |
| after（C风格） | `{op_root}/after_o/` |

### 文件大小对比
| 文件名 | before 大小 | after 大 size | 差异 |
|--------|------------|--------------|------|
| Kernel_xxx.o | 86544 bytes | 86520 bytes | -24 bytes |
| Kernel_yyy.o | 77944 bytes | 77968 bytes | +24 bytes |

### Kernel 二进制原始路径
```
/home/developer/skills/teams/ops-nn/build/binary/ascend950/bin/ascend950/{op_name}/
```
```

### ⚠️⚠️⚠️ 重要：编译前强制检测 `-g` 选项

**所有编译任务必须先检测 `-g` 编译选项，这是强制步骤！**

#### 检测步骤

1. **检测文件位置**：
   - 路径格式：`{ops_repo}/scripts/util/ascendc_impl_build.py`
   - `{ops_repo}` 为算子所在的仓库根目录（如 `ops-nn`、`ops-math`、`ops-cv` 等，不限于特定仓库）
   - 完整路径示例：`/home/developer/skills/teams/{ops_repo}/scripts/util/ascendc_impl_build.py`
2. **检测方法**：使用 `grep -q "\-g" ${BUILD_FILE}` 检查是否包含 `-g`
3. **处理规则**：
   - ✅ 已包含 `-g`：直接编译，无需修改
   - ❌ 未包含 `-g`：**强制添加 `-g`**，然后编译

#### 添加 `-g` 的方法

**⚠️ 重要：将 `-g` 添加到 cflags 数组的最前面（第一个位置）**

```bash
# 原代码示例：cflags = ["-O2", "-Wall"]
# 修改后示例：cflags = ["-g", "-O2", "-Wall"]
# ⚠️⚠️⚠️ 重要：添加到最前面，不是追加到末尾

# 查找 cflags 参数行并在数组开头添加 -g
sed -i 's/cflags\s*=\s*\[/cflags = ["-g", /' "${BUILD_FILE}"
```

#### ⚠️⚠️⚠️ 重要注意事项

- **添加 `-g` 到最前面**：将 `-g` 添加到 cflags 数组的第一个位置，确保调试信息优先生成
- **添加 `-g` 后不需要还原**：永久保留该选项，不做还原操作，不影响后续编译
- **必须在编译前检测**：禁止跳过此步骤直接编译
- **报告必须记录检测结果**：记录是否检测到 `-g`、是否添加、添加位置（最前面）

### 确认规则

**所有 API 转化都必须先询问用户确认，包括但不限于：**

| C++ API | 目标 C API | 需要确认 |
|---------|-----------|---------|
| `Simt::IsNan` | `isnan` | ✅ 是 |
| `Simt::Dim3` | `dim3` | ✅ 是 |
| `Simt::Min` | `min`（整数）/ `fminf`（float）| ✅ 是 |
| `Simt::Max` | `max`（整数）/ `fmaxf`（float）| ✅ 是 |
| `Simt::GetThreadNum()` | `blockDim.x` (默认) | ✅ 是 |
| `Simt::GetThreadNum<1>()` | `blockDim.y` | ✅ 是 |
| `Simt::GetThreadNum<2>()` | `blockDim.z` | ✅ 是 |
| `Simt::GetThreadIdx()` | `threadIdx.x` (默认) | ✅ 是 |
| `Simt::GetThreadIdx<1>()` | `threadIdx.y` | ✅ 是 |
| `Simt::GetThreadIdx<2>()` | `threadIdx.z` | ✅ 是 |
| `Simt::GetBlockIdx()` | `blockIdx.x` | ✅ 是 |
| `Simt::GetBlockNum()` | `gridDim.x` | ✅ 是 |
| `Simt::UintDiv` | 保持原样 | ✅ 是 |
| `Simt::VF_CALL` | `asc_vf_call` | ✅ 是 |
| `Simt::Cast<bfloat16_t, float, ...>` | `__bfloat162float` + 添加 `asc_bf16.h` | ✅ 是 |
| `Simt::Cast<float, bfloat16_t, RoundMode::CAST_EVEN>` | `__float2bfloat16_rn` + 添加 `asc_bf16.h` | ✅ 是 |
| `Simt::Cast<float, bfloat16_t, RoundMode::CAST_TRUNC>` | `__float2bfloat16_rz` + 添加 `asc_bf16.h` | ✅ 是 |
| `Simt::Cast<float, bfloat16_t, RoundMode::CAST_FLOOR>` | `__float2bfloat16_rd` + 添加 `asc_bf16.h` | ✅ 是 |
| `Simt::Cast<float, bfloat16_t, RoundMode::CAST_CEIL>` | `__float2bfloat16_ru` + 添加 `asc_bf16.h` | ✅ 是 |
| `Simt::Cast<float, bfloat16_t, RoundMode::CAST_ROUND>` | `__float2bfloat16_rna` + 添加 `asc_bf16.h` | ✅ 是 |
| `Simt::Cast<float, bfloat16_t, ..., SatMode::SAT>` | `_rn_sat` / `_rz_sat` / `_rd_sat` / `_ru_sat` / `_rna_sat` + 添加 `asc_bf16.h` | ✅ 是 |
| `Simt::Cast<half, float, ...>` | `__half2float` + 添加 `asc_fp16.h` | ✅ 是 |
| `Simt::Cast<float, half, RoundMode::CAST_EVEN>` | `__float2half_rn` + 添加 `asc_fp16.h` | ✅ 是 |
| `Simt::Cast<float, half, RoundMode::CAST_TRUNC>` | `__float2half_rz` + 添加 `asc_fp16.h` | ✅ 是 |
| `Simt::Cast<float, half, RoundMode::CAST_FLOOR>` | `__float2half_rd` + 添加 `asc_fp16.h` | ✅ 是 |
| `Simt::Cast<float, half, RoundMode::CAST_CEIL>` | `__float2half_ru` + 添加 `asc_fp16.h` | ✅ 是 |
| `Simt::Cast<float, half, RoundMode::CAST_ROUND>` | `__float2half_rna` + 添加 `asc_fp16.h` | ✅ 是 |
| `Simt::Cast<float, half, ..., SatMode::SAT>` | `_rn_sat` / `_rz_sat` / `_rd_sat` / `_ru_sat` / `_rna_sat` + 添加 `asc_fp16.h` | ✅ 是 |
| `Simt::Cast<float, int, RoundMode::CAST_EVEN>` | `__float2int_rn` + 添加 `device_functions.h` | ✅ 是 |
| `Simt::Cast<float, int, RoundMode::CAST_TRUNC>` | `__float2int_rz` + 添加 `device_functions.h` | ✅ 是 |
| `Simt::Cast<float, int, RoundMode::CAST_FLOOR>` | `__float2int_rd` + 添加 `device_functions.h` | ✅ 是 |
| `Simt::Cast<float, int, RoundMode::CAST_CEIL>` | `__float2int_ru` + 添加 `device_functions.h` | ✅ 是 |
| `Simt::Cast<float, uint, RoundMode::CAST_EVEN>` | `__float2uint_rn` + 添加 `device_functions.h` | ✅ 是 |
| `Simt::Cast<float, uint, RoundMode::CAST_TRUNC>` | `__float2uint_rz` + 添加 `device_functions.h` | ✅ 是 |
| `Simt::Cast<float, uint, RoundMode::CAST_FLOOR>` | `__float2uint_rd` + 添加 `device_functions.h` | ✅ 是 |
| `Simt::Cast<float, uint, RoundMode::CAST_CEIL>` | `__float2uint_ru` + 添加 `device_functions.h` | ✅ 是 |
| `Simt::Cast<int, float, RoundMode::CAST_EVEN>` | `__int2float_rn` + 添加 `device_functions.h` | ✅ 是 |
| `Simt::Cast<int, float, RoundMode::CAST_TRUNC>` | `__int2float_rz` + 添加 `device_functions.h` | ✅ 是 |
| `Simt::Cast<int, float, RoundMode::CAST_FLOOR>` | `__int2float_rd` + 添加 `device_functions.h` | ✅ 是 |
| `Simt::Cast<int, float, RoundMode::CAST_CEIL>` | `__int2float_ru` + 添加 `device_functions.h` | ✅ 是 |
| `Simt::Cast<uint, float, RoundMode::CAST_EVEN>` | `__uint2float_rn` + 添加 `device_functions.h` | ✅ 是 |
| `Simt::Cast<uint, float, RoundMode::CAST_TRUNC>` | `__uint2float_rz` + 添加 `device_functions.h` | ✅ 是 |
| `Simt::Cast<uint, float, RoundMode::CAST_FLOOR>` | `__uint2float_rd` + 添加 `device_functions.h` | ✅ 是 |
| `Simt::Cast<uint, float, RoundMode::CAST_CEIL>` | `__uint2float_ru` + 添加 `device_functions.h` | ✅ 是 |
| `Simt::Atomic*` (任何 Atomic 操作) | `asc_atomic_*` + **强制添加三个头文件** | ✅ 是 |

**⚠️ Atomic 操作头文件规则**：

| Atomic 操作类型 | 需要添加的头文件（必须同时添加，缺一不可） |
|----------------|----------------------------------------|
| 所有 Atomic 操作 (`AtomicAdd`/`AtomicSub`/`AtomicExch` 等) | `device_atomic_functions.h` + `asc_fp16.h` + `asc_bf16.h` |

**确认示例**：
```
发现以下 C++ API 需要转化：

1. Simt::IsNan → isnan (1处)
2. Simt::GetThreadNum() → blockDim.x (4处)
3. Simt::GetThreadIdx() → threadIdx.x (2处)
4. Simt::UintDiv → 请选择：保持原样 或 使用 __umulhi 实现 (7处)
5. Simt::VF_CALL → asc_vf_call (4处)
6. Simt::Dim3 → dim3 (4处)
7. Simt::Cast<bfloat16_t, float, RoundMode::CAST_EVEN> → __bfloat162float + 添加 asc_bf16.h (3处)
8. Simt::Cast<float, bfloat16_t, RoundMode::CAST_EVEN> → __float2bfloat16_rn + 添加 asc_bf16.h (2处)
9. Simt::Cast<float, bfloat16_t, RoundMode::CAST_TRUNC> → __float2bfloat16_rz + 添加 asc_bf16.h (1处)
10. Simt::Cast<float, bfloat16_t, RoundMode::CAST_FLOOR> → __float2bfloat16_rd + 添加 asc_bf16.h (1处)
11. Simt::Cast<float, bfloat16_t, RoundMode::CAST_CEIL> → __float2bfloat16_ru + 添加 asc_bf16.h (1处)
12. Simt::Cast<float, bfloat16_t, RoundMode::CAST_ROUND> → __float2bfloat16_rna + 添加 asc_bf16.h (1处)
13. Simt::Cast<float, bfloat16_t, RoundMode::CAST_EVEN, SatMode::SAT> → __float2bfloat16_rn_sat + 添加 asc_bf16.h (1处)
14. Simt::Cast<float, bfloat16_t, RoundMode::CAST_TRUNC, SatMode::SAT> → __float2bfloat16_rz_sat + 添加 asc_bf16.h (1处)
15. Simt::Cast<float, bfloat16_t, RoundMode::CAST_FLOOR, SatMode::SAT> → __float2bfloat16_rd_sat + 添加 asc_bf16.h (1处)
16. Simt::Cast<float, bfloat16_t, RoundMode::CAST_CEIL, SatMode::SAT> → __float2bfloat16_ru_sat + 添加 asc_bf16.h (1处)
17. Simt::Cast<float, bfloat16_t, RoundMode::CAST_ROUND, SatMode::SAT> → __float2bfloat16_rna_sat + 添加 asc_bf16.h (1处)
18. Simt::Cast<half, float, RoundMode::CAST_EVEN> → __half2float + 添加 asc_fp16.h (2处)
19. Simt::Cast<float, half, RoundMode::CAST_EVEN> → __float2half_rn + 添加 asc_fp16.h (1处)
20. Simt::Cast<float, half, RoundMode::CAST_TRUNC> → __float2half_rz + 添加 asc_fp16.h (1处)
21. Simt::Cast<float, half, RoundMode::CAST_EVEN, SatMode::SAT> → __float2half_rn_sat + 添加 asc_fp16.h (1处)
22. Simt::Cast<float, int, RoundMode::CAST_EVEN> → __float2int_rn + 添加 device_functions.h (2处)
23. Simt::Cast<float, int, RoundMode::CAST_TRUNC> → __float2int_rz + 添加 device_functions.h (1处)
24. Simt::Cast<float, uint, RoundMode::CAST_EVEN> → __float2uint_rn + 添加 device_functions.h (1处)
25. Simt::Cast<int, float, RoundMode::CAST_EVEN> → __int2float_rn + 添加 device_functions.h (1处)
26. Simt::AtomicAdd<int32_t> → asc_atomic_add + ⚠️ 强制添加三个头文件 (device_atomic_functions.h + asc_fp16.h + asc_bf16.h) (3处)

是否确认执行以上转化？
```

**变量名冲突检测示例**：
```
⚠️⚠️⚠️ 检测到变量名与 API 重名冲突！

检测到用户定义的变量名与 SIMT C API 名称冲突，必须先修改变量名再执行 API 替换。

=== 检测结果 ===

变量名：threadIdx
- 定义行：第 23 行：int32_t threadIdx = GetThreadIdx() * blockDim.x;
- 引用行（共 5 处，不含 API 调用）：
  - 第 45 行：index = threadIdx * blockDim.x + blockIdx.x;  ← 需修改为 thread_idx
  - 第 67 行：if (threadIdx < limit) { ... }  ← 需修改为 thread_idx
  - 第 89 行：result[threadIdx] = value;  ← 需修改为 thread_idx
  - 第 112 行：offset += threadIdx;  ← 需修改为 thread_idx
  - 第 134 行：return threadIdx;  ← 需修改为 thread_idx
- ⚠️ 注意：第 156 行的 threadIdx.x 为 C API 调用，不做修改

修改方案：
1. 修改定义：int32_t threadIdx → int32_t thread_idx（第 23 行）
2. 修改所有引用：threadIdx → thread_idx（第 45、67、89、112、134 行）
3. 共需修改 6 处（1 定义 + 5 引用）

是否确认执行以上变量名修改？
```
```

该头文件聚合了所有 SIMT C 风格 API（原子操作、Warp 操作、 数学函数、 同步函数等)。

**⚠️ 特殊类型转换需要额外头文件**：

| 数据类型 | 需要添加的头文件 | 触发条件 |
|---------|-----------------|---------|
| bf16 (`bfloat16_t`) | `#include "simt_api/asc_bf16.h"` | 使用 `Simt::Cast<bfloat16_t, ...>` 或 `Simt::Cast<..., bfloat16_t>` |
| fp16 (`half`) | `#include "simt_api/asc_fp16.h"` | 使用 `Simt::Cast<half, ...>` 或 `Simt::Cast<..., half>` |
| float32 (`float` ↔ int/uint) | `#include "simt_api/device_functions.h"` | 使用 `Simt::Cast<float, int/uint, ...>` 或 `Simt::Cast<int/uint, float, ...>` |

**⚠️⚠️⚠️ 重要：头文件必须强制添加！**

**所有头文件的添加都是强制性的，不可跳过！**

| 触发条件 | 必须添加的头文件 | 强制要求 |
|---------|-----------------|---------|
| 任何 SIMT API 转换 | `simt_api/asc_simt.h` | **强制添加** |
| bf16 类型转换 | `simt_api/asc_bf16.h` | **强制添加** |
| fp16/half 类型转换 | `simt_api/asc_fp16.h` | **强制添加** |
| float32 ↔ int/uint 类型转换 | `simt_api/device_functions.h` | **强制添加** |
| Atomic 操作 | `device_atomic_functions.h` + `asc_fp16.h` + `asc_bf16.h` | **强制同时添加三个（缺一不可）** |

**⚠️ 不添加对应头文件会导致编译报错！**
**⚠️ 头文件必须放在 namespace 外部！**
**⚠️ 添加头文件后不需要删除！**

**⚠️⚠️⚠️ 重要：Atomic 操作必须强制添加三个头文件！**

当检测到 **Atomic 操作**（如 `Simt::AtomicAdd`、`Simt::AtomicSub` 等）时，**必须同时添加以下三个头文件**，否则会导致编译报错：

```cpp
#include "simt_api/device_atomic_functions.h"  // ✅ Atomic 操作必需
#include "simt_api/asc_fp16.h"                  // ✅ Atomic 操作必需
#include "simt_api/asc_bf16.h"                  // ✅ Atomic 操作必需
```

**⚠️ 注意：这三个头文件必须同时添加，缺一不可！**

**示例**：检测到 bf16/fp16/float32 类型转换时：
```cpp
#include "kernel_operator.h"
#include "kernel_tiling/kernel_tiling.h"
#include "simt_api/asc_simt.h"
#include "simt_api/asc_bf16.h"  // ✅ bf16 类型转换必需
#include "simt_api/asc_fp16.h"  // ✅ fp16/half 类型转换必需
#include "simt_api/device_functions.h"  // ✅ float32 ↔ int/uint 类型转换必需

namespace MyNamespace {
using namespace AscendC;
// ...
}
```

**⚠️ 关键规则： 头文件 `#include "simt_api/asc_simt.h"` **必须放在 namespace 外部**，不能放在 namespace 内部！

**正确示例**：
```cpp
#include "kernel_operator.h"
#include "kernel_tiling/kernel_tiling.h"
#include "simt_api/asc_simt.h"  // ✅ 在 namespace 外部

namespace MyNamespace {
using namespace AscendC;
// ...
}
```

**错误示例**：
```cpp
#include "kernel_operator.h"
#include "kernel_tiling/kernel_tiling.h"

namespace MyNamespace {
#include "simt_api/asc_simt.h"  // ❌ 不能在 namespace 内部
using namespace AscendC;
// ...
}
```

### 2. 添加头文件的方法（⚠️⚠️⚠️ 强制添加）

**所有头文件的添加都是强制性的，不可跳过！不添加会导致编译报错！**

使用 `sed` 工具在 `#include` 列后插入：

```bash
# ⚠️⚠️⚠️ 强制添加基础头文件（任何 SIMT API 转换都必须添加）
sed -i '20a #include "simt_api/asc_simt.h"' masked_scatter_with_position.h

# ⚠️ 强制添加对应类型头文件（不添加会导致编译报错！）
# 检测到 bf16 → 强制添加 asc_bf16.h
sed -i '21a #include "simt_api/asc_bf16.h"' masked_scatter_with_position.h

# 检测到 fp16/half → 强制添加 asc_fp16.h
sed -i '22a #include "simt_api/asc_fp16.h"' masked_scatter_with_position.h

# 检测到 float32 ↔ int/uint → 强制添加 device_functions.h
sed -i '23a #include "simt_api/device_functions.h"' masked_scatter_with_position.h

# ⚠️⚠️⚠️ Atomic 操作 → 强制同时添加三个头文件（缺一不可！）
sed -i '24a #include "simt_api/device_atomic_functions.h"' masked_scatter_with_position.h
sed -i '25a #include "simt_api/asc_fp16.h"' masked_scatter_with_position.h
sed -i '26a #include "simt_api/asc_bf16.h"' masked_scatter_with_position.h
```

**⚠️ 头文件强制添加规则**：

| API 类型 | 必须添加的头文件 | 强制要求 |
|---------|-----------------|---------|
| 任何 SIMT API 转换 | `simt_api/asc_simt.h` | **强制添加** |
| bf16 类型转换 | `simt_api/asc_bf16.h` | **强制添加** |
| fp16/half 类型转换 | `simt_api/asc_fp16.h` | **强制添加** |
| float32 ↔ int/uint 类型转换 | `simt_api/device_functions.h` | **强制添加** |
| Atomic 操作 | `device_atomic_functions.h` + `asc_fp16.h` + `asc_bf16.h` | **强制同时添加三个** |

**⚠️ 注意事项**：
- 根据文件结构调整行号，常见的位置是在 `#include "kernel_tiling/kernel_tiling.h"` 之后
- **头文件必须放在 namespace 外部**
- **添加头文件后不需要删除**
- **不添加对应头文件会导致编译报错！**

该头文件聚合了所有 SIMT C 风格 API（原子操作、Warp 操作、数学函数、同步函数等）。

**⚠️ 重要： 头文件必须放在 namespace 外部，不能放在 namespace 内部！**

**正确示例**：
```cpp
#include "kernel_operator.h"
#include "kernel_tiling/kernel_tiling.h"
#include "simt_api/asc_simt.h"  // ✅ 在 namespace 外部

namespace MyNamespace {
using namespace AscendC;
// ...
}
```

**错误示例**：
```cpp
#include "kernel_operator.h"
#include "kernel_tiling/kernel_tiling.h"

namespace MyNamespace {
#include "simt_api/asc_simt.h"  // ❌ 不能在 namespace 内部
using namespace AscendC;
// ...
}
```

### 2. 命名空间移除
- **C++ 风格**: `AscendC::Simt::FunctionName()`
- **C 风格**: `asc_function_name()` 或 `__function_name()`

### 3. 函数命名转换
- 驼峰命名法转下划线命名法
- 添加 `asc_` 前缀（原子操作、内存操作等）
- 添加 `__` 前缀（类型转换函数）
- 保持数学函数原名（如 `sinf`, `cosf`）

### 4. 模板函数特化
- 模板参数变为具体类型重载
- 为每种支持的类型（int32_t, uint32_t, float, int64_t, uint64_t）提供单独函数

### 5. 参数类型保持
- 保持 `__gm__`（全局内存）和 `__ubuf__`（统一缓冲区内存）修饰符
- 指针参数类型保持一致

### 6. 函数映射表

#### 原子操作
| C++ API | C API |
|---------|-------|
| `AtomicAdd<T>(__gm__ T*, T)` | `asc_atomic_add(__gm__ T*, T)` |
| `AtomicSub<T>(__gm__ T*, T)` | `asc_atomic_sub(__gm__ T*, T)` |
| `AtomicExch<T>(__gm__ T*, T)` | `asc_atomic_exch(__gm__ T*, T)` |
| `AtomicMax<T>(__gm__ T*, T)` | `asc_atomic_max(__gm__ T*, T)` |
| `AtomicMin<T>(__gm__ T*, T)` | `asc_atomic_min(__gm__ T*, T)` |
| `AtomicInc<T>(__gm__ T*, T)` | `asc_atomic_inc(__gm__ T*, T)` |
| `AtomicDec<T>(__gm__ T*, T)` | `asc_atomic_dec(__gm__ T*, T)` |
| `AtomicCas<T>(__gm__ T*, T, T)` | `asc_atomic_cas(__gm__ T*, T, T)` |
| `AtomicAnd<T>(__gm__ T*, T)` | `asc_atomic_and(__gm__ T*, T)` |
| `AtomicOr<T>(__gm__ T*, T)` | `asc_atomic_or(__gm__ T*, T)` |
| `AtomicXor<T>(__gm__ T*, T)` | `asc_atomic_xor(__gm__ T*, T)` |

#### Warp 级别操作
| C++ API | C API |
|---------|-------|
| `WarpAllSync(int32_t)` | `asc_all(int32_t)` |
| `WarpAnySync(int32_t)` | `asc_any(int32_t)` |
| `WarpBallotSync(int32_t)` | `asc_ballot(int32_t)` |
| `WarpActiveMask()` | `asc_activemask()` |
| `WarpShflSync<T>(T, int32_t, int32_t)` | `asc_shfl(T, int32_t, int32_t)` |
| `WarpShflUpSync<T>(T, uint32_t, int32_t)` | `asc_shfl_up(T, uint32_t, int32_t)` |
| `WarpShflDownSync<T>(T, uint32_t, int32_t)` | `asc_shfl_down(T, uint32_t, int32_t)` |
| `WarpShflXorSync<T>(T, int32_t, int32_t)` | `asc_shfl_xor(T, int32_t, int32_t)` |
| `WarpReduceAddSync<T>(T)` | `asc_reduce_add(T)` |
| `WarpReduceMaxSync<T>(T)` | `asc_reduce_max(T)` |
| `WarpReduceMinSync<T>(T)` | `asc_reduce_min(T)` |

#### 数学函数

**根据具体类型选择不同的替换方法：**

| C++ API | 类型 | C API |
|---------|------|-------|
| `Simt::Abs<int32_t>(x)` | int32_t | `abs(x)` |
| `Simt::Abs<int64_t>(x)` | int64_t | `llabs(x)` |
| `Simt::Abs<float>(x)` | float | `fabsf(x)` |
| `Simt::Fma<float>(x, y, z)` | float | `fmaf(x, y, z)` |
| `Simt::Max<int8_t/16_t/32_t/64_t>(x, y)` | 有符号整数 | `max(x, y)` |
| `Simt::Max<uint8_t/16_t/32_t/64_t>(x, y)` | 无符号整数 | `max(x, y)` |
| `Simt::Max<float>(x, y)` | float | `fmaxf(x, y)` |
| `Simt::Min<int8_t/16_t/32_t/64_t>(x, y)` | 有符号整数 | `min(x, y)` |
| `Simt::Min<uint8_t/16_t/32_t/64_t>(x, y)` | 无符号整数 | `min(x, y)` |
| `Simt::Min<float>(x, y)` | float | `fminf(x, y)` |
| `Simt::Fdim<float>(x, y)` | float | `fdimf(x, y)` |
| `Simt::Mod<float>(x, y)` | float | `fmodf(x, y)` |
| `Simt::Remainder<float>(x, y)` | float | `remainderf(x, y)` |
| `Simt::CopySign<float>(x, y)` | float | `copysignf(x, y)` |
| `Simt::NearbyInt<float>(x)` | float | `nearbyintf(x)` |
| `Simt::NextAfter<float>(x, y)` | float | `nextafterf(x, y)` |

**Min/Max 转换规则**：
- 整数类型（int8_t, int16_t, int32_t, int64_t, uint8_t, uint16_t, uint32_t, uint64_t）：使用 `min`/`max`
- float 类型：使用 `fminf`/`fmaxf`
- half 类型：使用 `fminf`/`fmaxf`（需先转为 float）

#### 类型转换

**⚠️ 重要：bf16/fp16 数据类型转换需要额外头文件**

对于 `bfloat16_t` 相关的类型转换，**必须**额外包含以下头文件：
```cpp
#include "simt_api/asc_bf16.h"  // bf16 类型转换必需
```

对于 `half` (fp16) 相关的类型转换，**必须**额外包含以下头文件：
```cpp
#include "simt_api/asc_fp16.h"  // fp16/half 类型转换必需
```

**bf16 类型转换映射表**：

| C++ API | C API | 说明 |
|---------|-------|------|
| `Simt::Cast<bfloat16_t, float, RoundMode::CAST_EVEN>` | `__bfloat162float(val)` | bf16 → float，需要 `asc_bf16.h` |
| `Simt::Cast<float, bfloat16_t, RoundMode::CAST_EVEN>` | `__float2bfloat16_rn(val)` | float → bf16 (CAST_RINT)，需要 `asc_bf16.h` |
| `Simt::Cast<float, bfloat16_t, RoundMode::CAST_TRUNC>` | `__float2bfloat16_rz(val)` | float → bf16 (CAST_TRUNC)，需要 `asc_bf16.h` |
| `Simt::Cast<float, bfloat16_t, RoundMode::CAST_FLOOR>` | `__float2bfloat16_rd(val)` | float → bf16 (CAST_FLOOR)，需要 `asc_bf16.h` |
| `Simt::Cast<float, bfloat16_t, RoundMode::CAST_CEIL>` | `__float2bfloat16_ru(val)` | float → bf16 (CAST_CEIL)，需要 `asc_bf16.h` |
| `Simt::Cast<float, bfloat16_t, RoundMode::CAST_ROUND>` | `__float2bfloat16_rna(val)` | float → bf16 (CAST_ROUND)，需要 `asc_bf16.h` |
| `Simt::Cast<float, bfloat16_t, RoundMode::CAST_EVEN, SatMode::SAT>` | `__float2bfloat16_rn_sat(val)` | float → bf16 + 饱和模式，需要 `asc_bf16.h` |
| `Simt::Cast<float, bfloat16_t, RoundMode::CAST_TRUNC, SatMode::SAT>` | `__float2bfloat16_rz_sat(val)` | float → bf16 (TRUNC) + 饱和模式，需要 `asc_bf16.h` |
| `Simt::Cast<float, bfloat16_t, RoundMode::CAST_FLOOR, SatMode::SAT>` | `__float2bfloat16_rd_sat(val)` | float → bf16 (FLOOR) + 饱和模式，需要 `asc_bf16.h` |
| `Simt::Cast<float, bfloat16_t, RoundMode::CAST_CEIL, SatMode::SAT>` | `__float2bfloat16_ru_sat(val)` | float → bf16 (CEIL) + 饱和模式，需要 `asc_bf16.h` |
| `Simt::Cast<float, bfloat16_t, RoundMode::CAST_ROUND, SatMode::SAT>` | `__float2bfloat16_rna_sat(val)` | float → bf16 (ROUND) + 饱和模式，需要 `asc_bf16.h` |

**fp16 (half) 类型转换映射表**：

| C++ API | C API | 说明 |
|---------|-------|------|
| `Simt::Cast<half, float, RoundMode::CAST_EVEN>` | `__half2float(val)` | half → float，需要 `asc_fp16.h` |
| `Simt::Cast<float, half, RoundMode::CAST_EVEN>` | `__float2half_rn(val)` | float → half (CAST_RINT)，需要 `asc_fp16.h` |
| `Simt::Cast<float, half, RoundMode::CAST_TRUNC>` | `__float2half_rz(val)` | float → half (CAST_TRUNC)，需要 `asc_fp16.h` |
| `Simt::Cast<float, half, RoundMode::CAST_FLOOR>` | `__float2half_rd(val)` | float → half (CAST_FLOOR)，需要 `asc_fp16.h` |
| `Simt::Cast<float, half, RoundMode::CAST_CEIL>` | `__float2half_ru(val)` | float → half (CAST_CEIL)，需要 `asc_fp16.h` |
| `Simt::Cast<float, half, RoundMode::CAST_ROUND>` | `__float2half_rna(val)` | float → half (CAST_ROUND)，需要 `asc_fp16.h` |
| `Simt::Cast<float, half, RoundMode::CAST_EVEN, SatMode::SAT>` | `__float2half_rn_sat(val)` | float → half + 饱和模式，需要 `asc_fp16.h` |
| `Simt::Cast<float, half, RoundMode::CAST_TRUNC, SatMode::SAT>` | `__float2half_rz_sat(val)` | float → half (TRUNC) + 饱和模式，需要 `asc_fp16.h` |
| `Simt::Cast<float, half, RoundMode::CAST_FLOOR, SatMode::SAT>` | `__float2half_rd_sat(val)` | float → half (FLOOR) + 饱和模式，需要 `asc_fp16.h` |
| `Simt::Cast<float, half, RoundMode::CAST_CEIL, SatMode::SAT>` | `__float2half_ru_sat(val)` | float → half (CEIL) + 饱和模式，需要 `asc_fp16.h` |
| `Simt::Cast<float, half, RoundMode::CAST_ROUND, SatMode::SAT>` | `__float2half_rna_sat(val)` | float → half (ROUND) + 饱和模式，需要 `asc_fp16.h` |

**float32 ↔ int/uint 类型转换映射表**：

| C++ API | C API | 说明 |
|---------|-------|------|
| `Simt::Cast<float, int, RoundMode::CAST_EVEN>` | `__float2int_rn(val)` | float → int (CAST_RINT)，需要 `device_functions.h` |
| `Simt::Cast<float, int, RoundMode::CAST_TRUNC>` | `__float2int_rz(val)` | float → int (CAST_TRUNC)，需要 `device_functions.h` |
| `Simt::Cast<float, int, RoundMode::CAST_FLOOR>` | `__float2int_rd(val)` | float → int (CAST_FLOOR)，需要 `device_functions.h` |
| `Simt::Cast<float, int, RoundMode::CAST_CEIL>` | `__float2int_ru(val)` | float → int (CAST_CEIL)，需要 `device_functions.h` |
| `Simt::Cast<float, uint, RoundMode::CAST_EVEN>` | `__float2uint_rn(val)` | float → uint (CAST_RINT)，需要 `device_functions.h` |
| `Simt::Cast<float, uint, RoundMode::CAST_TRUNC>` | `__float2uint_rz(val)` | float → uint (CAST_TRUNC)，需要 `device_functions.h` |
| `Simt::Cast<float, uint, RoundMode::CAST_FLOOR>` | `__float2uint_rd(val)` | float → uint (CAST_FLOOR)，需要 `device_functions.h` |
| `Simt::Cast<float, uint, RoundMode::CAST_CEIL>` | `__float2uint_ru(val)` | float → uint (CAST_CEIL)，需要 `device_functions.h` |
| `Simt::Cast<int, float, RoundMode::CAST_EVEN>` | `__int2float_rn(val)` | int → float (CAST_RINT)，需要 `device_functions.h` |
| `Simt::Cast<int, float, RoundMode::CAST_TRUNC>` | `__int2float_rz(val)` | int → float (CAST_TRUNC)，需要 `device_functions.h` |
| `Simt::Cast<int, float, RoundMode::CAST_FLOOR>` | `__int2float_rd(val)` | int → float (CAST_FLOOR)，需要 `device_functions.h` |
| `Simt::Cast<int, float, RoundMode::CAST_CEIL>` | `__int2float_ru(val)` | int → float (CAST_CEIL)，需要 `device_functions.h` |
| `Simt::Cast<uint, float, RoundMode::CAST_EVEN>` | `__uint2float_rn(val)` | uint → float (CAST_RINT)，需要 `device_functions.h` |
| `Simt::Cast<uint, float, RoundMode::CAST_TRUNC>` | `__uint2float_rz(val)` | uint → float (CAST_TRUNC)，需要 `device_functions.h` |
| `Simt::Cast<uint, float, RoundMode::CAST_FLOOR>` | `__uint2float_rd(val)` | uint → float (CAST_FLOOR)，需要 `device_functions.h` |
| `Simt::Cast<uint, float, RoundMode::CAST_CEIL>` | `__uint2float_ru(val)` | uint → float (CAST_CEIL)，需要 `device_functions.h` |
| `Cast<RoundMode, T>(T)` | 其他类型转换 | 其他类型转换 |

**bf16/fp16/float32 类型转换命名规则**：
- `RoundMode::CAST_EVEN` 或 `CAST_RINT` → 接口后缀 `_rn`（round to nearest even）
- `RoundMode::CAST_TRUNC` → 接口后缀 `_rz`（round toward zero）
- `RoundMode::CAST_FLOOR` → 接口后缀 `_rd`（round down）
- `RoundMode::CAST_CEIL` → 接口后缀 `_ru`（round up）
- `RoundMode::CAST_ROUND` → 接口后缀 `_rna`（round to nearest, away from zero）
- 存在 `SatMode::SAT` → 接口后缀 `_sat`（saturation mode）
- 组合使用：`_rn_sat` / `_rz_sat` / `_rd_sat` / `_ru_sat` / `_rna_sat`

#### 内存操作
| C++ API | C API |
|---------|-------|
| `Load<T>(__gm__ T*)` | `asc_ldcg(__gm__ T*)` / `asc_ldca(__gm__ T*)` |
| `Store<T>(__gm__ T*, T)` | `asc_stcg(__gm__ T*, T)` / `asc_stwt(__gm__ T*, T)` |

#### 同步函数
| C++ API | C API |
|---------|-------|
| `ThreadBarrier()` | `asc_syncthreads()` |
| `ThreadFence()` | `asc_threadfence()` |

#### 线程/块维度操作

根据模板参数决定维度，无模板参数时默认使用 `.x`：

| C++ API | C API |
|---------|-------|
| `Simt::GetThreadNum()` | `blockDim.x` |
| `Simt::GetThreadNum<1>()` | `blockDim.y` |
| `Simt::GetThreadNum<2>()` | `blockDim.z` |
| `Simt::GetThreadIdx()` | `threadIdx.x` |
| `Simt::GetThreadIdx<1>()` | `threadIdx.y` |
| `Simt::GetThreadIdx<2>()` | `threadIdx.z` |
| `Simt::GetBlockIdx()` | `blockIdx.x` |
| `Simt::GetBlockNum()` | `gridDim.x` |

#### 快速除法操作

**`Simt::UintDiv` 必须保持原样，不能转换。**

`Simt::UintDiv` 只支持无符号类型（`uint32_t` 和 `uint64_t`），调用时需添加类型转换：

```cpp
// ✅ 正确：添加 static_cast 类型转换
FASTDIV_T dim0Idx = Simt::UintDiv(static_cast<FASTDIV_T>(index), m0, shift0);

// ❌ 错误：类型不匹配会导致编译错误
FASTDIV_T dim0Idx = Simt::UintDiv(index, m0, shift0);  // 如果 index 是 signed 类型
```

### 7. 示例

#### 原子操作转化
```cpp
// C++ 风格
AscendC::Simt::AtomicAdd<int32_t>(address, value);

// C 风格
asc_atomic_add(address, value);
```

#### Warp 操作转化
```cpp
// C++ 风格
int32_t result = AscendC::Simt::WarpShflSync<int32_t>(var, srcLane, width);

// C 风格
int32_t result = asc_shfl(var, srcLane, width);
```

#### 数学函数转化
```cpp
// C++ 风格
float result = AscendC::Simt::Abs<float>(x);

// C 风格
float result = fabsf(x);
```

## 注意事项

### ⚠️ 关键：使用 sed 工具进行字符串替换

**所有 API 替换必须使用 `sed` 工具，禁止使用 `edit` 工具！**

**原因**：`edit` 工具会自动重新格式化文件（缩进、空格、换行等），导致大量非 API 相关的格式修改，破坏代码审查和版本对比。

**正确做法**：
```bash
# ⚠️⚠️⚠️ 重要：先替换完整命名空间形式 AscendC::Simt::xxx，再替换简写形式 Simt::xxx
# 两种命名风格都需要处理！

# 1. 添加头文件（在指定行后插入）
sed -i '23a #include "simt_api/asc_simt.h"' {file}

# 2. 替换简单 API（先替换 AscendC::Simt:: 形式，再替换 Simt:: 形式）
sed -i 's/AscendC::Simt::IsNan/isnan/g' {file}
sed -i 's/Simt::IsNan/isnan/g' {file}
sed -i 's/AscendC::Simt::Dim3/dim3/g' {file}
sed -i 's/Simt::Dim3/dim3/g' {file}
# Min/Max 替换（整数类型使用 min/max，float 类型需手动改为 fminf/fmaxf）
sed -i 's/AscendC::Simt::Min(/min(/g' {file}
sed -i 's/Simt::Min(/min(/g' {file}
sed -i 's/AscendC::Simt::Max(/max(/g' {file}
sed -i 's/Simt::Max(/max(/g' {file}

# ⚠️⚠️⚠️ 2.5 强制检测并修改变量名（必须在替换线程/块维度API前执行！）
# 检测是否存在冲突的变量名（threadIdx/blockIdx/blockDim/gridDim）
# 若存在，必须先修改变量名，否则替换后会导致编译错误！

# ⚠️⚠️⚠️ 重要：必须识别并修改所有引用该变量名的地方（不仅修改定义，还需修改所有引用）

# Step 1: 检测变量定义（使用 grep 列出所有定义行）
echo "=== 检测变量定义 ==="
grep -n "int32_t threadIdx" {file} || grep -n "int32_t blockIdx" {file} || grep -n "int32_t blockDim" {file} || grep -n "int32_t gridDim" {file}
grep -n "uint32_t threadIdx" {file} || grep -n "uint32_t blockIdx" {file} || grep -n "uint32_t blockDim" {file} || grep -n "uint32_t gridDim" {file}
grep -n "int64_t threadIdx" {file} || grep -n "int64_t blockIdx" {file} || grep -n "int64_t blockDim" {file} || grep -n "int64_t gridDim" {file}
grep -n "uint64_t threadIdx" {file} || grep -n "uint64_t blockIdx" {file} || grep -n "uint64_t blockDim" {file} || grep -n "uint64_t gridDim" {file}

# Step 2: ⚠️⚠️⚠️ 强制识别所有引用（列出所有引用该变量的行，不包含定义）
# 使用 \b 边界匹配精确识别变量名，排除 threadIdx.x、blockIdx.x 等（这些是API名）
echo "=== 识别所有变量引用（不含定义和API调用） ==="
echo "threadIdx 变量引用："
grep -n "\bthreadIdx\b" {file} | grep -v "threadIdx\\.x" | grep -v "threadIdx\\.y" | grep -v "threadIdx\\.z" | grep -v "int32_t threadIdx" | grep -v "uint32_t threadIdx" | grep -v "int64_t threadIdx" | grep -v "uint64_t threadIdx"
echo "blockIdx 变量引用："
grep -n "\bblockIdx\b" {file} | grep -v "blockIdx\\.x" | grep -v "int32_t blockIdx" | grep -v "uint32_t blockIdx" | grep -v "int64_t blockIdx" | grep -v "uint64_t blockIdx"
echo "blockDim 变量引用："
grep -n "\bblockDim\b" {file} | grep -v "blockDim\\.x" | grep -v "blockDim\\.y" | grep -v "blockDim\\.z" | grep -v "int32_t blockDim" | grep -v "uint32_t blockDim" | grep -v "int64_t blockDim" | grep -v "uint64_t blockDim"
echo "gridDim 变量引用："
grep -n "\bgridDim\b" {file} | grep -v "gridDim\\.x" | grep -v "int32_t gridDim" | grep -v "uint32_t gridDim" | grep -v "int64_t gridDim" | grep -v "uint64_t gridDim"

# ⚠️ 重要：将检测结果输出给用户，告知需要修改的所有行号
echo "⚠️⚠️⚠️ 请将以上检测结果输出给用户确认，列出所有需要修改的行号"

# Step 3: 执行变量名修改
# 修改变量定义（所有类型）
sed -i 's/int32_t threadIdx/int32_t thread_idx/g' {file}
sed -i 's/int32_t blockIdx/int32_t block_idx/g' {file}
sed -i 's/int32_t blockDim/int32_t block_dim/g' {file}
sed -i 's/int32_t gridDim/int32_t grid_dim/g' {file}
sed -i 's/uint32_t threadIdx/uint32_t thread_idx/g' {file}
sed -i 's/uint32_t blockIdx/uint32_t block_idx/g' {file}
sed -i 's/uint32_t blockDim/uint32_t block_dim/g' {file}
sed -i 's/uint32_t gridDim/uint32_t grid_dim/g' {file}
sed -i 's/int64_t threadIdx/int64_t thread_idx/g' {file}
sed -i 's/int64_t blockIdx/int64_t block_idx/g' {file}
sed -i 's/int64_t blockDim/int64_t block_dim/g' {file}
sed -i 's/int64_t gridDim/int64_t grid_dim/g' {file}
sed -i 's/uint64_t threadIdx/uint64_t thread_idx/g' {file}
sed -i 's/uint64_t blockIdx/uint64_t block_idx/g' {file}
sed -i 's/uint64_t blockDim/uint64_t block_dim/g' {file}
sed -i 's/uint64_t gridDim/uint64_t grid_dim/g' {file}

# ⚠️⚠️⚠️ Step 4: 强制修改所有变量引用（使用 \b 边界匹配避免误替换 threadIdx.x 等）
# \bthreadIdx\b 仅匹配变量名本身，不会匹配 threadIdx.x（API调用）
sed -i 's/\bthreadIdx\b/thread_idx/g' {file}
sed -i 's/\bblockIdx\b/block_idx/g' {file}
sed -i 's/\bblockDim\b/block_dim/g' {file}
sed -i 's/\bgridDim\b/grid_dim/g' {file}

# Step 5: 验证修改结果
echo "=== 验证修改结果 ==="
echo "检查是否还存在冲突变量名："
grep -n "int32_t threadIdx" {file} || grep -n "int32_t blockIdx" {file} || grep -n "int32_t blockDim" {file} || grep -n "int32_t gridDim" {file} || echo "✅ 已全部修改完成"

# ⚠️ 重要：将修改结果输出给用户确认

# 3. 替换函数调用（先替换 AscendC::Simt:: 形式，再替换 Simt:: 形式）
# GetThreadNum() 默认转为 blockDim.x，带模板参数时：
sed -i 's/AscendC::Simt::GetThreadNum()/blockDim.x/g' {file}
sed -i 's/Simt::GetThreadNum()/blockDim.x/g' {file}
sed -i 's/AscendC::Simt::GetThreadNum<1>()/blockDim.y/g' {file}
sed -i 's/Simt::GetThreadNum<1>()/blockDim.y/g' {file}
sed -i 's/AscendC::Simt::GetThreadNum<2>()/blockDim.z/g' {file}
sed -i 's/Simt::GetThreadNum<2>()/blockDim.z/g' {file}
# GetThreadIdx() 默认转为 threadIdx.x，带模板参数时：
sed -i 's/AscendC::Simt::GetThreadIdx()/threadIdx.x/g' {file}
sed -i 's/Simt::GetThreadIdx()/threadIdx.x/g' {file}
sed -i 's/AscendC::Simt::GetThreadIdx<1>()/threadIdx.y/g' {file}
sed -i 's/Simt::GetThreadIdx<1>()/threadIdx.y/g' {file}
sed -i 's/AscendC::Simt::GetThreadIdx<2>()/threadIdx.z/g' {file}
sed -i 's/Simt::GetThreadIdx<2>()/threadIdx.z/g' {file}
# GetBlockIdx() 和 GetBlockNum() 转换：
sed -i 's/AscendC::Simt::GetBlockIdx()/blockIdx.x/g' {file}
sed -i 's/Simt::GetBlockIdx()/blockIdx.x/g' {file}
sed -i 's/AscendC::Simt::GetBlockNum()/gridDim.x/g' {file}
sed -i 's/Simt::GetBlockNum()/gridDim.x/g' {file}
# Simt::UintDiv 和 AscendC::Simt::UintDiv 保持原样，不转换

# 4. 替换模板函数（先替换 AscendC::Simt:: 形式，再替换 Simt:: 形式）
sed -i 's/AscendC::Simt::VF_CALL</asc_vf_call</g' {file}
sed -i 's/Simt::VF_CALL</asc_vf_call</g' {file}
sed -i 's/AscendC::Simt::VF_CALL<</asc_vf_call</g' {file}
sed -i 's/Simt::VF_CALL<</asc_vf_call</g' {file}

# 5. 替换 bf16 类型转换（需要先添加 asc_bf16.h 头文件）
# ⚠️ 重要：先替换 AscendC::Simt::Cast 形式，再替换 Simt::Cast 形式
# bf16 → float
sed -i 's/AscendC::Simt::Cast<bfloat16_t, float, RoundMode::CAST_EVEN>/__bfloat162float/g' {file}
sed -i 's/Simt::Cast<bfloat16_t, float, RoundMode::CAST_EVEN>/__bfloat162float/g' {file}
# float → bf16 (RoundMode::CAST_EVEN 或 CAST_RINT → _rn)
sed -i 's/AscendC::Simt::Cast<float, bfloat16_t, RoundMode::CAST_EVEN>/__float2bfloat16_rn/g' {file}
sed -i 's/Simt::Cast<float, bfloat16_t, RoundMode::CAST_EVEN>/__float2bfloat16_rn/g' {file}
sed -i 's/AscendC::Simt::Cast<float, bfloat16_t, RoundMode::CAST_RINT>/__float2bfloat16_rn/g' {file}
sed -i 's/Simt::Cast<float, bfloat16_t, RoundMode::CAST_RINT>/__float2bfloat16_rn/g' {file}
# float → bf16 (RoundMode::CAST_TRUNC → _rz)
sed -i 's/AscendC::Simt::Cast<float, bfloat16_t, RoundMode::CAST_TRUNC>/__float2bfloat16_rz/g' {file}
sed -i 's/Simt::Cast<float, bfloat16_t, RoundMode::CAST_TRUNC>/__float2bfloat16_rz/g' {file}
# float → bf16 (RoundMode::CAST_FLOOR → _rd)
sed -i 's/AscendC::Simt::Cast<float, bfloat16_t, RoundMode::CAST_FLOOR>/__float2bfloat16_rd/g' {file}
sed -i 's/Simt::Cast<float, bfloat16_t, RoundMode::CAST_FLOOR>/__float2bfloat16_rd/g' {file}
# float → bf16 (RoundMode::CAST_CEIL → _ru)
sed -i 's/AscendC::Simt::Cast<float, bfloat16_t, RoundMode::CAST_CEIL>/__float2bfloat16_ru/g' {file}
sed -i 's/Simt::Cast<float, bfloat16_t, RoundMode::CAST_CEIL>/__float2bfloat16_ru/g' {file}
# float → bf16 (RoundMode::CAST_ROUND → _rna)
sed -i 's/AscendC::Simt::Cast<float, bfloat16_t, RoundMode::CAST_ROUND>/__float2bfloat16_rna/g' {file}
sed -i 's/Simt::Cast<float, bfloat16_t, RoundMode::CAST_ROUND>/__float2bfloat16_rna/g' {file}
# float → bf16 + 饱和模式 (SatMode::SAT)
# CAST_EVEN + SAT
sed -i 's/AscendC::Simt::Cast<float, bfloat16_t, RoundMode::CAST_EVEN, SatMode::SAT>/__float2bfloat16_rn_sat/g' {file}
sed -i 's/Simt::Cast<float, bfloat16_t, RoundMode::CAST_EVEN, SatMode::SAT>/__float2bfloat16_rn_sat/g' {file}
sed -i 's/AscendC::Simt::Cast<float, bfloat16_t, RoundMode::CAST_RINT, SatMode::SAT>/__float2bfloat16_rn_sat/g' {file}
sed -i 's/Simt::Cast<float, bfloat16_t, RoundMode::CAST_RINT, SatMode::SAT>/__float2bfloat16_rn_sat/g' {file}
sed -i 's/Simt::Cast<float, bfloat16_t, AscendC::Simt::RoundMode::CAST_EVEN, AscendC::Simt::SatMode::SAT>/__float2bfloat16_rn_sat/g' {file}
# CAST_TRUNC + SAT
sed -i 's/AscendC::Simt::Cast<float, bfloat16_t, RoundMode::CAST_TRUNC, SatMode::SAT>/__float2bfloat16_rz_sat/g' {file}
sed -i 's/Simt::Cast<float, bfloat16_t, RoundMode::CAST_TRUNC, SatMode::SAT>/__float2bfloat16_rz_sat/g' {file}
sed -i 's/Simt::Cast<float, bfloat16_t, AscendC::Simt::RoundMode::CAST_TRUNC, AscendC::Simt::SatMode::SAT>/__float2bfloat16_rz_sat/g' {file}
# CAST_FLOOR + SAT
sed -i 's/AscendC::Simt::Cast<float, bfloat16_t, RoundMode::CAST_FLOOR, SatMode::SAT>/__float2bfloat16_rd_sat/g' {file}
sed -i 's/Simt::Cast<float, bfloat16_t, RoundMode::CAST_FLOOR, SatMode::SAT>/__float2bfloat16_rd_sat/g' {file}
sed -i 's/Simt::Cast<float, bfloat16_t, AscendC::Simt::RoundMode::CAST_FLOOR, AscendC::Simt::SatMode::SAT>/__float2bfloat16_rd_sat/g' {file}
# CAST_CEIL + SAT
sed -i 's/AscendC::Simt::Cast<float, bfloat16_t, RoundMode::CAST_CEIL, SatMode::SAT>/__float2bfloat16_ru_sat/g' {file}
sed -i 's/Simt::Cast<float, bfloat16_t, RoundMode::CAST_CEIL, SatMode::SAT>/__float2bfloat16_ru_sat/g' {file}
sed -i 's/Simt::Cast<float, bfloat16_t, AscendC::Simt::RoundMode::CAST_CEIL, AscendC::Simt::SatMode::SAT>/__float2bfloat16_ru_sat/g' {file}
# CAST_ROUND + SAT
sed -i 's/AscendC::Simt::Cast<float, bfloat16_t, RoundMode::CAST_ROUND, SatMode::SAT>/__float2bfloat16_rna_sat/g' {file}
sed -i 's/Simt::Cast<float, bfloat16_t, RoundMode::CAST_ROUND, SatMode::SAT>/__float2bfloat16_rna_sat/g' {file}
sed -i 's/Simt::Cast<float, bfloat16_t, AscendC::Simt::RoundMode::CAST_ROUND, AscendC::Simt::SatMode::SAT>/__float2bfloat16_rna_sat/g' {file}
# 注意：替换 bf16 相关 API 前，必须先添加 #include "simt_api/asc_bf16.h"

# 6. 替换 fp16/half 类型转换（需要先添加 asc_fp16.h 头文件）
# ⚠️ 重要：先替换 AscendC::Simt::Cast 形式，再替换 Simt::Cast 形式
# half → float
sed -i 's/AscendC::Simt::Cast<half, float, RoundMode::CAST_EVEN>/__half2float/g' {file}
sed -i 's/Simt::Cast<half, float, RoundMode::CAST_EVEN>/__half2float/g' {file}
# float → half (RoundMode::CAST_EVEN 或 CAST_RINT → _rn)
sed -i 's/AscendC::Simt::Cast<float, half, RoundMode::CAST_EVEN>/__float2half_rn/g' {file}
sed -i 's/Simt::Cast<float, half, RoundMode::CAST_EVEN>/__float2half_rn/g' {file}
sed -i 's/AscendC::Simt::Cast<float, half, RoundMode::CAST_RINT>/__float2half_rn/g' {file}
sed -i 's/Simt::Cast<float, half, RoundMode::CAST_RINT>/__float2half_rn/g' {file}
# float → half (RoundMode::CAST_TRUNC → _rz)
sed -i 's/AscendC::Simt::Cast<float, half, RoundMode::CAST_TRUNC>/__float2half_rz/g' {file}
sed -i 's/Simt::Cast<float, half, RoundMode::CAST_TRUNC>/__float2half_rz/g' {file}
# float → half (RoundMode::CAST_FLOOR → _rd)
sed -i 's/AscendC::Simt::Cast<float, half, RoundMode::CAST_FLOOR>/__float2half_rd/g' {file}
sed -i 's/Simt::Cast<float, half, RoundMode::CAST_FLOOR>/__float2half_rd/g' {file}
# float → half (RoundMode::CAST_CEIL → _ru)
sed -i 's/AscendC::Simt::Cast<float, half, RoundMode::CAST_CEIL>/__float2half_ru/g' {file}
sed -i 's/Simt::Cast<float, half, RoundMode::CAST_CEIL>/__float2half_ru/g' {file}
# float → half (RoundMode::CAST_ROUND → _rna)
sed -i 's/AscendC::Simt::Cast<float, half, RoundMode::CAST_ROUND>/__float2half_rna/g' {file}
sed -i 's/Simt::Cast<float, half, RoundMode::CAST_ROUND>/__float2half_rna/g' {file}
# float → half + 饱和模式 (SatMode::SAT)
# CAST_EVEN + SAT
sed -i 's/AscendC::Simt::Cast<float, half, RoundMode::CAST_EVEN, SatMode::SAT>/__float2half_rn_sat/g' {file}
sed -i 's/Simt::Cast<float, half, RoundMode::CAST_EVEN, SatMode::SAT>/__float2half_rn_sat/g' {file}
sed -i 's/AscendC::Simt::Cast<float, half, RoundMode::CAST_RINT, SatMode::SAT>/__float2half_rn_sat/g' {file}
sed -i 's/Simt::Cast<float, half, RoundMode::CAST_RINT, SatMode::SAT>/__float2half_rn_sat/g' {file}
sed -i 's/Simt::Cast<float, half, AscendC::Simt::RoundMode::CAST_EVEN, AscendC::Simt::SatMode::SAT>/__float2half_rn_sat/g' {file}
# CAST_TRUNC + SAT
sed -i 's/AscendC::Simt::Cast<float, half, RoundMode::CAST_TRUNC, SatMode::SAT>/__float2half_rz_sat/g' {file}
sed -i 's/Simt::Cast<float, half, RoundMode::CAST_TRUNC, SatMode::SAT>/__float2half_rz_sat/g' {file}
sed -i 's/Simt::Cast<float, half, AscendC::Simt::RoundMode::CAST_TRUNC, AscendC::Simt::SatMode::SAT>/__float2half_rz_sat/g' {file}
# CAST_FLOOR + SAT
sed -i 's/AscendC::Simt::Cast<float, half, RoundMode::CAST_FLOOR, SatMode::SAT>/__float2half_rd_sat/g' {file}
sed -i 's/Simt::Cast<float, half, RoundMode::CAST_FLOOR, SatMode::SAT>/__float2half_rd_sat/g' {file}
sed -i 's/Simt::Cast<float, half, AscendC::Simt::RoundMode::CAST_FLOOR, AscendC::Simt::SatMode::SAT>/__float2half_rd_sat/g' {file}
# CAST_CEIL + SAT
sed -i 's/AscendC::Simt::Cast<float, half, RoundMode::CAST_CEIL, SatMode::SAT>/__float2half_ru_sat/g' {file}
sed -i 's/Simt::Cast<float, half, RoundMode::CAST_CEIL, SatMode::SAT>/__float2half_ru_sat/g' {file}
sed -i 's/Simt::Cast<float, half, AscendC::Simt::RoundMode::CAST_CEIL, AscendC::Simt::SatMode::SAT>/__float2half_ru_sat/g' {file}
# CAST_ROUND + SAT
sed -i 's/AscendC::Simt::Cast<float, half, RoundMode::CAST_ROUND, SatMode::SAT>/__float2half_rna_sat/g' {file}
sed -i 's/Simt::Cast<float, half, RoundMode::CAST_ROUND, SatMode::SAT>/__float2half_rna_sat/g' {file}
sed -i 's/Simt::Cast<float, half, AscendC::Simt::RoundMode::CAST_ROUND, AscendC::Simt::SatMode::SAT>/__float2half_rna_sat/g' {file}
# 注意：替换 half 相关 API 前，必须先添加 #include "simt_api/asc_fp16.h"

# 7. 替换 float32 ↔ int/uint 类型转换（需要先添加 device_functions.h 头文件）
# ⚠️ 重要：先替换 AscendC::Simt::Cast 形式，再替换 Simt::Cast 形式
# float → int (各 RoundMode)
sed -i 's/AscendC::Simt::Cast<float, int, RoundMode::CAST_EVEN>/__float2int_rn/g' {file}
sed -i 's/Simt::Cast<float, int, RoundMode::CAST_EVEN>/__float2int_rn/g' {file}
sed -i 's/AscendC::Simt::Cast<float, int, RoundMode::CAST_RINT>/__float2int_rn/g' {file}
sed -i 's/Simt::Cast<float, int, RoundMode::CAST_RINT>/__float2int_rn/g' {file}
sed -i 's/AscendC::Simt::Cast<float, int, RoundMode::CAST_TRUNC>/__float2int_rz/g' {file}
sed -i 's/Simt::Cast<float, int, RoundMode::CAST_TRUNC>/__float2int_rz/g' {file}
sed -i 's/AscendC::Simt::Cast<float, int, RoundMode::CAST_FLOOR>/__float2int_rd/g' {file}
sed -i 's/Simt::Cast<float, int, RoundMode::CAST_FLOOR>/__float2int_rd/g' {file}
sed -i 's/AscendC::Simt::Cast<float, int, RoundMode::CAST_CEIL>/__float2int_ru/g' {file}
sed -i 's/Simt::Cast<float, int, RoundMode::CAST_CEIL>/__float2int_ru/g' {file}
# float → uint (各 RoundMode)
sed -i 's/AscendC::Simt::Cast<float, uint, RoundMode::CAST_EVEN>/__float2uint_rn/g' {file}
sed -i 's/Simt::Cast<float, uint, RoundMode::CAST_EVEN>/__float2uint_rn/g' {file}
sed -i 's/AscendC::Simt::Cast<float, uint, RoundMode::CAST_RINT>/__float2uint_rn/g' {file}
sed -i 's/Simt::Cast<float, uint, RoundMode::CAST_RINT>/__float2uint_rn/g' {file}
sed -i 's/AscendC::Simt::Cast<float, uint, RoundMode::CAST_TRUNC>/__float2uint_rz/g' {file}
sed -i 's/Simt::Cast<float, uint, RoundMode::CAST_TRUNC>/__float2uint_rz/g' {file}
sed -i 's/AscendC::Simt::Cast<float, uint, RoundMode::CAST_FLOOR>/__float2uint_rd/g' {file}
sed -i 's/Simt::Cast<float, uint, RoundMode::CAST_FLOOR>/__float2uint_rd/g' {file}
sed -i 's/AscendC::Simt::Cast<float, uint, RoundMode::CAST_CEIL>/__float2uint_ru/g' {file}
sed -i 's/Simt::Cast<float, uint, RoundMode::CAST_CEIL>/__float2uint_ru/g' {file}
# int → float (各 RoundMode)
sed -i 's/AscendC::Simt::Cast<int, float, RoundMode::CAST_EVEN>/__int2float_rn/g' {file}
sed -i 's/Simt::Cast<int, float, RoundMode::CAST_EVEN>/__int2float_rn/g' {file}
sed -i 's/AscendC::Simt::Cast<int, float, RoundMode::CAST_RINT>/__int2float_rn/g' {file}
sed -i 's/Simt::Cast<int, float, RoundMode::CAST_RINT>/__int2float_rn/g' {file}
sed -i 's/AscendC::Simt::Cast<int, float, RoundMode::CAST_TRUNC>/__int2float_rz/g' {file}
sed -i 's/Simt::Cast<int, float, RoundMode::CAST_TRUNC>/__int2float_rz/g' {file}
sed -i 's/AscendC::Simt::Cast<int, float, RoundMode::CAST_FLOOR>/__int2float_rd/g' {file}
sed -i 's/Simt::Cast<int, float, RoundMode::CAST_FLOOR>/__int2float_rd/g' {file}
sed -i 's/AscendC::Simt::Cast<int, float, RoundMode::CAST_CEIL>/__int2float_ru/g' {file}
sed -i 's/Simt::Cast<int, float, RoundMode::CAST_CEIL>/__int2float_ru/g' {file}
# uint → float (各 RoundMode)
sed -i 's/AscendC::Simt::Cast<uint, float, RoundMode::CAST_EVEN>/__uint2float_rn/g' {file}
sed -i 's/Simt::Cast<uint, float, RoundMode::CAST_EVEN>/__uint2float_rn/g' {file}
sed -i 's/AscendC::Simt::Cast<uint, float, RoundMode::CAST_RINT>/__uint2float_rn/g' {file}
sed -i 's/Simt::Cast<uint, float, RoundMode::CAST_RINT>/__uint2float_rn/g' {file}
sed -i 's/AscendC::Simt::Cast<uint, float, RoundMode::CAST_TRUNC>/__uint2float_rz/g' {file}
sed -i 's/Simt::Cast<uint, float, RoundMode::CAST_TRUNC>/__uint2float_rz/g' {file}
sed -i 's/AscendC::Simt::Cast<uint, float, RoundMode::CAST_FLOOR>/__uint2float_rd/g' {file}
sed -i 's/Simt::Cast<uint, float, RoundMode::CAST_FLOOR>/__uint2float_rd/g' {file}
sed -i 's/AscendC::Simt::Cast<uint, float, RoundMode::CAST_CEIL>/__uint2float_ru/g' {file}
sed -i 's/Simt::Cast<uint, float, RoundMode::CAST_CEIL>/__uint2float_ru/g' {file}
# 注意：替换 float32 ↔ int/uint 相关 API 前，必须先添加 #include "simt_api/device_functions.h"

# 8. 替换 Atomic 操作（⚠️ 必须先添加三个头文件：device_atomic_functions.h + asc_fp16.h + asc_bf16.h）
# ⚠️⚠️⚠️ 重要：Atomic 操作必须同时添加三个头文件，缺一不可！
# ⚠️ 重要：先替换 AscendC::Simt::Atomic 形式，再替换 Simt::Atomic 形式
# Atomic 操作替换
sed -i 's/AscendC::Simt::AtomicAdd/asc_atomic_add/g' {file}
sed -i 's/Simt::AtomicAdd/asc_atomic_add/g' {file}
sed -i 's/AscendC::Simt::AtomicSub/asc_atomic_sub/g' {file}
sed -i 's/Simt::AtomicSub/asc_atomic_sub/g' {file}
sed -i 's/AscendC::Simt::AtomicExch/asc_atomic_exch/g' {file}
sed -i 's/Simt::AtomicExch/asc_atomic_exch/g' {file}
sed -i 's/AscendC::Simt::AtomicMax/asc_atomic_max/g' {file}
sed -i 's/Simt::AtomicMax/asc_atomic_max/g' {file}
sed -i 's/AscendC::Simt::AtomicMin/asc_atomic_min/g' {file}
sed -i 's/Simt::AtomicMin/asc_atomic_min/g' {file}
sed -i 's/AscendC::Simt::AtomicInc/asc_atomic_inc/g' {file}
sed -i 's/Simt::AtomicInc/asc_atomic_inc/g' {file}
sed -i 's/AscendC::Simt::AtomicDec/asc_atomic_dec/g' {file}
sed -i 's/Simt::AtomicDec/asc_atomic_dec/g' {file}
sed -i 's/AscendC::Simt::AtomicCas/asc_atomic_cas/g' {file}
sed -i 's/Simt::AtomicCas/asc_atomic_cas/g' {file}
sed -i 's/AscendC::Simt::AtomicAnd/asc_atomic_and/g' {file}
sed -i 's/Simt::AtomicAnd/asc_atomic_and/g' {file}
sed -i 's/AscendC::Simt::AtomicOr/asc_atomic_or/g' {file}
sed -i 's/Simt::AtomicOr/asc_atomic_or/g' {file}
sed -i 's/AscendC::Simt::AtomicXor/asc_atomic_xor/g' {file}
sed -i 's/Simt::AtomicXor/asc_atomic_xor/g' {file}
# ⚠️ 注意：替换 Atomic API 前，必须同时添加以下三个头文件：
# #include "simt_api/device_atomic_functions.h"
# #include "simt_api/asc_fp16.h"
# #include "simt_api/asc_bf16.h"
```

**错误做法**（会导致格式改变）：
```bash
# ❌ 禁止使用 edit 工具
edit(oldString="Simt::IsNan", newString="isnan")  # 会自动重新格式化整个文件！
```

**验证方法**：
```bash
# 替换后检查 diff，应该只看到 API 相关的改动
git diff {file}
```
**错误做法**（会导致格式改变）：
```bash
# ❌ 禁止使用 edit 工具
edit(oldString="Simt::IsNan", newString="isnan")  # 会自动重新格式化整个文件！
```

### 其他注意事项

### 其他注意事项

1. **类型安全**: C++ API 提供编译时类型检查，C API 需要确保类型匹配。
2. **内存空间**: 保持 `__gm__` 和 `__ubuf__` 内存空间修饰符。
3. **架构限制**: 某些函数仅支持特定架构（如 3510、5102）。
4. **返回值**: 注意返回值类型的一致性。
5. **默认参数**: C++ API 的默认参数在 C API 中需要显式指定。

### 常见编译错误及修复

| 错误信息 | 原因 | 修复方法 |
|---------|------|---------|
| `error: use of undeclared identifier 'asc_uint_div'` | `asc_uint_div` 不存在 | 使用 `Simt::UintDiv`（保持原样） |
| `error: call to [host] function from [aicore] function` | 辅助函数缺少 `__aicore__` 标记 | 添加 `__aicore__` 到函数声明 |
| `error: redefinition of 'threadIdx'` | 变量名 `threadIdx` 与 `threadIdx.x` 重名 | 将变量名改为 `thread_idx` 或 `tid` |
| `error: redefinition of 'blockIdx'` | 变量名 `blockIdx` 与 `blockIdx.x` 重名 | 将变量名改为 `block_idx` 或 `bid` |
| `error: redefinition of 'blockDim'` | 变量名 `blockDim` 与 `blockDim.x` 重名 | 将变量名改为 `block_dim` |
| `error: redefinition of 'gridDim'` | 变量名 `gridDim` 与 `gridDim.x` 重名 | 将变量名改为 `grid_dim` |
| `error: expected '(' before '.' token` | 变量名与API重名导致语法错误 | 参见"变量名与API重名检测"章节，先修改变量名再替换API |

### blockIdx/gridDim 使用规范

转换 `Simt::GetBlockIdx()` 和 `Simt::GetBlockNum()` 时，使用 `.x` 属性：

```cpp
// ✅ 正确：使用 .x 属性
for (IDX_T index = blockIdx.x * blockDim.x + threadIdx.x; ...)
```

### ⚠️⚠️⚠️ 重要：变量名与API重名检测

**替换接口时必须检测变量名是否与目标API重名，否则会导致编译错误！**

#### 问题场景

当代码中存在类似以下的变量定义时：

```cpp
// ❌ 问题代码：变量名与转换后的API重名
int32_t threadIdx = Simt::GetThreadIdx<0>();   // 替换后变成: int32_t threadIdx = threadIdx.x (变量名冲突！)
int32_t blockIdx = Simt::GetBlockIdx();        // 替换后变成: int32_t blockIdx = blockIdx.x (变量名冲突！)
int32_t blockDim = Simt::GetThreadNum();       // 替换后变成: int32_t blockDim = blockDim.x (变量名冲突！)
int32_t gridDim = Simt::GetBlockNum();         // 替换后变成: int32_t gridDim = gridDim.x (变量名冲突！)
```

#### 需要检测的变量名

| 变量名 | 可能冲突的 API | 建议修改为 |
|-------|---------------|-----------|
| `threadIdx` | `threadIdx.x/y/z` | `thread_idx` 或 `tid` |
| `blockIdx` | `blockIdx.x` | `block_idx` 或 `bid` |
| `blockDim` | `blockDim.x/y/z` | `block_dim` |
| `gridDim` | `gridDim.x` | `grid_dim` |

#### 检测与修复步骤

**Step 1：替换前检测变量名**

```bash
# 检测是否存在冲突的变量名
grep -n "int32_t threadIdx" {file}
grep -n "int32_t blockIdx" {file}
grep -n "int32_t blockDim" {file}
grep -n "int32_t gridDim" {file}
grep -n "uint32_t threadIdx" {file}
grep -n "uint32_t blockIdx" {file}
# ... 检测其他类型声明
```

**Step 2：若发现冲突，先修改变量名再替换API**

```bash
# 修改变量名（使用 sed）
sed -i 's/int32_t threadIdx/int32_t thread_idx/g' {file}
sed -i 's/uint32_t threadIdx/uint32_t thread_idx/g' {file}
sed -i 's/int32_t blockIdx/int32_t block_idx/g' {file}
sed -i 's/uint32_t blockIdx/uint32_t block_idx/g' {file}
sed -i 's/int32_t blockDim/int32_t block_dim/g' {file}
sed -i 's/uint32_t blockDim/uint32_t block_dim/g' {file}
sed -i 's/int32_t gridDim/int32_t grid_dim/g' {file}
sed -i 's/uint32_t gridDim/uint32_t grid_dim/g' {file}

# 同时修改使用该变量的地方（变量名引用）
sed -i 's/\bthreadIdx\b/thread_idx/g' {file}
sed -i 's/\bblockIdx\b/block_idx/g' {file}
sed -i 's/\bblockDim\b/block_dim/g' {file}
sed -i 's/\bgridDim\b/grid_dim/g' {file}

# 然后再替换 API
sed -i 's/Simt::GetThreadIdx()/threadIdx.x/g' {file}
# ... 其他API替换
```

#### 正确示例

```cpp
// ✅ 正确：变量名不与API冲突
int32_t thread_idx = Simt::GetThreadIdx<0>();  // 替换后: int32_t thread_idx = threadIdx.x ✅
int32_t block_idx = Simt::GetBlockIdx();       // 替换后: int32_t block_idx = blockIdx.x ✅
int32_t block_dim = Simt::GetThreadNum();      // 替换后: int32_t block_dim = blockDim.x ✅
int32_t grid_dim = Simt::GetBlockNum();        // 替换后: int32_t grid_dim = gridDim.x ✅
```

#### ⚠️ 重要注意事项

1. **必须在API替换前检测并修改变量名**，否则会导致编译错误
2. **使用 `\b` 边界匹配**：修改变量名引用时使用 `\bthreadIdx\b` 避免误替换 `threadIdx.x`
3. **报告中记录变量名修改**：记录修改的变量名及修改位置
4. **自动检测所有类型声明**：包括 `int32_t`、`uint32_t`、`int64_t`、`uint64_t` 等

### ⚠️⚠️⚠️ 重要：公共头文件检测（仅针对需要修改的 Simt 文件）

**当涉及多个需要修改的 Simt 文件时，必须检测是否存在公共头文件！**

⚠️ **重要说明**：
- 只分析**需要修改的 Simt 文件**（包含 `Simt::` API 的文件）
- **不分析所有 kernel 实现文件**（可能有很多 kernel 文件，但只有部分包含 Simt:: API）
- 检测范围限定为需要修改的 Simt 文件及其引用关系

#### 问题场景

若算子有多个 Simt 文件需要转换（包含 `Simt::` API），且这些文件都引用同一个公共头文件：

```cpp
// kernel_1_simt.h（包含 Simt:: API，需要修改）
#include "op_kernel/arch35/common_header.h"  // 公共头文件

// kernel_2_simt.h（包含 Simt:: API，需要修改）
#include "op_kernel/arch35/common_header.h"  // 公共头文件

// kernel_3_simt.h（包含 Simt:: API，需要修改）
#include "op_kernel/arch35/common_header.h"  // 公共头文件

// kernel_4_impl.h（不包含 Simt:: API，不需要修改）
// ⚠️ 此文件不参与公共头文件检测
```

若在每个需要修改的 Simt 文件中单独添加 simt_api 头文件，会导致重复添加、维护困难。

#### 检测步骤

**Step 1：扫描需要修改的 Simt 文件（仅包含 Simt:: API 的文件）**

```bash
# ⚠️ 重要：仅列出包含 Simt:: API 的文件，不列出所有 kernel 文件
# 列出所有包含 Simt:: API 的文件（需要修改的文件）
grep -l "Simt::" {op_root}/op_kernel/arch35/*.h
```

**Step 2：分析需要修改的 Simt 文件的引用关系**

```bash
# ⚠️ 重要：仅检测需要修改的 Simt 文件的 #include 列表
# 不检测所有 kernel 文件
for file in {simt_files_to_modify}; do  # 仅包含 Simt:: API 的文件
    echo "=== $file ==="
    grep "^#include" $file
done
```

**Step 3：识别公共头文件（仅基于需要修改的 Simt 文件）**

公共头文件定义：被多个需要修改的 Simt 文件共同 `#include` 的头文件

公共头文件特征：
- 多个需要修改的 Simt 文件 `#include` 同一个 `.h` 文件
- 文件名包含 `common`、`shared`、`base`、`utils` 等关键词
- 位于 `include/` 目录或 `arch35/` 目录
- 定义公共宏、结构体、辅助函数

```bash
# ⚠️ 重要：仅检测被需要修改的 Simt 文件引用的头文件
# 不检测所有 kernel 文件的引用关系
cd {op_root}/op_kernel/arch35/

# 先获取需要修改的 Simt 文件列表
SIMT_FILES=$(grep -l "Simt::" *.h 2>/dev/null)

# 检测被多个需要修改的 Simt 文件共同引用的头文件
for header in *.h; do
    # 排除正在修改的 Simt 文件本身
    if echo "${SIMT_FILES}" | grep -q "$header"; then
        continue
    fi
    # 检测此头文件是否被多个需要修改的 Simt 文件引用
    count=$(grep -l "#include.*$header" ${SIMT_FILES} 2>/dev/null | wc -l)
    if [ $count -gt 1 ]; then
        echo "公共头文件: $header"
        echo "被以下需要修改的 Simt 文件引用："
        grep -l "#include.*$header" ${SIMT_FILES}
    fi
done
```

#### 输出检测结果并征求用户意见

检测完成后，**必须使用 `question` 工具输出结果并征求用户意见**：

**情况 A：检测到公共头文件**

```
检测到公共头文件：{op_root}/op_kernel/arch35/common_header.h

⚠️ 重要说明：
- 仅分析需要修改的 Simt 文件（包含 Simt:: API 的文件）
- 不分析其他 kernel 实现文件

需要修改的 Simt 文件列表：
- kernel_1_simt.h（包含 Simt:: API）
- kernel_2_simt.h（包含 Simt:: API）
- kernel_3_simt.h（包含 Simt:: API）

公共头文件被以上 Simt 文件共同引用

需要添加的 simt_api 头文件：
- simt_api/asc_simt.h
- simt_api/asc_bf16.h (bf16转换)
- simt_api/asc_fp16.h (fp16转换)
- simt_api/device_functions.h (float32转换)
- simt_api/device_atomic_functions.h (Atomic操作)

请选择头文件添加方案：
[1] 在公共头文件中添加（推荐：所有需要修改的 Simt 文件共享，只需添加一次）
[2] 在每个需要修改的 Simt 文件中单独添加（每个文件独立管理）
[3] 自定义方案（请说明）

注意：仅针对需要修改的 Simt 文件，不涉及其他 kernel 实现文件
```

**情况 B：未检测到公共头文件**

```
未检测到公共头文件

⚠️ 重要说明：
- 仅分析需要修改的 Simt 文件（包含 Simt:: API 的文件）
- 不分析其他 kernel 实现文件

需要修改的 Simt 文件列表：
- kernel_1_simt.h（包含 Simt:: API）
- kernel_2_simt.h（包含 Simt:: API）
- kernel_3_simt.h（包含 Simt:: API）

未检测到以上 Simt 文件共同引用的公共头文件

自动采用方案：在每个需要修改的 Simt 文件中单独添加 simt_api 头文件

需要添加的 simt_api 头文件：
- simt_api/asc_simt.h
- simt_api/asc_bf16.h (bf16转换)
- simt_api/asc_fp16.h (fp16转换)
- simt_api/device_functions.h (float32转换)
- simt_api/device_atomic_functions.h (Atomic操作)

执行命令示例：
for file in kernel_1_simt.h kernel_2_simt.h kernel_3_simt.h; do
    sed -i '20a #include "simt_api/asc_simt.h"' $file
    sed -i '21a #include "simt_api/asc_bf16.h"' $file
    # ... 根据需要添加其他头文件
done

是否确认执行以上方案？
```

#### 头文件添加位置

**若选择方案 1（在公共头文件中添加）**：

```bash
# 在公共头文件中添加 simt_api 头文件
# ⚠️ 必须放在 namespace 外部
# ⚠️ 必须放在其他 #include 之后

# 示例：在 common_header.h 中添加
sed -i '20a #include "simt_api/asc_simt.h"' common_header.h
sed -i '21a #include "simt_api/asc_bf16.h"' common_header.h  # 根据需要添加
sed -i '22a #include "simt_api/asc_fp16.h"' common_header.h  # 根据需要添加
```

**若选择方案 2（在每个需要修改的 Simt 文件中单独添加）**：

```bash
# ⚠️ 重要：仅在每个需要修改的 Simt 文件中添加（包含 Simt:: API 的文件）
# 不在其他 kernel 文件中添加
for file in kernel_1_simt.h kernel_2_simt.h kernel_3_simt.h; do  # 仅需要修改的 Simt 文件
    sed -i '20a #include "simt_api/asc_simt.h"' $file
    sed -i '21a #include "simt_api/asc_bf16.h"' $file  # 根据需要添加
done
```

#### ⚠️ 重要注意事项

1. **多个 Simt 文件需要修改时强制执行公共头文件检测**，不可跳过
2. **检测范围限定**：仅分析需要修改的 Simt 文件（包含 `Simt::` API），不分析所有 kernel 文件
3. **检测完成后必须征求用户意见**，不可直接执行
4. **推荐使用方案 1**：在公共头文件中添加，减少重复、便于维护
5. **报告中记录公共头文件检测结果**：包含检测方法、检测结果、用户选择、执行方案
6. **公共头文件中的头文件添加同样需要放在 namespace 外部**
7. **⚠️ 若未检测到公共头文件**：
   - **自动采用方案**：在每个需要修改的 Simt 文件中单独添加 simt_api 头文件
   - **必须征求用户确认**：输出执行方案给用户确认后再执行
   - **报告记录**：明确说明未检测到公共头文件，采用各文件单独添加方案

#### 公共头文件添加示例

**正确示例**：

```cpp
// common_header.h - 公共头文件
#ifndef COMMON_HEADER_H
#define COMMON_HEADER_H

#include "kernel_operator.h"
#include "kernel_tiling/kernel_tiling.h"
#include "simt_api/asc_simt.h"      // ✅ 在公共头文件中添加
#include "simt_api/asc_bf16.h"      // ✅ bf16 转换必需
#include "simt_api/asc_fp16.h"      // ✅ fp16 转换必需

// 公共定义
#define COMMON_MACRO xxx
struct CommonStruct { ... };

#endif  // COMMON_HEADER_H
```

**各需要修改的 Simt 文件引用**：

```cpp
// kernel_1_simt.h（包含 Simt:: API，需要修改）
#include "common_header.h"  // 自动获得 simt_api 头文件

namespace Kernel1 {
using namespace AscendC;
// 直接使用 C 风格 API：__bfloat162float、asc_atomic_add 等
}

// kernel_2_simt.h（包含 Simt:: API，需要修改）
#include "common_header.h"  // 自动获得 simt_api 头文件

namespace Kernel2 {
using namespace AscendC;
// 直接使用 C 风格 API
}

// ⚠️ 其他 kernel 文件（不包含 Simt:: API，不需要修改）
// 不参与公共头文件检测，不需要添加 simt_api 头文件
```

## 使用场景

- 将 CUDA 风格代码移植到 Ascend 平台
- 维护兼容 CUDA 的代码库
- 性能优化时选择合适的 API 风格
- 理解两种 API 风格的对应关系