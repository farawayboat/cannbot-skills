# 手动安装自定义算子并通过 aclnn 接口运行精度测试

本文档描述在 `build.sh --pkg` 无法完整执行时，如何手动构建 `libcust_opapi.so` 并安装为 CANN vendor 包，使自定义算子可通过 `aclnn*` 接口在真机上执行端到端精度测试。

> 适用场景：ops-math 等大仓中其他算子编译失败导致 `build.sh --pkg` 无法通过，但目标算子本身编译正常。

## 前置条件

| 条件 | 说明 |
|------|------|
| 算子 cmake 编译已通过 | tiling `.o` 和 infershape `.o` 已生成在 `build/` 目录 |
| kernel binary 已生成 | `.o` 和 `.json` 文件已在 `build/` 或已安装的 CANN 中 |
| aclnn 源码已自动生成 | `build/autogen/aclnn_<op>.cpp` 和 `.h` 已存在 |
| CANN 环境可用 | benchmark CANN 或标准 CANN 均可，需 `libnnopbase.so` |

## 架构概览

```
aclnn 调用链:

  用户代码
    │
    ▼
  aclnnXxxGetWorkspaceSize()    ← libcust_opapi.so 提供
    │
    ├── GenOpTypeId("Xxx", resources)   ← 注册算子 + 嵌入 kernel binary
    │
    ├── NnopbaseGetExecutor("Xxx")      ← NnopBase 查找算子
    │       │
    │       └── 读取 binary_info_config.json  ← 必须有！否则返回 NULL
    │           读取 aic-*-ops-info.json
    │           查找 tiling func (gert::DefaultOpImplSpaceRegistry)
    │
    └── NnopbaseRunForWorkspace()
    │
    ▼
  aclnnXxx()                    ← libcust_opapi.so 提供
    └── NnopbaseRunWithWorkspace() → 执行 kernel
```

**关键发现**：NnopBase 通过 `binary_info_config.json` 发现算子。缺少此文件会导致 `NnopbaseGetExecutor` 返回 NULL（error 161001），即使 `GenOpTypeId` 注册成功也没用。

## 最短路径（7 步）

以 `AddScalar` 算子、`ascend910b` 平台为例。替换时只需全局替换算子名和平台名。

### 变量定义

```bash
# ---- 按需修改 ----
OP_NAME=AddScalar              # 算子名（大驼峰）
OP_NAME_LOWER=add_scalar       # 算子名（下划线）
SOC=ascend910b                 # 目标平台
REPO={workspace_root}/ops-math    # 算子仓库
CANN=$ASCEND_HOME_PATH  # 运行时 CANN
BUILD=$REPO/build              # cmake 构建目录
WORK=/tmp/${OP_NAME_LOWER}_manual    # 工作目录
VENDOR=$CANN/opp/vendors/custom_${OP_NAME_LOWER}  # vendor 安装目录

mkdir -p $WORK
```

### Step 1: 确认 cmake 编译产物

```bash
# 找到 tiling .o（可能在任意子目录的 CMakeFiles 下）
TILING_O=$(find $BUILD -name "${OP_NAME_LOWER}_tiling_pipeline.cpp.o" -path "*/CMakeFiles/*" | head -1)
echo "Tiling: $TILING_O"

# 找到 infershape .o
INFER_O=$(find $BUILD -name "${OP_NAME_LOWER}_infershape.cpp.o" -path "*/CMakeFiles/*" | head -1)
echo "InferShape: $INFER_O"

# 找到 aclnn 自动生成源码
ACLNN_SRC=$BUILD/autogen/aclnn_${OP_NAME_LOWER}.cpp
ACLNN_HDR=$BUILD/autogen/aclnn_${OP_NAME_LOWER}.h
echo "Aclnn: $ACLNN_SRC"

# 确认 kernel binary
KERNEL_DIR=$BUILD/binary/ascend910b/${OP_NAME_LOWER}  # 或已安装位置
ls $KERNEL_DIR/*.o $KERNEL_DIR/*.json 2>/dev/null

# 验证 registration symbol 名
nm $TILING_O | grep "op_impl_register.*${OP_NAME}"
# 应输出：optiling::op_impl_register_optiling_<OpName>
nm $INFER_O | grep "op_impl_register.*${OP_NAME}"
# 应输出：ops::op_impl_register_infershape_<OpName>
```

