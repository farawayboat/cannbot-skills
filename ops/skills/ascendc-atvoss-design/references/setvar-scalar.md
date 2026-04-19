# 运行时参数设计（SetVar & 自定义 TilingData 字段）

## 问题背景

部分算子需要在运行时传递标量参数到 Kernel（如 fills 的填充值、adam 的 maximize_factor、leaky_relu 的 alpha）。atvoss 框架通过 TilingData 自定义字段 + `SetVar` 机制实现。

---

## 判断是否需要运行时参数

```
算子有额外标量参数（非 tensor 输入）?
├─ NO → 不需要（标准 TilingData wrapper 即可）
│
└─ YES → 参数来源?
         ├─ 算子属性（OpDef 中的 Attr）→ Host Tiling 读取 → TilingData 自定义字段
         ├─ 编译期常量 → DAG 中用 MAKE_CONST(T, val)，不需要 SetVar
         └─ 运行时计算值 → Host Tiling 计算 → TilingData 自定义字段
```

---

## 设计方案

### 1. DAG 中声明参数占位符

在 DAG 定义中使用 `Placeholder::Var<T, N>` 标记运行时参数位置：

```
                    Placeholder::Var<float, 0> (运行时标量)
                              │
Input → CopyIn → Muls(input, var0) → CopyOut → Output
```

- `T`：参数数据类型
- `N`：参数索引（从 0 开始，多个参数用 0, 1, 2...）

### 2. TilingData 结构体添加自定义字段

```cpp
struct MyOpTilingData {
    ::Ops::Base::EleBaseTilingData baseTiling;  // 框架基础部分（必须是第一个成员）
    float myScalarParam;                         // 自定义字段
    int64_t anotherParam;                        // 可添加多个
};
```

### 3. Host Tiling 中填充自定义字段

```cpp
auto tilingData = context->GetTilingData<MyOpTilingData>();
// ... DoTiling ...
tilingData->myScalarParam = someValue;  // 从算子属性或计算得出
```

### 4. Kernel 入口中通过 SetVar 注入

```cpp
GET_TILING_DATA(tilingData, tiling);
TPipe pipe;
ElementwiseSch<schMode, OpDag> sch(&(tilingData.baseTiling), &pipe);
sch.template SetVar<float, 0>(tilingData.myScalarParam);  // 索引与 Placeholder::Var 对应
sch.Init(x, y);
sch.Process();
```

---

## 典型场景

| 场景 | 参数来源 | 设计方式 |
|------|---------|---------|
| Fills（填充指定值） | 算子属性 `value` | TilingData 加 `int64_t value` 字段 |
| Muls（乘标量） | 算子输入（标量 tensor） | TilingData 加 `float scalar` 字段 |
| LeakyRelu（alpha 系数） | 算子属性 `alpha` | TilingData 加 `float alpha` 字段 |
| ApplyAdamW（maximize） | 算子属性 `maximize` | TilingData 加 `float maximizeFactor` 字段 |

---

## 多个运行时参数

多个参数使用不同索引：

```cpp
// DAG 中
using Var0 = Placeholder::Var<float, 0>;  // 第一个参数
using Var1 = Placeholder::Var<float, 1>;  // 第二个参数

// Kernel 中
sch.template SetVar<float, 0>(tilingData.param0);
sch.template SetVar<float, 1>(tilingData.param1);
```

---

## 与 MAKE_CONST 的区别

| | `MAKE_CONST(T, val)` | `Placeholder::Var<T, N>` + SetVar |
|---|---------------------|----------------------------------|
| 值 | 编译期确定 | 运行时确定 |
| 用途 | 固定常量（如 1.0、-1） | 算子属性、动态计算值 |
| 性能 | 编译器优化更充分 | 运行时注入 |
| 示例 | Bool Add 中 `Mins(result, 1)` | Fills 中 `value` |

---

## 设计 checklist

- [ ] 识别算子中的标量参数（非 tensor 输入）
- [ ] 判断参数是编译期常量还是运行时值
- [ ] 编译期常量 → MAKE_CONST；运行时值 → Var + SetVar
- [ ] 确定 Var 索引编号（从 0 开始）
- [ ] TilingData struct 添加对应字段
- [ ] Host Tiling 中填充字段值
- [ ] Kernel 入口中 SetVar 索引与 Placeholder::Var 对应
