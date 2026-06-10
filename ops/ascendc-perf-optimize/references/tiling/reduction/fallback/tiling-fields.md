# Reduction 族 — TilingData 字段语义

> Reduction 族各分支（AR-FullLoad / AR-ColSplit / ARA-FullLoad / ARA-RowSplit）的 TilingData 字段并集。

---

## 1. 通用基础字段

| 字段 | 类型 | 含义 | 推导出处 |
|------|------|------|---------|
| `mode` | str | "AR" 或 "ARA" | 合轴后判定 |
| `sub_mode` | str | "FullLoad" / "ColSplit" / "RowSplit" | UB容量 vs R 阈值比较 |
| `A1` | int | 外层A轴大小 (归约轴之前所有A轴乘积) | 合轴 |
| `R` | int | 归约轴大小 | 合轴 |
| `A0` | int | 内层A轴大小 (归约轴之后所有A轴乘积) | 合轴 (AR=1) |
| `dtype` / `dtype_bytes` | str/int | 数据类型 | 输入参数 |
| `core_num` | int | 可用核数 | 输入参数 |
| `used_core_num` | int | 实际使用核数 | 多核均分 |
| `tiles_per_core` | int | 每核处理tile数 | `CeilDiv(totalTiles, coreNum)` |

## 2. UB切分字段

| 字段 | 含义 | 出现在 |
|------|------|--------|
| `tile_a0_len` | ARA模式下A0内层切分大小 | ARA |
| `r_chunk_size` | 分载模式下R方向的chunk大小 | ColSplit, RowSplit |
| `ub_former` | UB每次处理的元素数 | 所有分支 |
| `row_per_loop` | 每次UB循环处理的R行数 | ARA |
| `tmp_buf_size` | Reduce API临时缓冲字节数 | 所有分支 |

## 3. 分支标志字段

| 字段 | 含义 | 出现条件 |
|------|------|---------|
| `is_full_load` | 是否全载模式 | 所有分支 |
| `use_pattern_ra` | 是否使用Pattern::Reduce::RA | ARA模式 |
| `enable_group_reduce` | 是否启用Group Reduce | R>单核容量 + A太小 |
| `enable_welford` | 是否启用Welford Online | var/std + 分载 |
| `enable_dichotomy` | 是否启用二分累加 | sum + 精度敏感 |
| `with_index` | 是否需要索引跟踪 | argmax/argmin |

## 4. Workspace字段

| 字段 | 含义 | 出现条件 |
|------|------|---------|
| `workspace_size` | Group Reduce跨核workspace字节数 | Group Reduce启用 |
| `group_r` | R轴分组数 | Group Reduce启用 |

## 5. 分支—字段交叉表

| 字段 | AR-FullLoad | AR-ColSplit | ARA-FullLoad | ARA-RowSplit |
|------|:---:|:---:|:---:|:---:|
| mode / A1 / R / A0 | ✅ | ✅ | ✅ | ✅ |
| tile_a0_len | ➖ | ➖ | ✅ | ✅ |
| r_chunk_size | ➖ | ✅ | ➖ | ✅ |
| row_per_loop | ➖ | ➖ | ✅(=R) | ✅(<R) |
| tmp_buf_size | ✅ | ✅ | ✅ | ✅ |
| is_full_load | true | false | true | false |
| use_pattern_ra | ➖ | ➖ | ✅ | ✅ |

## 6. 对齐规则

| 场景 | 对齐 | 说明 |
|------|------|------|
| A0切分 | a0TileBase = 64(FP32) / 128(FP16) | VECTOR_REG_WIDTH/sizeof(T) |
| UB Buffer | 32B | DataCopyPad blockLen |
| srcShape[1] (ARA) | alignedCols = AlignUp(tileA0Len, 32B)/sizeof | Reduce RA 要求 |
| tmpBufSize | ≥ 4096 | Reduce API最小值 |