> **注意**：tiling `.o` 和 infershape `.o` 可能编译在其他算子的 CMakeFiles 目录下（cmake 的 object library 归属与 target 顺序有关），用 `find` 搜索最可靠。

如果还没有 cmake 编译产物，先运行部分编译：

```bash
source $CANN/bin/setenv.bash
cd $REPO && mkdir -p build && cd build
cmake .. -DASCEND_CANN_PACKAGE_PATH=$CANN -DASCEND_COMPUTE_UNIT=$SOC
make ophost_math_tiling_obj ophost_math_infer_obj -j16
```

### Step 2: 创建 l0op 资源文件 + namespace shim

**资源文件** (`${OP_NAME_LOWER}_resource.cpp`)：

这个文件做三件事：(1) 引用 tiling/infershape 注册对象，(2) 声明嵌入的 kernel binary 符号，(3) 提供 `l0op::*` 资源函数供 `ACLNN_WITH_BINARY` 宏使用。

```cpp
// ${OP_NAME_LOWER}_resource.cpp
#include "register/op_impl_registry.h"
#include <vector>
#include <tuple>
#include <map>
#include <graph/ascend_string.h>

using OP_HOST_FUNC_HANDLE = std::vector<void *>;
using OP_RES = std::tuple<const uint8_t *, const uint8_t *>;
using OP_BINARY_RES = std::vector<OP_RES>;
using OP_RUNTIME_KB_RES = std::vector<OP_RES>;
using OP_RESOURCES = std::map<ge::AscendString,
    std::tuple<OP_HOST_FUNC_HANDLE, OP_BINARY_RES, OP_RUNTIME_KB_RES>>;

// 引用 tiling/infershape 注册对象（符号在 tiling .o 和 infershape .o 中）
namespace optiling {
    extern gert::OpImplRegisterV2 op_impl_register_optiling_${OP_NAME};
}
namespace ops {
    extern gert::OpImplRegisterV2 op_impl_register_infershape_${OP_NAME};
}

// kernel binary 嵌入符号（由 ld -r -b binary 生成）
// 每个 kernel variant 需要 json + o 各两对 start/end
extern const uint8_t _binary_${OP_NAME}_fp16_101_high_performance_json_start[];
extern const uint8_t _binary_${OP_NAME}_fp16_101_high_performance_json_end[];
extern const uint8_t _binary_${OP_NAME}_fp16_101_high_performance_o_start[];
extern const uint8_t _binary_${OP_NAME}_fp16_101_high_performance_o_end[];
extern const uint8_t _binary_${OP_NAME}_fp32_102_high_performance_json_start[];
extern const uint8_t _binary_${OP_NAME}_fp32_102_high_performance_json_end[];
extern const uint8_t _binary_${OP_NAME}_fp32_102_high_performance_o_start[];
extern const uint8_t _binary_${OP_NAME}_fp32_102_high_performance_o_end[];

namespace l0op {

void * ${OP_NAME}TilingRegisterResource() {
    return &optiling::op_impl_register_optiling_${OP_NAME};
}
void * ${OP_NAME}InferShapeRegisterResource() {
    return &ops::op_impl_register_infershape_${OP_NAME};
}
void * ${OP_NAME}TuningRegisterResource() {
    return nullptr;
}

const OP_BINARY_RES& ${OP_NAME}KernelResource() {
    // 每个 variant 对应 2 个条目：json pair + binary pair
    static const OP_BINARY_RES resource = {
        {_binary_${OP_NAME}_fp16_101_high_performance_json_start,
         _binary_${OP_NAME}_fp16_101_high_performance_json_end},
        {_binary_${OP_NAME}_fp16_101_high_performance_o_start,
         _binary_${OP_NAME}_fp16_101_high_performance_o_end},
        {_binary_${OP_NAME}_fp32_102_high_performance_json_start,
         _binary_${OP_NAME}_fp32_102_high_performance_json_end},
        {_binary_${OP_NAME}_fp32_102_high_performance_o_start,
         _binary_${OP_NAME}_fp32_102_high_performance_o_end},
    };
    return resource;
}

const OP_RUNTIME_KB_RES& ${OP_NAME}TuningResource() {
    static const OP_RUNTIME_KB_RES resource = {};
    return resource;
}

} // namespace l0op
```

