# 多输出 / Inplace 更新模式设计

## 适用场景

优化器类算子通常需要同时更新多个 tensor（如 Adam 更新 var、m、v 三个参数）。atvoss 的 Elewise 模式支持多输出。

> 注意：Reduction 模式不支持多输出。多输出仅适用于 Elewise 和 Broadcast。

---

## DAG 设计

多输出通过多个 CopyOut 节点实现，在 `Outputs = Elems<...>` 中列出所有输出：

```
In0(var) → CopyIn ──┐
In1(m)   → CopyIn ──┤
In2(v)   → CopyIn ──┼→ 计算 ──┬→ CopyOut(var_out) → Out0
In3(grad) → CopyIn ──┘         ├→ CopyOut(m_out)   → Out1
                               └→ CopyOut(v_out)   → Out2

Outputs = Elems<CopyOut0, CopyOut1, CopyOut2>;
```

**设计要点**：
- 各输出分支之间可以共享中间计算结果
- 输出分支之间**不应有数据依赖**（并行写出）
- `Out0`, `Out1`, `Out2` 按顺序对应 `_def.cpp` 中注册的输出参数

---

## Inplace 更新

Inplace 算子的输出与某个输入是同一个 tensor（如 `var_out = var`）。atvoss 框架自动处理 inplace 语义，DAG 设计与非 inplace 相同。

在 `_def.cpp` 中通过算子定义标记 inplace 关系：
```cpp
this->Output("var").InplaceOutput("var_in");
```

---

## 典型算子

| 算子 | 输入数 | 输出数 | 说明 |
|------|-------|-------|------|
| ApplyAdamW | 11 | 3 | var/m/v 同时更新 |
| ApplyAdamD | 10+ | 3 | Nesterov 变体 |
| ApplyMomentum | 3 | 2 | var/accum 更新 |
| ApplyGradientDescent | 3 | 1 | 单输出（对照） |

---

## 设计 checklist

- [ ] 确定输出 tensor 数量和 inplace 关系
- [ ] DAG 中每个输出对应一个 CopyOut 节点
- [ ] Outputs = Elems<> 列出所有 CopyOut
- [ ] 输出分支之间无数据依赖
- [ ] _def.cpp 中正确注册输出参数和 inplace 关系
