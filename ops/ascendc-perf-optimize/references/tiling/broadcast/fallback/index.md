# Broadcast 广播类 — 兜底算法

> Broadcast 族（Add, Mul, Sub 等含广播语义的二元/多元逐元素算子）的官方参考 Tiling 算法。
>
> 按合轴后维度数分为四个分支：**OneDim**（单维线性） / **UB-Broadcast**（UB内API广播） / **NDDMA-Broadcast**（硬件stride=0） / **Dynamic-UB**（动态接口）。

---

## 1. 路由流程

```
给定: N个输入shape + 1个输出shape + dtype + ubSize + coreNum

Step 0 — 合轴:
  补维(左补1) → 标记广播轴flag位图 → 合并相邻同flag轴 → 计算strides

Step 1 — 分支判定:
  ├─ 合轴后仅1维 → OneDim
  └─ 合轴后>1维 →
      ├─ DAV_2201 → UB Broadcast 静态接口
      └─ DAV_3510 → 决策链选择 NDDMA / Dynamic-UB
```

## 2. 索引

| 文档 | 内容 |
|------|------|
| [broadcast_tiling.py](script/broadcast_tiling.py) | Python 参考实现（DimensionCollapse + 全部分支） |
| [tiling-flow.md](tiling-flow.md) | 通用 Tiling 推导流程 + 各分支算法细节 |
| [tiling-fields.md](tiling-fields.md) | 各分支 TilingData 字段语义对照表 |