**namespace shim** (`namespace_shim.cpp`)：

当 tiling/infershape `.o` 用主 CANN 编译（`Ops::Base::` 命名空间），但运行时 CANN 提供 `ops::` 命名空间时需要：

```cpp
// namespace_shim.cpp — 桥接编译期/运行时命名空间差异
#include <cstdint>
namespace gert { class InferShapeContext; }

namespace ops {
extern uint32_t InferShape4Elewise(gert::InferShapeContext*);
}

namespace Ops {
namespace Base {
uint32_t InferShape4Elewise(gert::InferShapeContext* ctx) {
    return ops::InferShape4Elewise(ctx);
}
}
}
```

> **何时需要 namespace shim**：用 `nm $INFER_O | grep InferShape4Elewise` 检查。如果引用 `Ops::Base::InferShape4Elewise` 而运行时 CANN 提供 `ops::InferShape4Elewise`，则需要 shim。两个 CANN 版本一致时无需此文件。

### Step 3: 编译并链接 libcust_opapi.so

```bash
cd $WORK
CANN_INC=$CANN/include
REPO_INC=$REPO/common/inc/op_api
TILING_A=$CANN/aarch64-linux/lib64/libtiling_api.a

# 3a. 编译 aclnn 入口（启用 ACLNN_WITH_BINARY 嵌入 kernel 资源）
g++ -c -fPIC -D_GLIBCXX_USE_CXX11_ABI=0 -DACLNN_WITH_BINARY -O2 \
    -I$CANN_INC -I$REPO_INC \
    $ACLNN_SRC -o aclnn_${OP_NAME_LOWER}.o

# 3b. 编译资源文件
g++ -c -fPIC -D_GLIBCXX_USE_CXX11_ABI=0 -O2 \
    -I$CANN_INC \
    ${OP_NAME_LOWER}_resource.cpp -o ${OP_NAME_LOWER}_resource.o

# 3c. 编译 namespace shim（如需要）
g++ -c -fPIC -D_GLIBCXX_USE_CXX11_ABI=0 -O2 \
    namespace_shim.cpp -o namespace_shim.o

# 3d. 用 ld -r -b binary 嵌入 kernel binary
#     每个 kernel variant 的 .json 和 .o 文件各做一次
for f in $KERNEL_DIR/*.json $KERNEL_DIR/*.o; do
    base=$(basename $f | tr '.-' '__')  # 替换 . 和 - 为 _
    ld -r -b binary -o bin_${base}.o "$f"
done

# 3e. 链接最终 .so
g++ -shared -fPIC -D_GLIBCXX_USE_CXX11_ABI=0 \
    -o libcust_opapi.so \
    aclnn_${OP_NAME_LOWER}.o \
    ${OP_NAME_LOWER}_resource.o \
    namespace_shim.o \
    bin_*.o \
    "$TILING_O" "$INFER_O" \
    $TILING_A \
    -L$CANN/lib64 -lnnopbase \
    -Wl,--no-as-needed \
    -L$CANN/opp/built-in/op_proto/lib/linux/aarch64 -l:libopsproto.so \
    -L$CANN/opp/built-in/op_impl/ai_core/tbe/op_tiling/lib/linux/aarch64 -l:liboptiling.so \
    -l:libmetadef.so -l:libgraph.so -l:liberror_manager.so -l:libregister.so -l:libexe_graph.so \
    -Wl,--as-needed \
    -Wl,-rpath,$CANN/lib64:$CANN/opp/built-in/op_proto/lib/linux/aarch64:$CANN/opp/built-in/op_impl/ai_core/tbe/op_tiling/lib/linux/aarch64
```

