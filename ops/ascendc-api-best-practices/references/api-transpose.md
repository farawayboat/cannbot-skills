# Transpose API 最佳实践

本文档聚焦 small-channel transpose 中常见的 API 组合、硬约束和反模式。

> **当前覆盖范围**：本文档当前仅覆盖**小通道 transpose**；大通道及通用 transpose 场景暂未包含，后续可按需要补充。

---

## 1. 核心计算链路

### 1.1 整体功能：把 `[C, N]` 重排成 `[N, C]`

`TransDataTo5HD + Gather` 这组 API 适合做 small-channel transpose。它完成的语义等价于：

```cpp
for (uint32_t p = 0; p < N; ++p) {
    for (uint32_t c = 0; c < C; ++c) {
        out[p * C + c] = in[c * N + p];
    }
}
```

实际向量路径分两步：

- `TransDataTo5HD`：把 UB 中按通道连续存放的 `[C, tileNA]` 数据，转成按 `p` 分组的 16-lane half block。每个 block 的前 `C` 个 lane 是有效通道，后面是 padding。
- `Gather`：从每个 16-lane block 里取出前 `C` 个有效 lane，压紧成连续的 `[tileN, C]` 输出布局。

所以这里 `Gather` 不是独立完成 transpose，而是配合 `TransDataTo5HD` 把 16-lane 中间布局压紧。

### 1.2 一个具体例子

为了看清数据流，先忽略对齐，只看 `C = 3, N = 4`：

```text
输入 [C, N]:
ch0: x0 x1 x2 x3
ch1: y0 y1 y2 y3
ch2: z0 z1 z2 z3
```

`TransDataTo5HD` 后可以理解成每个 `p` 形成一个 16-half block：

```text
p0 block: x0 y0 z0 pad pad ... pad
p1 block: x1 y1 z1 pad pad ... pad
p2 block: x2 y2 z2 pad pad ... pad
p3 block: x3 y3 z3 pad pad ... pad
```

`Gather` 的 offset 表从每个 block 中取前 3 个 half：

```text
0, 2, 4, 32, 34, 36, 64, 66, 68, ...
```

得到压紧后的输出：

```text
[x0 y0 z0] [x1 y1 z1] [x2 y2 z2] [x3 y3 z3]
```

实际实现中 `tileN` 会对齐成 `tileNA`，最后一个 tile 用 `curN * C` 控制有效输出长度。

### 1.3 `TransDataTo5HD` 生成 16-lane 中间布局

```cpp
constexpr uint32_t EPB16 = 16;
uint32_t repeats = tileNA / 16;

LocalTensor<half> srcList[16];
LocalTensor<half> dstList[16];
for (uint32_t i = 0; i < 16; ++i) {
    srcList[i] = halfLocal[(i < channelCount) ? (i * tileNA) : 0];
    dstList[i] = vnLocal[EPB16 * i];
}

uint16_t dstRS = (repeats == 1) ? 0 : EPB16;
uint16_t srcRS = (repeats == 1) ? 0 : 1;
TransDataTo5HDParams params(false, false, static_cast<uint8_t>(repeats), dstRS, srcRS);
TransDataTo5HD<half>(dstList, srcList, params);
```

`TransDataTo5HD` 的输出每个 16-half block 只前 `channelCount` 个位置有效；剩余位置是 padding。后续必须再用 `Gather` 取出有效值。

### 1.4 `Gather` 提取有效通道

```cpp
auto halfOut = halfLocal;
Gather(halfOut, vnLocal, offsetLocal, 0, validCount);
Cast(outLocal, halfOut, RoundMode::CAST_ROUND, validCount);
```

如果前面已经在 FP32 阶段完成了 in-place round，那么这里的 `Gather` / `Cast` 往往会按对齐后的 count 处理，最终 `half -> uint8` 也可以直接使用 `CAST_NONE`；有效输出范围仍然由当前 tile 的 `curN * channelCount` 决定。

推荐在 kernel 初始化阶段用向量 API 生成 tile-local byte offset 表。下面给一个采用 reciprocal 路线的示例：

