# TilingKey 机制参考

## 核心原理

Host 侧通过 `SetTilingKey()` 传递模板参数 → Kernel 侧通过模板参数接收 → 编译器实例化不同的 Kernel 版本。

**流程**：
1. Host 侧：`BaseTiling.DoTiling()` → 计算最优调度模式
2. Host 侧：`GET_TPL_TILING_KEY(...)` → 将参数打包为 `uint64_t`
3. Host 侧：`context->SetTilingKey(tilingKey)` → 传递给 Kernel
4. Kernel 侧：模板参数接收 → 编译器实例化对应版本

**三处一致性规则**：TilingKey 参数在以下三处的**顺序和数量必须完全一致**：

```
_struct.h / _tiling_key.h:
    ASCENDC_TPL_ARGS_DECL(OpName, param1, param2, param3)   ← 声明

_tiling.cpp:
    GET_TPL_TILING_KEY(value1, value2, value3)              ← 生成（顺序一致）

_apt.cpp:
    template <type1 param1, type2 param2, type3 param3>     ← 接收（顺序一致）
    __global__ void kernel(...)
```

**参数约定**：
- **第 1 个参数始终是 `schMode`**（调度模式）— 控制调度器如何调度
- **第 2+ 个参数用于 DAG 变体选择** — 如 dtype、算法属性、reduction 模式等
- 每多一个参数，kernel 实例化数量翻倍，需权衡二进制大小

---

## 宏参考

### 通用宏

| 宏 | 说明 |
|----|------|
| `GET_TPL_TILING_KEY(...)` | 将参数打包为 uint64_t TilingKey |
| `ASCENDC_TPL_ARGS_DECL(OpName, ...)` | 声明算子的模板参数（*_struct.h 中） |
| `ASCENDC_TPL_SEL(...)` | 定义模板参数选择器 |
| `ASCENDC_TPL_ARGS_SEL(...)` | 包装 SEL 参数 |

### Elewise 专用宏

| 宏 | 说明 |
|----|------|
| `ASCENDC_TPL_UINT_DECL(name, count, type, ...)` | 声明无符号整数模板参数 |
| `ASCENDC_TPL_UINT_SEL(name, type, ...)` | 选择无符号整数模板参数 |
| `ASCENDC_TPL_UI_LIST` | 参数列表类型标记 |

**Elewise TilingKey 定义示例**（*_struct.h）：
```cpp
#include "atvoss/elewise/elewise_base_struct.h"
#include "ascendc/host_api/tiling/template_argument.h"

ASCENDC_TPL_ARGS_DECL(
    MyOp,
    ASCENDC_TPL_UINT_DECL(schMode, 1, ASCENDC_TPL_UI_LIST, 0, 1)
);

ASCENDC_TPL_SEL(
    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_UINT_SEL(schMode, ASCENDC_TPL_UI_LIST, 0, 1)
    )
);
```

**多参数 TilingKey 生成**（Host 侧）：
```cpp
schMode = tiling_->baseTiling.scheMode;
const uint64_t tilingKey = GET_TPL_TILING_KEY(schMode, dType);
context_->SetTilingKey(tilingKey);
```

### Broadcast 专用宏

| 宏 | 说明 |
|----|------|
| `BRC_TEMP_SCH_MODE_KEY_DECL(schMode)` | 声明 Broadcast schMode 模板参数 |
| `BRC_TEMP_SCH_MODE_KEY_SEL(schMode)` | 选择 Broadcast schMode 模板参数 |

**Broadcast TilingKey 定义示例**（*_struct.h）：
```cpp
#include "atvoss/broadcast/broadcast_base_struct.h"

ASCENDC_TPL_ARGS_DECL(MyBrcOp, BRC_TEMP_SCH_MODE_KEY_DECL(schMode));
ASCENDC_TPL_SEL(ASCENDC_TPL_ARGS_SEL(BRC_TEMP_SCH_MODE_KEY_SEL(schMode)));
```

### Reduce 专用宏

