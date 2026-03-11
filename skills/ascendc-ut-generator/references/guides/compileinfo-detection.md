# CompileInfo 类型检测指南

## 为什么需要检测

不同算子使用不同的 CompileInfo 类型，命名空间也不同。跳过检测很可能导致编译错误（命名空间不匹配）或运行时错误（类型不匹配）。

---

## 检测方法

```bash
# 在 tiling 实现文件中搜索
grep -n "TilingParse" op_host/arch35/<op>_tiling_arch35.cpp
```

**典型代码行**：
```cpp
IMPL_OP_OPTILING(Mul).TilingParse<BroadcastCompileInfo>(context, compileInfo);
```

---

## 类型对照表

| TYPE | 命名空间 | 头文件 | 示例算子 |
|------|---------|--------|---------|
| `BroadcastCompileInfo` | `Ops::Base::` | `atvoss/broadcast/broadcast_tiling.h` | Mul, Div, Sub |
| `<Op>CompileInfo` | `optiling::` | 在算子tiling头文件中定义 | Add, Abs |

---

## 使用示例

### BroadcastCompileInfo（广播类算子）

```cpp
#include "atvoss/broadcast/broadcast_tiling.h"

Ops::Base::BroadcastCompileInfo compileInfo = {64, 245760};
```

### 自定义 CompileInfo（如 AddCompileInfo）

```cpp
#include "../../../../op_host/arch35/add_tiling_arch35.h"

optiling::AddCompileInfo compileInfo = {64, 245760};
```

---

## 常见错误

| 错误信息 | 原因 | 解决方案 |
|----------|------|----------|
| `'BroadcastCompileInfo' is not a member of 'optiling'` | 命名空间错误 | 使用 `Ops::Base::` |
| `no matching function for call to 'TilingParse<...>'` | 类型不匹配 | 检测正确的 TYPE |

---

## 检测流程

```
grep TilingParse → 确定 TYPE → 查上表确定命名空间 → 添加正确 include
```