验证：

```bash
nm -D libcust_opapi.so | grep "T aclnn"
# 应输出 aclnn<OpName> 和 aclnn<OpName>GetWorkspaceSize

nm -D libcust_opapi.so | grep "T.*l0op"
# 应输出 5 个 l0op:: 资源函数
```

### Step 4: 构建 vendor 目录结构

```bash
# 创建目录结构
mkdir -p $VENDOR/op_api/lib
mkdir -p $VENDOR/op_api/include
mkdir -p $VENDOR/op_impl/ai_core/tbe/config/$SOC
mkdir -p $VENDOR/op_impl/ai_core/tbe/kernel/$SOC/${OP_NAME_LOWER}
mkdir -p $VENDOR/op_impl/ai_core/tbe/kernel/config/$SOC

# 复制文件
cp $WORK/libcust_opapi.so           $VENDOR/op_api/lib/
cp $ACLNN_HDR                       $VENDOR/op_api/include/
cp $KERNEL_DIR/*.o $KERNEL_DIR/*.json  $VENDOR/op_impl/ai_core/tbe/kernel/$SOC/${OP_NAME_LOWER}/

# version.info
echo "Version=9.0.0" > $VENDOR/version.info
```

### Step 5: 创建 NnopBase 发现所需的配置文件（关键！）

#### 5a. ops-info.json

```bash
cat > $VENDOR/op_impl/ai_core/tbe/config/$SOC/aic-${SOC}-ops-info.json << 'EOF'
{
  "${OP_NAME}": {
    "attr": { "list": "scalar_value" },
    "attr_scalar_value": {
      "paramType": "required", "type": "float", "value": "all"
    },
    "coreType": { "value": "AiCore" },
    "dynamicCompileStatic": { "flag": "true" },
    "dynamicFormat": { "flag": "false" },
    "dynamicRankSupport": { "flag": "true" },
    "dynamicShapeSupport": { "flag": "true" },
    "input0": {
      "dtype": "float16,float32", "format": "ND,ND",
      "name": "x", "paramType": "required", "shape": "all",
      "unknownshape_format": "ND,ND"
    },
    "output0": {
      "dtype": "float16,float32", "format": "ND,ND",
      "name": "y", "paramType": "required", "shape": "all",
      "unknownshape_format": "ND,ND"
    },
    "needCheckSupport": { "flag": "false" },
    "opFile": { "value": "${OP_NAME_LOWER}" },
    "opInterface": { "value": "${OP_NAME_LOWER}" },
    "prebuildPattern": { "value": "Opaque" },
    "precision_reduce": { "flag": "true" }
  }
}
EOF
```

> 此文件的 `attr`、`input`、`output` 结构必须与算子的 `_def.cpp` 和 `_binary.json` 一致。可从 build 产物 `build/opp/op_impl/built-in/ai_core/tbe/config/$SOC/aic-${SOC}-ops-info.json` 中提取该算子的条目（如果 cmake 编译生成了它）。

#### 5b. binary_info_config.json（**这是 NnopBase 发现算子的关键文件**）

```bash
cat > $VENDOR/op_impl/ai_core/tbe/kernel/config/$SOC/binary_info_config.json << 'EOF'
{
  "${OP_NAME}": {
    "dynamicRankSupport": true,
    "simplifiedKeyMode": 0,
    "params": {
      "inputs": [
        {"name": "x", "index": 0, "paramType": "required", "formatMode": "static_nd_agnostic"}
      ],
      "outputs": [
        {"name": "y", "index": 0, "paramType": "required", "formatMode": "static_nd_agnostic"}
      ]
    },
    "binaryList": [
      {
        "coreType": 2,
        "simplifiedKey": [
          "${OP_NAME}/d=0,p=0/1,2/1,2",
          "${OP_NAME}/d=1,p=0/1,2/1,2"
        ],
        "binPath": "${SOC}/${OP_NAME_LOWER}/${OP_NAME}_fp16_101_high_performance.o",
        "jsonPath": "${SOC}/${OP_NAME_LOWER}/${OP_NAME}_fp16_101_high_performance.json"
      },
      {
        "coreType": 2,
        "simplifiedKey": [
          "${OP_NAME}/d=0,p=0/0,2/0,2",
          "${OP_NAME}/d=1,p=0/0,2/0,2"
        ],
        "binPath": "${SOC}/${OP_NAME_LOWER}/${OP_NAME}_fp32_102_high_performance.o",
        "jsonPath": "${SOC}/${OP_NAME_LOWER}/${OP_NAME}_fp32_102_high_performance.json"
      }
    ]
  }
}
EOF
```

