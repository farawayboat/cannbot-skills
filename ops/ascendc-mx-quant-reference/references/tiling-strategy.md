# MX 量化算子 Tiling 切分策略

## 一、切分策略总览

DynamicMxQuant 的 Tiling 设计基于三层决策：路径选择 → UB 切分 → 多核切分。

```
输入 shape: [d0, d1, ..., axis, ..., dN]
合轴后等价: [preAxisSize, quantAxisSize, postAxisSize]

路径选择:
  1. 非尾轴 + 可优化 → 优化路径（Group 粒度调度）
  2. 尾轴 + blockSize=32 → 尾轴负载均衡路径（二维切分）
  3. 其他 → 通用路径（按 preAxisSize*blockSizeNum 或 postAxisSize 切分）
```

## 二、通用路径 Tiling

### 合轴

```cpp
preAxisSize = product(shape[0:axis])     // axis 前所有维度的乘积
quantAxisSize = shape[axis]               // 量化轴大小
postAxisSize = product(shape[axis+1:N])  // axis 后所有维度的乘积
blockSizeNumInAxis = ceil(quantAxisSize / blocksize)  // 量化轴上的 block 数量

// 合轴后 preAxisSize 乘上 blockSizeNumInAxis
preAxisSize *= blockSizeNumInAxis
```

### UB 容量估算

```
UB 可用大小 = (ubSize - 2KB 预留) / 2(double buffer) / 2(input bytes) / 3(buffer 数) / blockSize
```

三路 buffer：输入 x buffer、输出 y buffer、scale buffer。

### 非尾轴切分 (ubDim)

**优先切 postAxisSize**（ubDim=2）：
```
if postAxisSize > maxUbAvailable:
    ubFactor = 偶数对齐(maxUbAvailable)
    ubDim = 2
    uo = ceil(postAxisSize / ubFactor)
```

**再切 preAxisSize**（ubDim=0）：
```
else:
    ubFactor = postAxisSize
    maxUbAvailable /= postAxisSize
    ubDim = 0
    ubFactor = min(preAxisSize, maxUbAvailable)
    // 对齐到 blockSizeNumInAxis 的整数倍
    if maxUbAvailable > blockSizeNumInAxis:
        ubFactor = (maxUbAvailable / blockSizeNumInAxis) * blockSizeNumInAxis
    uo = ceil(preAxisSize / ubFactor)
```

### 尾轴切分

尾轴场景只切 preAxisSize：
```
ubFactor = min(preAxisSize, maxUbAvailable)
uo = ceil(preAxisSize / ubFactor)
```

### 多核切分

```
spliteCoreData = (ubDim == 2) ? uo * preAxisSize : uo
coreData = ceil(spliteCoreData / totalCoreNum)
usedCoreNum = ceil(spliteCoreData / coreData)
blockFactor = ceil(spliteCoreData / usedCoreNum)
tailBlockFactor = spliteCoreData - (usedCoreNum - 1) * blockFactor
```

当数据量不足以利用全部核时，会自适应减小 UB 切分粒度以增加并行度。

### tilingKey 编码

```
baseKey:
  100 → 尾轴
  110 → 非尾轴大尾 (postAxisSize > vRegSize)
  120 → 非尾轴小尾

axisScaleKey:
  0 → blockSizeNumInAxis 为偶数且尾轴（直接写回 scale）
  1 → 需要 scale post 处理

tilingKey = baseKey + axisScaleKey
```

## 三、非尾轴优化路径 Tiling

### 优化条件

```python
def IsOptForNotLastQuantAxis(tilingParam):
    if postAxisSize <= 128:  # 小尾
        return blockSize == 32 and postAxisSize >= 64
    else:  # 大尾
        return groupPerUb >= 1  # UB 至少放得下 1 个 Group
```

### Group 概念

一个 Group = 2 个 block（对应 scale 的 interleave 维度为 2）。
```
mAlignBlockCount = blockSizeNumInAxis  // 量化轴方向的 block 数
mAlignGroupCount = ceil(mAlignBlockCount / 2)  // Group 数
```

