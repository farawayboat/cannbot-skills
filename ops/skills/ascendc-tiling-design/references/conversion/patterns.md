# Conversion 类算子模式

> 本文档按 conversion 子场景逐步补充设计模式；当前已经展开的是 **small-channel transpose** 这一支。

## 1. 当前适用场景

当前这部分内容面向 small-channel transpose，常见特征是：

- 输入输出元素总数相同，但维度顺序发生重排
- 需求描述中出现 transpose / permute / NCHW→NHWC / `[M, N] -> [N, M]`
- 核心代价来自数据重排，不是跨元素归约
- 通道维较小，可先按 `C <= 16` 判断
- 其余维度可以展平成一条长轴 `N`
- kernel 可以按 `[C, N] -> [N, C]` 或等价形式理解

---

## 2. 如何合轴

small-channel transpose 的关键是先把问题整理成：

```text
输入:  [C, N]
输出:  [N, C]
```

合轴时优先遵守下面两条：

- 先保留被转到末维或首维的那组小通道轴，合成总通道数 `C`
- 其余轴保持原有相对顺序，合成一条长轴 `N`

常见例子：

- `[3, H, W] -> [H, W, 3]` 可合成 `C = 3, N = H * W`
- 如果有多条小轴一起参与重排，只要它们在目标布局里仍然相邻，也可以先合成一条总通道轴 `C`

如果被移动的轴在目标布局中不再相邻，或者 transpose 后还混入了更复杂的 layout 变换，就不要强行套这条分支。

---

## 3. 路由原则

### 融合场景说明

本文档整体适用于 small-channel transpose 的场景判断。

如果问题里除了 transpose 之外，还带有逐元素后处理或类型转换，可以考虑放到同一个 tile pipeline 中一起实现。

后续章节会以 `TransDataTo5HD + Gather` 这一类实现为例，说明 small-channel transpose 的建模和 tiling 方式。

### 这类融合场景下不推荐默认走的路线

| 路线 | 为什么当前不优先 |
|------|----------------|
| 通用 transpose API | 在部分 small-channel 融合场景下，内部固定开销可能过大 |
| 标量抽取再重排 | `GetValue / SetValue` 吞吐太差 |
| 逐像素 DMA 提取 | `blockLen` 太小，DMA setup 成本占主导 |

当前章节的核心是：**small-channel transpose 先做场景判断；如果目标是融合实现，再进一步参考这条分支。** 后续新增其他场景时，可以在同一文档下继续补充分支。

---

## 4. 统一建模方式

为了让 tiling 可计算，先把问题统一成：

```text
输入:  [C, N]
输出:  [N, C]
```

其中：

- `C` 是小通道维
- `N` 是展开后的长轴
- 如果后续还有逐元素后处理或类型转换，把它们视为每个元素独立的后处理

这个建模方式的好处：

- transpose 路径只需要处理“小 C + 大 N”
- `C` 决定 buffer 预算、offset 生成公式和写回宽度
- `N` 决定 tile 数、多核切分和尾块处理

---

## 5. Tiling 核心参数

### 参数定义

| 参数 | 含义 |
|------|------|
| `C` | 小通道维 |
| `N` | 展平后的长轴 |
| `tileN` | 每个 tile 处理的有效元素数 |
| `tileNA` | `tileN` 对齐后的 UB 宽度 |
| `repeats` | `TransDataTo5HD` 的重复次数 |
| `totalTiles` | 总 tile 数 |
| `blockDim` | 实际使用的 vector core 数 |
| `invC` | 可选标量，某些实现会用 `1.0f / C` 计算 `floor(k / C)` |

### 对齐规则

```cpp
tileNA = AlignUp(tileN, 32);
repeats = tileNA / 16;
```

这里用 32 元素对齐，是为了同时兼顾：

- FP32 输入搬运时的 32B 对齐
- half `vnchwconv` 路径的 16-half block 组织
- 后续 `Gather / Cast / CopyOut` 的连续处理

这里的 `tileNA` 属于 host/tiling 设计口径。实际执行到尾块时，`TransDataTo5HD` 的 `repeats` 往往会按 `AlignUp(curN, 16) / 16` 计算；这是 runtime 的 tail-tile 口径，和固定 tile 宽度并不冲突。

---

## 6. UB 预算公式

小通道 transpose 融合路径的 UB 预算可以直接写成：

