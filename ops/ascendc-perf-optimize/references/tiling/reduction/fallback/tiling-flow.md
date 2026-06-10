# Reduction 族 — Tiling 流程

> Reduction 族（ReduceSum, ReduceMax, Softmax, LayerNorm, ArgMax）Tiling 推导流程。

---

## 1. 算法分支决策树

```
给定: shape, axes, dtype, op_type

Step 0 — 合轴:
  标记 A(保留)/R(归约) → 消除冗余维 → 合并相邻同类型轴

Step 1 — 单轴 vs 多轴:
  ├─ 单轴 (AR 或 ARA) → Step 2
  └─ 多轴 (ARAR交替) → 展开为嵌套循环, 每个R维按Step 2判定

Step 2 — A0 决定模式:
  ├─ A0=1 → AR模式 (最内维归约, Level 2 Reduce API)
  │   ├─ R ≤ UB容量阈值 → AR-FullLoad (整行驻留)
  │   └─ R > UB容量阈值 → AR-ColSplit (沿R分chunk)
  │
  └─ A0>1 → ARA模式 (非尾轴归约, Pattern::Reduce::RA)
      ├─ R ≤ UB容量阈值 → ARA-FullLoad ([R,tileA0Len]整块驻留)
      └─ R > UB容量阈值 → ARA-RowSplit (每次搬r<R行,跨chunk合并)

Step 3 — 正交维度 (算法增强):
  ├─ R太大+A太小 → Group Reduce (跨核分R)
  ├─ 分载+两个关联统计量 → Welford Online
  ├─ Sum精度敏感 → 二分累加
  └─ 归约+极值位置 → With-Index (Compare+Select)
```

---

## 2. AR 模式 (A0=1, 最内维归约)

### 2.1 FullLoad: 整行数据驻留UB

**条件**: R ≤ R_max (UB容量阈值)

```
全载阈值: 2*R*dtype + DB开销 + tmpBuf ≤ ubSize
rowsPerCore = CeilDiv(A1, coreNum)
```

**数据流**: `GM (A1,R) → UB(R) → ReduceMax/ReduceSum → result(1) → GM(A1)`

### 2.2 ColSplit: R方向分段

**条件**: R > R_max

```
chunkCols = 由UB容量确定的最大列宽度
numChunks = CeilDiv(R, chunkCols)
每chunk: CopyIn → Reduce → 跨chunk合并(Max取最大/Sum累加)
```

---

## 3. ARA 模式 (A0>1, 非尾轴归约)

### 3.1 FullLoad: 全部R行驻留UB

**条件**: R ≤ R_max (受repeatTimes≤255约束)

```
a0TileBase = 64 (FP32) / 128 (FP16)
A0Inner: 三约束取最小
  1. UB容量: factorMax = (ubSize-fixedOverhead) / ubPerTile
  2. A0维度: a0FactorMax = CeilDiv(A0, a0TileBase)
  3. 多核均衡: a0InnerMax = CeilDiv(A1*a0FactorMax, coreNum)
tileA0Len = A0Inner * a0TileBase

数据流: GM(A1,R,A0) → DataCopyPad(blockCount=R) → UB(R, alignedCols)
  → ReduceMax Pattern::Reduce::RA → result(alignedCols) → GM
```

### 3.2 RowSplit: 每次搬r<R行

**条件**: R > R_max

每次搬入r行，分多次完成全部R行归约，跨chunk合并(Max/Add)。

---

## 4. tmpBufSize 公式

```
perRepeat = 256 / sizeof(dtype)
perBlock = 32 / sizeof(dtype)
repeats = (rLengthAlign + perRepeat - 1) / perRepeat
tmpBufSize = ceil(repeats / perBlock) * perBlock * sizeof(dtype)
tmpBufSize = max(tmpBufSize, 4096)
```

---

## 5. Group Reduce (R跨核)

```
条件: R > 单核容量 且 A太小 < coreNum

Phase 1 (各核独立): 每核处理 A[段] × R[段] → partial → workspace
SyncAll()
Phase 2 (合并): 遍历各核partial, 合并为最终结果

Workspace: coreNum × CeilAlign(outAAlign × 2 × sizeof(int32_t), 256)
```

---

## 6. Welford Online (分载+两关联统计量)

分载模式下流式计算两个相关统计量(如 reduce_var/std)。单遍扫描，增量更新M和S。

条件: `op_type=var/std` 且分载模式

---

## 7. rLength vs rLengthAlign 使用对照

| 参数位置 | 用rLength(有效) | 用rLengthAlign(对齐) |
|---------|:---:|:---:|
| DataCopyPad blockLen | ✅ | ❌ |
| Reduce API count | ✅ | ❌ |
| UB内rowOffset | ❌ | ✅ |
| Buffer大小分配 | ❌ | ✅ |