### UB 容量（按 Group 估算）

```
xUbSize = nAlignNum * blockSize * 2(blocks_per_group) * 2(input_bytes)
yUbSize = nAlignNum * blockSize * 2(blocks_per_group) * 1(output_byte)
scaleUbSize = 2(blocks_per_group) * nAlignNum * 1(scale_byte)

if postAxisSize > 128:  # 大尾需要额外 buffer
    tmpBufferUbSize = 2 * nAlignNum * 2  // 1/scale 暂存
    tmpScaleBufferUbSize = 2 * nAlignNum * 1  // scale interleave 暂存
    groupPerUb = (ubSize - 2KB) / 2(DB) / (x + y + scale + tmp + tmpScale)
else:
    groupPerUb = (ubSize - 2KB) / 2(DB) / (x + y + scale)
```

### tilingKey 编码（优化路径）

```
万位: 1 = 小尾(postAxisSize <= 128), 2 = 大尾(postAxisSize > 128)
十位: roundMode (0=round, 1=floor, 4=rint)
个位: calcMode (0/1/2/3 对应不同 scaleAlg + dstTypeMax 组合)
```

示例：`10041` = 小尾 + rint + calcMode=1(scaleAlg=1)

## 四、尾轴 BlockSize=32 路径 Tiling

### 设计思想

当量化轴是尾轴且 blockSize=32 时，采用二维切分实现更好的负载均衡。

### 合轴为二维

```
rowNum = product(shape[0:-1])  // 最后一维以外的所有维度合并
colNum = shape[-1]              // 尾轴大小
```

### 二维切分

```
行方向: rowTileNum 个核
列方向: colTileNum 个核
总核数 = rowTileNum * colTileNum <= totalCoreNum

每个核处理:
  rowNormalBlockNum 行 + 可能的 rowTailLen 尾行
  colNormalBlockNum 列块(每块 256 元素) + 可能的 colTailLen 尾列
```

### UB 容量

```
maxUbBlockNum = UB 能放下的处理块数 (以 1x32 为单位，对齐到 8 的倍数)
```

### tilingKey 编码

```
10 → scaleAlg = 0
11 → scaleAlg = 1
12 → scaleAlg = 2
```

## 五、Workspace 用途

### 大小计算

```cpp
workspaces[0] = platformLibApiWorkSpaceSize + CeilAlign(mxScaleSize, 512)
```

两部分组成：
1. 平台库 API 所需的 workspace
2. mxScale 临时存储空间（当 blockSizeNumInAxis 为奇数时，先写 workspace 再 post 处理回写）

### Scale Post 处理触发条件

当 `blockSizeNumInAxis % 2 == 1` 时：
- Kernel 先将 scale 写入 workspace 中的 mxScale 区域
- `DynamicMxQuantPost` 将 workspace 中的 scale 按 2-interleave 格式重排后写回 mxScale 输出

## 六、Schedule Mode

当 `blockSizeNumInAxis % 2 == 1` 时，设置 `ScheduleMode(1)`（batch mode），确保所有核同时启动，避免 post 处理时的同步问题。

## 七、关键数值常量

| 常量 | 值 | 含义 |
|------|-----|------|
| RESERVED_UB_SIZE | 2KB | UB 预留空间 |
| N_ALIGN32/64/128 | 32/64/128 | 融合尾轴对齐选项 |
| BLOCK_PER_GROUP | 2 | 一个 Group 包含的 block 数 |
| OPTIMISE_MAX_BLOCK_SIZE | 320 | 优化路径的 blockSize 上限 |
| WORKSPACE_ALIGN_SIZE | 512 | Workspace 对齐粒度 |
| SINGLE_LOOP_MIN_COLS | 128 | 单次循环最小列数 |
| DIM1_BLOCK_COUNT | 8 | 一维 block 计数 |
| MAX_MTE_BLOCK_COUNT | 4095 | MTE 最大 block 计数 |