```text
ubBytes = tileNA * (16 * C + 32)
```

拆解如下：

- `2 * C * tileNA * sizeof(float)`：`VECIN` 双缓冲
- `2 * C * tileNA * sizeof(uint8)`：`VECOUT` 双缓冲
- `C * tileNA * sizeof(half)`：half 中间 buffer
- `16 * tileNA * sizeof(half)`：`vnchwconv` 输出 buffer
- `C * tileNA * sizeof(uint32_t)`：kernel 侧生成并复用的 gather offset UB buffer

在 `C = 3` 时可化成：

```text
ubBytes = tileNA * 80
```

offset 生成在 kernel `Init` 阶段完成。scratch 复用要按实际 UB 规划判断。举例来说，当 `C` 较小且 `vnchwconv` 输出 buffer 容量足够时，可以临时复用它作为 `tmp / p / float index` scratch；此时 UB 预算仍然是上面的公式。若容量不足，需要分块生成 offset，或单独预留 scratch UB，避免 scratch 覆盖 `offsetBuf` 或后续 `vnBuf`。

### repeat 上限

`TransDataTo5HD` 的 `repeats` 不能超过 255，因此：

```cpp
repeats = tileNA / 16 <= 255
tileNA <= 4080
```

最终 `tileN` 必须同时满足：

- UB 容量约束
- `repeats <= 255`
- 向量对齐约束

---

## 7. tile 大小计算方法

```cpp
uint32_t ubBudget = ubSize - reservedBytes;
uint32_t perElemBytes = 16 * C + 32;
uint32_t tileNMax = AlignDown(ubBudget / perElemBytes, 32);
tileNMax = Min(tileNMax, 255 * 16);  // 同时满足 UB 和 repeats 上限

uint32_t tileN = AlignUp(CeilDiv(N, blockDim), 32);  // 先按目标核数均分
if (tileN > tileNMax) {
    uint32_t minTiles = CeilDiv(N, tileNMax);
    uint32_t alignedTiles = CeilDiv(minTiles, blockDim) * blockDim;  // 让总 tile 数更接近 blockDim 的整数倍
    tileN = AlignUp(CeilDiv(N, alignedTiles), 32);
}

// 如果采用 reciprocal 路线生成 floor(k / C)，可在 tiling 中保留这个标量。
tiling.invC = 1.0f / static_cast<float>(C);
```

这一步的目标不是“把 tile 做到越大越好”，而是：

- 单 tile 尽量大，减少调度开销
- 但总 tile 数又足够多，能够铺满所有核

---

## 8. 多核切分策略

### 原则

- `blockDim = min(可用 vector core 数, totalTiles)`
- `totalTiles = CeilDiv(N, tileN)`
- 尽量让 `totalTiles` 接近 `blockDim` 的整数倍

### 推荐分配方式

```cpp
blockDim = Min(coreNum, totalTiles);
tilesPerCore = CeilDiv(totalTiles, blockDim);
startTile = blockIdx * tilesPerCore;
endTile = Min(startTile + tilesPerCore, totalTiles);
```

这样做的目的：

- 尽可能让可用的 vector core 都有活干
- 避免前面很多核只做 1 个 tile、最后一个核扛大尾巴
- 保持 CopyIn / Compute / CopyOut 的流水节奏稳定

如果 `N` 较小，导致 `totalTiles < coreNum`，则实际只开 `totalTiles` 个核，不做空核占位。

---

## 9. gather offset 生成设计

### 整体用法

在 small-channel transpose 的 `[C, N] -> [N, C]` 路径里，`TransDataTo5HD` 先把 UB 中按通道连续存放的 `[C, tileNA]` 数据转成 16-lane half block 中间布局：

```text
p0 block: c0(p0), c1(p0), ..., c(C-1)(p0), padding...
p1 block: c0(p1), c1(p1), ..., c(C-1)(p1), padding...
```

`Gather` 再从每个 block 中取前 `C` 个有效 lane，压紧成连续的 `[tileN, C]` 输出。因此 offset 表描述的是 **UB 中间布局里的 byte offset**，不是 GM 全局地址，也不是整张输入的全局映射表。

offset 表由 kernel 侧根据 `C` 和 `tileNA` 生成。

### 生成公式

```cpp
// k = p * C + c
offset[k] = (p * 16 + c) * sizeof(half);
```

