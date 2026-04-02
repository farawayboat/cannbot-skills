# Implementer Module: 双平台实现指南

> 条件加载模块。加载条件：`target_soc` 同时含 "ascend910b" 和 "ascend950"
> 前提：已读取 agents/ascendc-fusion-ops/implementer/main.md 核心部分、implementer/910b.md 和 implementer/950.md。

## 双平台实现指南

### 文件共存布局

```
<op_name>/
├── op_kernel/
│   ├── arch35/
│   │   ├── <op_name>_regbase.h          # ascend950 regbase kernel
│   │   └── <op_name>_regbase_common.h   # regbase 公共函数
│   ├── <op_name>.h                       # ascend910b membase kernel
│   ├── <op_name>.cpp                     # 统一入口（条件编译分发）
│   ├── <op_name>_apt.cpp                 # ascend950 独立入口（可选）
│   ├── <op_name>_tiling_data.h           # ascend910b TilingData
│   ├── <op_name>_tiling_key.h            # ascend910b TilingKey
│   └── <op_name>_struct.h               # ascend950 TilingData
├── op_host/
│   ├── arch35/                           # ascend950 tiling
│   ├── pipeline/                         # ascend910b tiling
│   ├── <op_name>_def.cpp                # 共享（多 AddConfig）
│   └── <op_name>_infershape.cpp         # 共享
├── CMakeLists.txt
```

### CMakeLists.txt 多平台配置

**ops-math 仓库**：
```cmake
set(SUPPORT_COMPUTE_UNIT "ascend910b" "ascend950")
set(SUPPORT_TILING_DIR "pipeline" "arch35")

add_all_modules_sources(
    OPTYPE {op_name}
    ACLNNTYPE aclnn
    COMPUTE_UNIT ${SUPPORT_COMPUTE_UNIT}
    TILING_DIR ${SUPPORT_TILING_DIR}
    DISABLE_IN_OPP TRUE
)
```

**ops-nn 仓库**（COMPUTE_UNIT / TILING_DIR 必须一一对应）：
```cmake
# 模式 A：算子根目录
set(SUPPORT_COMPUTE_UNIT "ascend910b" "ascend950")
set(SUPPORT_TILING_DIR "pipeline" "arch35")
add_modules_sources(HOSTNAME ${OPHOST_NAME} MODE PRIVATE DIR ${CMAKE_CURRENT_SOURCE_DIR}
    OPTYPE {op_name} ACLNNTYPE aclnn COMPUTE_UNIT ${SUPPORT_COMPUTE_UNIT}
    TILING_DIR ${SUPPORT_TILING_DIR} DISABLE_IN_OPP TRUE)
```

### _def.cpp 多 AddConfig

```cpp
OpAICoreConfig config910b;
config910b.DynamicCompileStaticFlag(true)
    .DynamicFormatFlag(false).DynamicRankSupportFlag(true)
    .DynamicShapeSupportFlag(true).NeedCheckSupportFlag(false)
    .PrecisionReduceFlag(true)
    .ExtendCfgInfo("opFile.value", "{op_name}");
this->AICore().AddConfig("ascend910b", config910b);

OpAICoreConfig config950;
config950.DynamicCompileStaticFlag(true)
    .DynamicFormatFlag(false).DynamicRankSupportFlag(true)
    .DynamicShapeSupportFlag(true).NeedCheckSupportFlag(false)
    .PrecisionReduceFlag(true)
    .ExtendCfgInfo("opFile.value", "{op_name}_apt");
this->AICore().AddConfig("ascend950", config950);
```

### 核函数 .cpp 条件编译

**方式 1：统一入口**（rms_norm 实际采用）
```cpp
// <op_name>.cpp
// membase headers
#if (defined(__CCE_AICORE__) && __CCE_AICORE__ != 310) && \
    (defined(__NPU_ARCH__) && __NPU_ARCH__ != 5102)
#include "<op_name>.h"
#endif

// regbase headers
#if (defined(__CCE_AICORE__) && __CCE_AICORE__ == 310) || \
    (defined(__NPU_ARCH__) && __NPU_ARCH__ == 5102)
#include "arch35/<op_name>_regbase.h"
#endif

extern "C" __global__ __aicore__ void {op_name}(GM_ADDR ..., GM_ADDR tiling)
{
    GET_TILING_DATA(tilingData, tiling);

#if (defined(__CCE_AICORE__) && __CCE_AICORE__ != 310) && \
    (defined(__NPU_ARCH__) && __NPU_ARCH__ != 5102)
    // membase 分支（TilingKey 0-1xxx）
    if (TILING_KEY_IS(0)) {
        Kernel{ClassName}<DTYPE_X> op;
        op.Init(..., &tilingData);
        op.Process();
    }
#endif

#if (defined(__CCE_AICORE__) && __CCE_AICORE__ == 310) || \
    (defined(__NPU_ARCH__) && __NPU_ARCH__ == 5102)
    // regbase 分支（TilingKey 5000+）
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);
    if (TILING_KEY_IS(5000)) {
        Kernel{ClassName}RegBase<DTYPE_X> op;
        op.Init(..., &tilingData);
        op.Process();
    }
#endif
}
```

**方式 2：独立入口文件**
- membase: `<op_name>.cpp`（编译目标 ascend910b）
- regbase: `<op_name>_apt.cpp`（编译目标 ascend950）

构建系统根据 `COMPUTE_UNIT` 自动选择对应入口。

**关键差异**：
- membase 和 regbase 使用**完全不同的 TilingKey 范围**
- regbase 分支必须声明 `KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY)`
- APT 独立入口通常用 `GET_TILING_DATA_WITH_STRUCT`

**regbaseConfig 中重新定义 Input/Output**

双平台算子中，ascend950 可能支持与 ascend910b 不同的 dtype 列表。
此时在 ascend950 的 AddConfig 中重新声明 Input/Output：

```cpp
OpAICoreConfig config950;
config950.Input("x").DataType({ge::DT_FLOAT16, ge::DT_BF16, ge::DT_FLOAT});
config950.Output("y").DataType({ge::DT_FLOAT16, ge::DT_BF16, ge::DT_FLOAT});
config950.ExtendCfgInfo("opFile.value", "{op_name}_apt");
this->AICore().AddConfig("ascend950", config950);
```

> 注意：仅当两个平台的 dtype 列表不同时才需要重新声明 Input/Output。此处仅展示需重新声明的部分，其他标准配置项（DynamicCompileStaticFlag 等）仍应保留，参见上方完整 AddConfig 示例。

---