**simplified key 格式**：`OpName/d=<dynamic>,p=<perf>/<dtype>,<format>/<dtype>,<format>`

| dtype code | 含义 | format code | 含义 |
|-----------|------|------------|------|
| 0 | float32 (ACL_FLOAT) | 2 | ND |
| 1 | float16 (ACL_FLOAT16) | 0 | NCHW |
| 2 | int8 | 1 | NHWC |
| 3 | int32 | 29 | FRACTAL_NZ |
| 9 | int64 | | |
| 12 | bool | | |
| 27 | bf16 | | |

#### 5c. 可选：kernel config json

如果 build 产物中有 `add_scalar.json` 配置文件，也复制过来：

```bash
# 从 build 产物中找到
find $BUILD -name "${OP_NAME_LOWER}.json" -path "*/kernel/config/*" 2>/dev/null
# 复制
cp $BUILD/.../add_scalar.json $VENDOR/op_impl/ai_core/tbe/kernel/config/$SOC/
```

### Step 6: 注册 vendor 优先级

```bash
# 编辑 config.ini，在 load_priority 中添加 vendor 名
CONFIG_INI=$CANN/opp/vendors/config.ini

if [ -f "$CONFIG_INI" ]; then
    # 追加到已有列表
    if ! grep -q "custom_${OP_NAME_LOWER}" "$CONFIG_INI"; then
        sed -i "s/load_priority=/load_priority=custom_${OP_NAME_LOWER},/" "$CONFIG_INI"
    fi
else
    echo "load_priority=custom_${OP_NAME_LOWER}" > "$CONFIG_INI"
fi

cat $CONFIG_INI
```

### Step 7: 编译测试程序并运行

```bash
# 编译测试
g++ -o test_aclnn_${OP_NAME_LOWER} test_aclnn_${OP_NAME_LOWER}.cpp \
    -I$CANN/include -I$VENDOR/op_api/include \
    -L$CANN/lib64 -L$VENDOR/op_api/lib \
    -lascendcl -lcust_opapi \
    -D_GLIBCXX_USE_CXX11_ABI=0 -O2 \
    -Wl,-rpath,$CANN/lib64:$VENDOR/op_api/lib

# 运行
export LD_LIBRARY_PATH=$CANN/lib64:/usr/local/Ascend/driver/lib64/driver:$VENDOR/op_api/lib
export ASCEND_OPP_PATH=$CANN/opp
export ASCEND_HOME_PATH=$CANN

./test_aclnn_${OP_NAME_LOWER}
```

## 最终 vendor 目录结构

```
$CANN/opp/vendors/custom_<op>/
├── op_api/
│   ├── include/
│   │   └── aclnn_<op>.h                          # aclnn 头文件
│   └── lib/
│       └── libcust_opapi.so                       # aclnn 入口 + tiling + infershape + kernel 资源
├── op_impl/ai_core/tbe/
│   ├── config/<soc>/
│   │   └── aic-<soc>-ops-info.json                # 算子元数据
│   └── kernel/
│       ├── <soc>/<op_lower>/
│       │   ├── <OpName>_fp16_101_high_performance.o      # kernel binary
│       │   ├── <OpName>_fp16_101_high_performance.json   # kernel 描述
│       │   ├── <OpName>_fp32_102_high_performance.o
│       │   └── <OpName>_fp32_102_high_performance.json
│       └── config/<soc>/
│           ├── binary_info_config.json             # ★ NnopBase 发现算子的关键
│           └── <op_lower>.json                     # kernel variant 配置（可选）
└── version.info
```