```cpp
// k = p * channelCount + c
// offset[k] = (p * 16 + c) * sizeof(half)
__aicore__ inline void GenGatherOffset(uint32_t count) {
    auto offI = offsetBuf.Get<int32_t>();
    auto tmpI = vnBuf.Get<int32_t>();
    auto pI = tmpI[count];
    auto idxF = vnBuf.Get<float>();
    int32_t cI = static_cast<int32_t>(channelCount);

    ArithProgression(offI, static_cast<int32_t>(0), static_cast<int32_t>(1), count);
    Cast(idxF, offI, RoundMode::CAST_NONE, count);
    Muls(idxF, idxF, invChannelCount, count);
    Cast(pI, idxF, RoundMode::CAST_FLOOR, count);
    Muls(tmpI, pI, cI, count);
    Sub(offI, offI, tmpI, count);  // c
    Muls(offI, offI, static_cast<int32_t>(sizeof(half)), count);
    Muls(pI, pI, static_cast<int32_t>(16 * sizeof(half)), count);
    Add(offI, offI, pI, count);
}
```

`count = tileNA * channelCount`。这张表只描述当前 tile 的 `vnchwconv` 局部布局，所以大小是 `tileNA * channelCount * sizeof(uint32_t)`，不是 `N * channelCount * sizeof(uint32_t)`。举例来说，某个 `channelCount=3, tileNA=2144` 的样例里 offset 表约 25 KB，可在每个 core 的 `Init` 中生成一次，后续多个 tile 复用。

不要默认假设 `Div<int32_t>` 在所有编译环境都可用。举例来说，在一个 dav-2201 direct-invoke 样例中，它会在底层落到只支持 half/float 的 `vdiv`，导致编译失败。遇到这种情况时，可以在 tiling 中传一个 `invChannelCount` 标量，kernel 用 `Cast + Muls + CAST_FLOOR` 走向量路径。这个标量只用于恢复 `p = floor(k / channelCount)`，offset 表仍由 kernel 侧生成。

scratch 的复用取决于 UB 规划。举例来说，当 `channelCount` 较小且 scratch 容量足够时，可以临时复用 `vnBuf` 作为 `tmpI / pI / idxF`；当 `channelCount` 更大或 `vnBuf` 容量不足时，需要分块生成 offset，或单独预留 scratch UB。不要让 scratch 和后续 `vnchwconv` 输出互相覆盖。

---

## 2. API 级硬约束

### 2.1 `Gather` 不直接处理 `uint8`

推荐路线是：

```text
FP32 -> half -> TransDataTo5HD -> Gather(half) -> uint8
```

不要尝试直接在 `uint8` 上做 gather 抽取。

### 2.2 `repeats == 1` 时 stride 必须置 0

```cpp
uint16_t dstRS = (repeats == 1) ? 0 : 16;
uint16_t srcRS = (repeats == 1) ? 0 : 1;
```

这是小 tile 场景的硬约束，不能省。

### 2.3 `VECOUT` depth 必须 >= 2

即便 `Compute` 逻辑看起来是“算完立刻写”，也不要把 `VECOUT` 队列缩成 1。多 tile 下 CopyOut 与后续 Compute 交错时，单槽位容易卡死流水。

### 2.4 非对齐写回优先 `DataCopyPad`

输出是 `curN * channelCount` 字节。只要不是严格 32 字节对齐，就优先：

```cpp
DataCopyPad(yGm[gmOffset], outLocal, copyParams);
```

不要为了少写一个 `Pad` 路径，引入额外的尾块分支复杂度。

### 2.5 offset 表由 kernel 侧生成

small-channel transpose 的 gather offset 是规则表：

```text
offset[p * C + c] = (p * 16 + c) * sizeof(half)
```

它由 kernel 基于 `C` 和 `tileNA` 生成。tiling 保留 shape、调度参数，以及必要的少量标量，例如 `invC`。

同时不要在算子代码里手写 `GetValue / SetValue` 逐元素填 offset 表；优先使用 `ArithProgression / Cast / Muls / Sub / Add` 这类向量 API 组合。

---

## 3. 反例与反模式

| 反模式 | 问题 | 建议替代 |
|------|------|---------|
| `GetValue / SetValue` 逐元素搬运 | 标量 UB 读写，吞吐极差 | `DataCopy / DataCopyPad + vector route` |
| 逐像素 `DataCopyPad(blockLen=channelCount)` | DMA setup 成本远大于有效负载 | 按通道整段搬运，再做 `vnchwconv + Gather` |
| 默认套用通用 transpose API | 小通道场景下内部开销可能远大于实际计算 | 走专门的小通道路径 |
| 直接 `float -> half -> uint8` | 容易出现量化 off-by-1 | 先 in-place round，再转 half |
| 跨 tile 自己管理一次性 event | 容易把流水写成一次性同步死锁 | 用 `TQue` 的 `EnQue/DeQue` 管理 |
