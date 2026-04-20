# Tiling API 参考

> **编译要求**：atvoss Tiling API 需要 C++17。`npu_op_code_gen` 的 `COMPILE_OPTIONS` 中必须加 `-std=c++17`，否则编译报错。详见 `atvoss_add_example/op_host/CMakeLists.txt`。

## 概览

| 模式 | Tiling API | 头文件 |
|------|-----------|--------|
| Elewise | `ElewiseBaseTiling` | `atvoss/elewise/elewise_tiling.h` |
| Broadcast | `BroadcastBaseTiling<OpDag>` | `atvoss/broadcast/broadcast_tiling.h` |
| Reduction | `Tiling4ReduceOp<OpDag>` | `atvoss/reduce/reduce_tiling.h` |

---

## ElewiseBaseTiling

> 头文件：`atvoss/elewise/elewise_tiling.h`

**构造函数**：
```cpp
::Ops::Base::ElewiseBaseTiling elewiseBaseTiling(context);
// context: gert::TilingContext*
```

**方法**：

| 方法 | 签名 | 说明 |
|------|------|------|
| `DoTiling` | `DoTiling<OpDag>(EleBaseTilingData& baseTiling)` | 执行 Tiling，填充 baseTiling |

> **注意**：`ElewiseBaseTiling::GetScheMode()` 是 private 方法，不能直接调用。需通过 `tilingData->baseTiling.scheMode` 读取。

**完整用法**：
```cpp
#include "atvoss/elewise/elewise_tiling.h"

static ge::graphStatus MyOpTilingFunc(gert::TilingContext* context)
{
    auto tilingData = context->GetTilingData<MyOpTilingData>();

    ::Ops::Base::ElewiseBaseTiling elewiseBaseTiling(context);
    auto ret = elewiseBaseTiling.DoTiling<MyOpCompute<float>::OpDag>(tilingData->baseTiling);
    if (ret != ge::GRAPH_SUCCESS) {
        return ret;
    }

    // ⚠️ 不能用 elewiseBaseTiling.GetScheMode()（private）
    // ✅ 直接从 baseTiling 结构体读取
    uint32_t tilingKey = GET_TPL_TILING_KEY((uint64_t)tilingData->baseTiling.scheMode);
    context->SetTilingKey(tilingKey);

    return ge::GRAPH_SUCCESS;
}
```

---

## BroadcastBaseTiling

> 头文件：`atvoss/broadcast/broadcast_tiling.h`

**构造函数**：
```cpp
BroadcastBaseTiling<OpDag> brcBaseTiling(context);
// OpDag: DAG 类型
// context: gert::TilingContext*
```

**方法**：

| 方法 | 签名 | 说明 |
|------|------|------|
| `DoTiling` | `DoTiling()` | 标准 Tiling |
| `DoTiling` | `DoTiling(size_t extraSize, uint32_t extraBufferNum)` | 带额外 Buffer 的 Tiling |
| `GetSchMode` | `GetSchMode()` → `uint32_t` | 获取调度模式 |

**完整用法**：
```cpp
#include "atvoss/broadcast/broadcast_tiling.h"

BroadcastBaseTiling<MyCompute<float>::OpDag> brcBaseTiling(context);
auto ret = brcBaseTiling.DoTiling();

tilingKey = GET_TPL_TILING_KEY(brcBaseTiling.GetSchMode());
context->SetTilingKey(tilingKey);
```

**带 extraSize**：
```cpp
auto ret = brcBaseTiling.DoTiling(extraSize, extraBufferNum);
```

---

## Reduce Tiling

> 头文件：`atvoss/reduce/reduce_tiling.h`

### ReduceOpInputParam

输入参数结构体，通过 `GetInputParam` 填充：

```cpp
ReduceOpInputParam opInput;
ReduceOpTmpl::GetInputParam(context, opInput,
    xShape, xFormat, xDataType,
    axis, keepDims, ...);
```

### ReduceTilingKey

Tiling 输出的 Key 结构体：

| 字段 | 类型 | 说明 |
|------|------|------|
| `patternID` | `uint32_t` | 归约模式（AR_PATTERN, ARA_PATTERN 等） |
| `loopARCount` | `uint32_t` | 每个归约轴的循环次数 |
| `loopInnerARCount` | `uint32_t` | 内部循环次数 |

### Tiling4ReduceOp

执行 Reduce Tiling 并填充 TilingKey：

```cpp
ReduceTilingKey key;
Tiling4ReduceOp<MyReduceDag>(context, opInput, key);
```

**完整用法**：
```cpp
#include "atvoss/reduce/reduce_tiling.h"

ReduceOpInputParam opInput;
ReduceOpTmpl::GetInputParam(context, opInput, xShape, xFormat, xDataType, axis, keepDims, ...);

ReduceTilingKey key;
Tiling4ReduceOp<ReduceSumDag<float, float>::OpDag>(context, opInput, key);

const uint64_t tilingKey = GET_TPL_TILING_KEY(
    key.patternID,
    key.loopARCount,
    key.loopInnerARCount
);
context->SetTilingKey(tilingKey);
```

---

## Tiling 注册入口

所有模式通用的 Tiling 注册模式：

```cpp
static ge::graphStatus TilingParseForMyOp([[maybe_unused]] gert::TilingParseContext* context)
{
    return ge::GRAPH_SUCCESS;
}

struct MyOpCompileInfo {};

IMPL_OP_OPTILING(MyOp)
    .Tiling(MyOpTilingFunc)
    .TilingParse<MyOpCompileInfo>(TilingParseForMyOp);
```

---

## 官方算子参考路径

```bash
# 查阅官方 atvoss 算子 Tiling 实现
${ASCEND_HOME_PATH}/opp/built-in/op_impl/ai_core/tbe/impl/ops_math/ascendc/
${ASCEND_HOME_PATH}/opp/built-in/op_impl/ai_core/tbe/impl/ops_nn/ascendc/
```