## 常见陷阱

### 1. NnopbaseGetExecutor 返回 NULL (error 161001)

**症状**：`aclnnXxxGetWorkspaceSize` 返回 161001

**原因**：缺少 `binary_info_config.json`，NnopBase 无法发现算子

**修复**：按 Step 5b 创建 `binary_info_config.json`

**诊断**：
```bash
# 启用 CANN debug 日志
export ASCEND_GLOBAL_LOG_LEVEL=0
./test_program 2>&1
# 查看日志
grep -i "${OP_NAME}" ~/ascend/log/debug/plog/plog-*.log | grep -i "binary_info_config\|regInfo\|executor"
```

### 2. undefined symbol: Ops::Base::InferShape4Elewise

**症状**：链接或加载时报未定义符号

**原因**：编译 CANN 的 InferShape 头文件使用 `Ops::Base::` 命名空间，运行时 CANN 提供 `ops::` 命名空间

**修复**：添加 `namespace_shim.cpp`

### 3. _GLIBCXX_USE_CXX11_ABI 不匹配

**症状**：链接时大量 `std::string` 相关未定义符号

**原因**：CANN 库使用旧 ABI（`_GLIBCXX_USE_CXX11_ABI=0`），编译时未设此标志

**修复**：所有编译命令加 `-D_GLIBCXX_USE_CXX11_ABI=0`

### 4. ld -r -b binary 符号名规则

`ld -r -b binary` 生成的符号名规则：将文件名中的 `/` `.` `-` 全部替换为 `_`，然后加前缀 `_binary_` 和后缀 `_start` / `_end` / `_size`。

例如 `AddScalar_fp16_101_high_performance.json` → `_binary_AddScalar_fp16_101_high_performance_json_start`

### 5. vendor 不生效

检查清单：
1. `config.ini` 中 `load_priority` 包含 vendor 名
2. vendor 目录名与 `config.ini` 中一致
3. `ASCEND_OPP_PATH` 正确指向含 `vendors/` 的 `opp` 目录
4. `aic-<soc>-ops-info.json` 文件名中的 `<soc>` 与实际运行 SoC 一致

### 6. torch_npu 测试

torch_npu 中的 `torch.add(x, scalar)` 会自动路由到注册的 AddScalar 算子。直接使用 Python 测试：

```python
import torch, torch_npu
x = torch.randn(4, 256, dtype=torch.float32).npu()
out = x + 1.5  # 会调用 AddScalar
expected = x.cpu() + 1.5
print("PASS" if torch.allclose(out.cpu(), expected) else "FAIL")
```

## 不需要的文件

以下文件在 `ACLNN_WITH_BINARY` 模式下**不需要**（已验证）：

| 文件 | 为什么不需要 |
|------|-------------|
| `libcust_opsproto_rt2.0.so` | opapi .so 已内含 infershape 注册 |
| `libcust_opmaster_rt2.0.so` | opapi .so 已内含 tiling 注册 |
| `metadef_shim.cpp` | 仅在编译/运行 CANN 命名空间不一致时需要 |

## 适配其他算子的检查清单

将本流程适配到其他算子时，需要修改的地方：

- [ ] 替换 `OP_NAME` / `OP_NAME_LOWER`
- [ ] `resource.cpp` 中的 kernel binary 符号声明（根据实际 kernel variant 数量和命名调整）
- [ ] `resource.cpp` 中的 `KernelResource()` 条目数（每个 variant = 2 条目：json + binary）
- [ ] `binary_info_config.json` 中的 simplified key（dtype code 根据实际 dtype 填写）
- [ ] `ops-info.json` 中的 attr、input、output 结构（匹配 `_def.cpp`）
- [ ] 多输入/多输出算子需调整 `params` 结构
- [ ] 多平台算子需在每个 SOC 下创建对应配置
