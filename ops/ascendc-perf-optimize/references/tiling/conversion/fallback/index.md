# Conversion 数据转换类 — 兜底算法（Small-Channel Transpose）

> Conversion 族 Transpose/Permute 的 small-channel 分支 Tiling 算法。
>
> 将转置问题建模为 [C, N] → [N, C]，C ≤ 16 为小通道维。

---

## 1. 适用算子

Transpose, Permute, NCHW↔NHWC 等数据重排算子（C ≤ 16）

## 2. 路由

```
给定: input_shape, perm
  ├─ C ≤ 16 → small-channel transpose (本算法)
  └─ C > 16 → 回退通用 transpose（暂未收录）
```

## 3. 索引

| 文档 | 内容 |
|------|------|
| [conversion_tiling.py](script/conversion_tiling.py) | Python 参考实现（合轴 + tile计算 + offset表） |
| [tiling-flow.md](tiling-flow.md) | Tiling 推导流程 + Kernel执行骨架 |
| [tiling-fields.md](tiling-fields.md) | TilingData 字段语义 + 约束检查 |
