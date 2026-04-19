# TilingData 结构参考

## 决策矩阵

| 场景 | 是否需要自定义 TilingData | 典型算子 |
|------|------------------------|---------|
| **Broadcast** | 不需要 | Add, Mul, Sub |
| **Elewise（无额外参数）** | 必须定义包装结构体 | Abs, Exp, Sin |
| **Elewise（有额外参数）** | 定义包装结构体 + 自定义字段 | Fills, Muls |
| **Reduction** | 不需要（使用预定义 ReduceOpTilingData） | ReduceSum, ReduceMax |

---

## EleBaseTilingData

> 头文件：`atvoss/elewise/elewise_base_struct.h`

框架预定义的 Elewise 基础 Tiling 数据结构，包含 scheMode、多核切分、UB 切分等信息。

### 包装规则

**必须定义包装结构体**，即使没有额外参数：

```cpp
// ✅ 正确：定义包装结构体
struct MyOpTilingData {
    ::Ops::Base::EleBaseTilingData baseTiling;  // 框架基础部分
};

// ❌ 错误：类型别名（会导致编译错误）
// using MyOpTilingData = ::Ops::Base::EleBaseTilingData;
```

### 添加自定义字段

```cpp
struct FillsTilingData {
    ::Ops::Base::EleBaseTilingData baseTiling;  // 框架基础部分（必须是第一个成员）
    int64_t value;                              // 算子自定义字段
};
```

自定义字段通过 `SetVar` 注入到 Kernel：
```cpp
// Kernel 侧
sch.template SetVar<float, 0>(tilingData.myValue);
```

---

## ReduceOpTilingData

框架预定义的 Reduce Tiling 数据结构，无需自定义。直接使用：

```cpp
REGISTER_TILING_DEFAULT(ReduceOpTilingData);
GET_TILING_DATA_WITH_STRUCT(ReduceOpTilingData, tilingData, tiling);
```

---

## Broadcast TilingData

Broadcast 模式无需自定义 TilingData。`BroadcastSch` 内部自动处理。

---

## 注册与获取宏

| 宏 | 位置 | 说明 |
|----|------|------|
| `REGISTER_TILING_DEFAULT(Type)` | Kernel 函数开头 | 注册 TilingData 类型（Elewise / Reduce 必须） |
| `GET_TILING_DATA(var, tiling)` | Kernel 函数内 | 获取框架预定义的 TilingData（Elewise 用） |
| `GET_TILING_DATA_WITH_STRUCT(Type, var, tiling)` | Kernel 函数内 | 获取自定义结构体的 TilingData（Reduce / 自定义 Elewise 用） |

### 使用对照

| 模式 | 注册 | 获取 |
|------|------|------|
| **Elewise（标准）** | `REGISTER_TILING_DEFAULT(MyOpTilingData)` | `GET_TILING_DATA(tilingData, tiling)` |
| **Elewise（自定义）** | `REGISTER_TILING_DEFAULT(MyOpTilingData)` | `GET_TILING_DATA_WITH_STRUCT(MyOpTilingData, tilingData, tiling)` |
| **Reduction** | `REGISTER_TILING_DEFAULT(ReduceOpTilingData)` | `GET_TILING_DATA_WITH_STRUCT(ReduceOpTilingData, tilingData, tiling)` |
| **Broadcast** | 不需要 | 不需要 |
