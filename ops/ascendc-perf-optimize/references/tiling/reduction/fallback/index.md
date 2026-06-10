# Reduction 归约类 — 兜底算法

> Reduction 族（ReduceSum, ReduceMax, Softmax, LayerNorm, ArgMax）的官方参考 Tiling 算法。
>
> 按合轴后结构分为 **AR**（最内维归约）和 **ARA**（非尾轴归约）两大模式，每个模式又分 FullLoad / Split 两个子分支。

---

## 1. 路由流程

```
给定: shape, axes, dtype, op_type

Step 0 — 合轴: 标记 A/R → 消除冗余维 → 合并相邻同类型轴

Step 1 — 模式判定:
  ├─ A0=1 → AR模式 (Level 2 Reduce API)
  │   ├─ R ≤ UB阈值 → AR-FullLoad
  │   └─ R > UB阈值 → AR-ColSplit
  │
  └─ A0>1 → ARA模式 (Pattern::Reduce::RA)
      ├─ R ≤ UB阈值 → ARA-FullLoad
      └─ R > UB阈值 → ARA-RowSplit

Step 2 — 正交增强:
  ├─ Group Reduce (R跨核)
  ├─ Welford Online (var/std)
  ├─ 二分累加 (精度敏感sum)
  └─ With-Index (argmax/argmin)
```

## 2. 索引

| 文档 | 内容 |
|------|------|
| [reduction_tiling.py](script/reduction_tiling.py) | Python 参考实现（合轴 + AR/ARA全部分支 + 增强算法） |
| [tiling-flow.md](tiling-flow.md) | Tiling 推导流程 + 各分支算法细节 + 决策树 |
| [tiling-fields.md](tiling-fields.md) | 各分支 TilingData 字段语义 + 交叉表 |