例如 `C = 3` 时，offset 前几项为：

```text
0, 2, 4, 32, 34, 36, 64, 66, 68, ...
```

这张表只描述一个 tile 内 `vnchwconv` 后的局部布局。它的元素个数是 `tileNA * C`，不是 `N * C`。举例来说，在一个 `tileNA = 2144, C = 3` 的样例中，offset 表约 25 KB。

### kernel 侧向量生成示例

```cpp
__aicore__ inline void GenGatherOffset(uint32_t count) {
    auto offI = offsetBuf.Get<int32_t>();
    auto tmpI = scratchBuf.Get<int32_t>();
    auto pI = tmpI[count];
    auto idxF = scratchBuf.Get<float>();
    int32_t cI = static_cast<int32_t>(C);

    ArithProgression(offI, static_cast<int32_t>(0), static_cast<int32_t>(1), count);
    Cast(idxF, offI, RoundMode::CAST_NONE, count);
    Muls(idxF, idxF, invC, count);
    Cast(pI, idxF, RoundMode::CAST_FLOOR, count);
    Muls(tmpI, pI, cI, count);
    Sub(offI, offI, tmpI, count);  // c = k - p * C
    Muls(offI, offI, static_cast<int32_t>(sizeof(half)), count);
    Muls(pI, pI, static_cast<int32_t>(16 * sizeof(half)), count);
    Add(offI, offI, pI, count);
}
```

这只是一个可落地的 reciprocal 路线示例；如果目标架构支持更合适的整数除法、寄存器级索引生成，或已有稳定 helper，可以替换内部的 `p = floor(k / C)` 计算方式。

### 为什么有些实现会在 tiling 里放 `invC`

不要默认假设 `Div<int32_t>` 在所有编译环境都可用。举例来说，在一个 dav-2201 direct-invoke 样例中，`Div<int32_t>` 模板层可见，但底层落到只支持 half/float 的 `vdiv`，运行前就会编译失败；AICore 函数内 runtime `uint32_t -> float` cast 也可能被编译器禁止。这类场景可以在 host/tiling 阶段计算 `invC = 1.0f / C`，kernel 用 `Cast + Muls + CAST_FLOOR` 得到 `p = floor(k / C)`。

`invC` 是一个标量，不是 offset 表；它不会带来整表输入，也不会破坏 tiling 小字段原则。

### 设计要点

- offset 表按 **对齐后的 `tileNA`** 构建，而不是按 `tileN`
- 每个 16-half block 只前 `C` 个位置有效
- 这张表在 kernel 初始化阶段生成到 UB，后续 tile 复用
- 不要手写 `GetValue / SetValue` 逐元素填表；使用向量 API 组合

如果 `C` 变化，kernel 侧公式仍然成立，只需要 tiling 标量同步更新；不要把它硬编码成某一个具体通道数的常量表。

---

## 10. Kernel 侧执行骨架

```cpp
for (uint32_t t = startTile; t < endTile; ++t) {
    CopyIn(t);   // GM -> UB, 按通道连续搬运
    Compute(t);  // elementwise -> round -> half -> vnchwconv -> gather
    CopyOut(t);  // UB -> GM, 写回 [tileN, C]
}
```

关键点：

- `CopyIn` 不是逐像素 gather，而是按通道连续搬运 `[C, tileN]`
- `Compute` 用 `tileNA` 组织 UB；尾块依靠对齐和有效 count 控制
- `CopyOut` 按 `curN * C` 字节写回，非对齐场景优先 `DataCopyPad`

---

## 11. 转置类算子设计检查表

设计 transpose 类 kernel 时，至少检查下面这些项：

- 是否已经把问题统一建模为 `[C, N] -> [N, C]`
- 如需融合实现，当前问题是否命中本文已展开的实现分支
- `tileN` 是否按 32 对齐
- `tileNA / 16` 是否满足 `repeats <= 255`
- UB 预算是否使用了 `tileNA * (16 * C + 32)` 公式
- `totalTiles` 是否足够铺满核
- `blockDim` 是否受 `totalTiles` 限制
- gather offset 是否由 kernel 侧按 `tileNA * C` 向量化生成
- 是否为尾块保留了 `curN` 和 `tileNA` 的区分
- 是否把 transpose 和后处理融合在同一个 tile pipeline 中
