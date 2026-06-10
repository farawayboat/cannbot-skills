# Elementwise 逐元素类 — 兜底算法

> Elementwise 族（Sin, Cos, Abs, Exp 及逐元素激活函数）的官方参考 Tiling 算法。
>
> 所有输入输出 Shape 相同，展平为 1D 线性处理。含 FP16/BF16 升精度分支。

---

## 1. 适用算子

Sin, Cos, Abs, Exp, Add (同shape), Mul (同shape) 等逐元素算子

## 2. 路由

```
给定: shape, dtype, op_type
  ├─ 所有输入输出shape相同 → Elementwise (本算法)
  └─ shape不同 → Broadcast分支
```

## 3. 索引

| 文档 | 内容 |
|------|------|
| [elewise_tiling.py](script/elewise_tiling.py) | Python 参考实现（多核切分 + UB切分 + 升精度分支） |
| [tiling-flow.md](tiling-flow.md) | Tiling 推导流程 + Kernel执行模型 |
| [tiling-fields.md](tiling-fields.md) | TilingData 字段语义 + 约束常量 |