| 宏 | 头文件 | 说明 |
|----|--------|------|
| `REDUCE_TPL_PARAM` | `reduce_tiling_key_decl.h` | Kernel 模板参数声明（展开为 3 个 uint32_t） |
| `REDUCE_TPL_VALUE` | `reduce_tiling_key_decl.h` | Kernel 模板参数传递 |
| `REDUCE_TPL_KEY_DECL()` | `reduce_tiling_key_decl.h` | *_tiling_key.h 中声明 Reduce TilingKey（contiguous 模式） |
| `REDUCE_TPL_KEY_DECL_NON_CONTIGUOUS()` | `reduce_tiling_key_decl.h` | *_tiling_key.h 中声明 Reduce TilingKey（含非连续模式，增加 IsContiguous 参数） |
| `GEN_REDUCE_TILING_KEY(tilingKey, key)` | `reduce_tiling_key_decl.h` | Host Tiling 中将 ReduceTilingKey 结构体打包为 uint64_t |

**宏展开**：
```cpp
#define REDUCE_TPL_PARAM uint32_t PatternID, uint32_t LoopARCount, uint32_t LoopInnerARCount
#define REDUCE_TPL_VALUE PatternID, LoopARCount, LoopInnerARCount
```

**Reduce TilingKey 定义示例**（*_tiling_key.h）：
```cpp
#include "atvoss/reduce/reduce_tiling_key_decl.h"
#include "atvoss/reduce/reduce_tiling_key_sel.h"

// 标准模式（连续内存）
ASCENDC_TPL_ARGS_DECL(ReduceSum, REDUCE_TPL_KEY_DECL());

// 支持非连续内存模式（增加 IsContiguous 参数）
ASCENDC_TPL_ARGS_DECL(ReduceSum, REDUCE_TPL_KEY_DECL_NON_CONTIGUOUS());
```

**Host Tiling 中生成 TilingKey**：
```cpp
// 方式一：手动拆分参数
const uint64_t tilingKey = GET_TPL_TILING_KEY(
    key.patternID, key.loopARCount, key.loopInnerARCount);

// 方式二：直接打包 ReduceTilingKey 结构体（推荐）
uint64_t tilingKey;
GEN_REDUCE_TILING_KEY(tilingKey, key);
context->SetTilingKey(tilingKey);
```

---

## Broadcast schMode 枚举

| schMode 值 | 调度模式 | 说明 |
|-----------|----------|------|
| 1, 2 | NDDMA | 非连续 DMA 模式，硬件直接支持广播 |
| 101-109 | UB Brc | UB 内部广播，不同 tail 处理策略 |
| 201-202 | OneDim | 单维广播优化模式 |
| 301-305 | Transpose | 带 transpose 的广播模式 |
| 999 | Custom | 自定义模式 |

> 框架通过 `BroadcastBaseTiling.DoTiling()` 自动选择最优 schMode，开发者无需手动指定。

---

## Reduce 模板参数

### PatternID — 归约模式

| 值 | 模式 | 说明 |
|----|------|------|
| `AR_PATTERN` = 11 | (A, R) | 保留轴 + 归约轴 |
| `ARA_PATTERN` = 20 | (A, R, A) | 保留-归约-保留 |
| `ARAR_PATTERN` = 31 | (A, R, A, R) | 多轴交替归约 |

### LoopARCount — 循环次数

| 值 | 说明 |
|----|------|
| `A1R0` = 10 | 1 个保留轴 + 0 个内部归约循环 |
| `A2R0` = 20 | 2 个保留轴 |
| `A1R2` = 12 | 1 个保留轴 + 2 个内部归约循环 |

### LoopInnerARCount — 内部循环次数

| 值 | 说明 |
|----|------|
| `C0` = 0 | 无内部循环 |
| `C1` = 1 | 1 层内部循环 |
| `C2` = 2 | 2 层内部循环 |

---

## 合轴逻辑（Reduction）

将 N 维 shape + axes 简化为更少维度。每个维度标记为 **A**（保留轴）或 **R**（归约轴），然后：

1. **消除冗余维度**：size=1 且内存连续的维度消除
2. **合并相邻同类型轴**：相邻维度都是 A（或都是 R）→ 合并（乘积）

**示例**：
- `shape=[2,100,4], axes=[1,2]` → 标记 A,R,R → 相邻 R 合并 → `[2, 400]` = (A, R) → AR_PATTERN
- `shape=[2,3,4,5,6,7,8], axes=[1,2,4]` → 标记 A,R,R,A,R,A,A → 合并 → `[2,12,5,6,56]` = (A,R,A,R,A) → 多轴归约
