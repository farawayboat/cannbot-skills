# Tensor API 速查索引

## 按开发流程

| 阶段 | 核心接口 | 文档 |
|------|---------|------|
| **1. 定义 Layout** | `MakeRowMajorLayout`, `MakeNZLayout`, `MakeZNLayout` | [Layout 构造](02_tensor_definition/layout_construction.md) |
| **2. 构造 Tensor** | `MakeTensorTrait`, `GlobalTensor`, `LocalTensor` | [Tensor 构造](02_tensor_definition/tensor_construction.md) |
| **3. 分块切分** | `MakeTile`, `ZippedDivided`, `LocalTile` | [Tile 操作](03_tiling_partitioning/tile_operations.md) |
| **4. GM→L1** | `DataCopy` | [DataCopy 详解](04_data_movement_gm2l1/data_copy_gm2l1.md) |
| **5. L1→L0** | `LoadData` | [LoadData 详解](05_data_movement_l12l0/load_data.md) |
| **6. Cube 计算** | `Mmad` | [Mmad 详解](06_cube_compute/mmad_interface.md) |
| **7. L0C→GM** | `FixPipe` | [FixPipe 详解](07_data_movement_l0c2gm/fixpipe.md) |

## TPosition 速查

| TPosition | Buffer | 容量 | 对齐 | Layout 要求 |
|-----------|--------|------|------|------------|
| `GM` | Global Memory | GB | 无 | RowMajor/ColumnMajor |
| `A1` | L1 左矩阵 | 512KB 共享 | 32B | NZ/ZN |
| `B1` | L1 右矩阵 | 512KB 共享 | 32B | NZ/ZN |
| `C1` | L1 Bias | 512KB 共享 | 32B | RowMajor |
| `A2` | L0A | 64KB | 512B | **必须 NZ** |
| `B2` | L0B | 64KB | 512B | NZ/ZN |
| `C2` | BiasTable | 1KB | 64B | RowMajor |
| `CO1` | L0C | 64KB×2 | 64B | NZ |
| `VECIN` | UB 输入 | ~128KB | 32B | RowMajor |
| `VECOUT` | UB 输出 | ~128KB | 32B | RowMajor |

## Layout 选择速查

| 场景 | 推荐 Layout | 构造接口 |
|------|-----------|---------|
| GM 输入/输出 | RowMajor | `MakeRowMajorLayout<T>(row, col)` |
| L1 左矩阵 (A) | NZ | `MakeNZLayout<T>(row, col)` |
| L1 右矩阵 (B) | NZ 或 ZN | `MakeNZLayout` / `MakeZNLayout` |
| L0A/L0B | NZ | `MakeNZLayout<T>(row, col)` |
| L0C | NZ | `MakeNZLayout<T>(row, col)` |
| Vector 计算 | RowMajor | `MakeRowMajorLayout<T>(row, col)` |

## 分形尺寸速查

| 数据类型 | 内层分块 | C0 维度 |
|---------|---------|---------|
| half (2B) | 16 × 16 | 16 |
| float (4B) | 16 × 8 | 8 |
| int8_t (1B) | 16 × 32 | 32 |
| bfloat16 (2B) | 16 × 16 | 16 |

## 数据流动路径

```
GM (RowMajor) → DataCopy → L1 (NZ) → LoadData → L0A/L0B (NZ)
                                                    ↓ Mmad
GM (RowMajor) ← FixPipe ← L0C (NZ) ←
```

## 常见约束

| 约束项 | 要求 |
|--------|------|
| 分形对齐 | 矩阵维度必须是 16 的倍数 |
| GM 数据长度 | 32 字节对齐 |
| L1 起始地址 | 32 字节对齐 |
| L0A/L0B 起始地址 | 512 字节对齐 |
| L0C 起始地址 | 64 字节对齐 |
| Fixpipe 单次搬运 | ≤ 4KB |
| BiasTable 最大长度 | half: 512, float: 256 |

## 常见错误速查

详见 [常见错误速查](common_errors.md) - 13 种常见错误模式及解决方案。

## 性能 Checklist

- [ ] K 方向累加（减少写回次数）
- [ ] L0A/L0B/L0C 双缓冲
- [ ] 充分利用 L0 容量（64KB）
- [ ] 连续 Layout 优先
- [ ] 地址 32 字节对齐
- [ ] 矩阵尺寸对齐到 16
- [ ] 多核负载均衡

## API 分类索引

### Layout API
- `MakeLayout`, `MakeShape`, `MakeStride`
- `MakeRowMajorLayout`, `MakeColumnMajorLayout`
- `MakeNZLayout`, `MakeZNLayout`
- `GetShape`, `GetStride`, `Size`, `Rank`

### Tensor API
- `MakeTensorTrait`, `GlobalTensor`, `LocalTensor`
- `MakeGlobalPtr`, `MakeL1Ptr`, `MakeL0APtr`

### 数据搬运 API
- `DataCopy` (GM↔L1, L1↔L1)
- `LoadData` (L1→L0)
- `FixPipe` (L0C→GM)

### 计算 API
- `Mmad` (矩阵乘加)
- `Duplicate` (填充)

### 分块 API
- `MakeTile`, `MakeCoord`
- `ZippedDivided`, `InnerPartition`, `LocalTile`
