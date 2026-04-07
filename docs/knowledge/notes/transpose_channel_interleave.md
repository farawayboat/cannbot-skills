---
type: technique
platform: 910b-membase
topic: transpose, vnchwconv, channel interleave, NCHW to NHWC, small C
---

# 小通道数 NCHW→NHWC 转置技术方案（C≤16）

## 适用场景

输入 `[C, N]` 或 `[C, H, W]`，输出 `[N, C]` 或 `[H, W, C]`，其中 C 很小（典型 C=3/4）。
数据类型：uint8/int8/half/float。

典型用例：视频帧后处理 `rearrange(video, "c t h w -> t h w c")`。

## 方案选择

| 方案 | 适用条件 | 性能 | 标量操作 |
|------|---------|------|---------|
| **fp16 vnchwconv + Gather** | C≤16, 任意 dtype | 最优 | 无 |
| uint32 标量位打包 | C=3/4, uint8 | 次优 | 有(GetValue/SetValue) |
| Transpose(NCHW2NHWC) API | 任意 C | 差(C小时) | API 内部大量标量 |
| DataCopyPad(blockLen=C) | C<32 | 极差 | 无 |
| B8 vnchwconv 三步 pipeline | C≤16, uint8 | 理论最优 | 无(但实现复杂) |

## 推荐方案：fp16 vnchwconv + Gather

### 原理

1. 将数据 cast 到 half（如果不是 half）
2. vnchwconv(half) 将 NCHW 数据交织到 5HD 格式：每 16-half block 含 C 个有效通道 + (16-C) 个 padding
3. Gather(half) 按预计算 offset table 提取每 block 的 C 个有效值
4. 如需要再 cast 回目标类型

### 核心代码

```cpp
// Step 1: vnchwconv
LocalTensor<half> srcList[16];
LocalTensor<half> dstList[16];
for (int i = 0; i < 16; i++) {
    srcList[i] = halfIn[(i < C) ? (i * curNA) : 0];  // NCHW: 每通道 curNA 元素
    dstList[i] = vnOut[EPB16 * i];                     // 5HD: 16 blocks per repeat
}
uint16_t dstRS = (repeats == 1) ? 0 : EPB16;
uint16_t srcRS = (repeats == 1) ? 0 : 1;
TransDataTo5HDParams p(false, false, repeats, dstRS, srcRS);
TransDataTo5HD<half>(dstList, srcList, p);

// Step 2: Gather 提取有效通道
// offset[p*C+c] = (p * 16 + c) * sizeof(half) — 字节偏移
Gather(halfOut, vnOut, offsetTable, 0, curNA * C);

// Step 3: Cast half→目标类型
Cast(u8Out, halfOut, CAST_ROUND, curNA * C);
```

### Gather offset table

```cpp
// Host 预计算（一次性）
for (uint32_t p = 0; p < tileNA; p++)
    for (uint32_t c = 0; c < C; c++)
        offset[p * C + c] = (p * 16 + c) * sizeof(half);

// Kernel Init: DMA 搬入 UB
DataCopyPad(offsetBuf, gmOffset, copyParams, padParams);
```

**注意**：offset table 大小 = tileNA × C × 4 bytes（uint32），占 UB 较多。

### UB 预算

```
输入 buffer:  C × tileNA × sizeof(input_type)
half buffer:  C × tileNA × 2
vnchwconv:    tileNA × 16 × 2  (= tileNA × 32)
offset table: C × tileNA × 4
输出 buffer:  C × tileNA × sizeof(output_type)
```

对 float→uint8 融合（含双缓冲）：`tileNA × (16C + 32)` bytes。

### vnchwconv 参数要点

- repeats = tileNA / 16（fp16 每 block 16 个元素）
- repeats ≤ 255（硬件限制）→ tileNA ≤ 4080
- dstRepeatStride = EPB16 = 16（repeats > 1 时）
- srcRepeatStride = 1（repeats > 1 时）
- repeats == 1 时两个 stride 都必须设 0

## 踩坑记录

### P-T01: Transpose API 对小 C 极慢

Transpose(NCHW2NHWC) API 内部实现对 C=3 uint8 的 msprof：scalar=595us, vec=407us。
API 用软件标量循环处理小 C 场景，不是硬件优化路径。
直接用 vnchwconv + Gather 快 10× 以上。

### P-T02: DataCopyPad(blockLen=C) UB→GM 逐像素提取极慢

blockLen=3（uint8 C=3）: 每 block 42ns 固定开销。N=428544 → MTE3=545us。
原因：DMA 引擎 per-block setup 开销。不可优化。

### P-T03: Gather 不支持 uint8

Gather 只支持 uint16/uint32/half/float。对 uint8 数据需先 cast 到 half 再 Gather。

### P-T04: B8 vnchwconv 的 scatter 方向需要底层指令

AscendC 的 TransDataTo5HD 只做 gather（NCHW→5HD）。反向 scatter（5HD→NCHW）需要直接调用
`scatter_vnchwconv_b8` + `set_va_reg_sb` 底层指令。参数设错会卡死 NPU。

### P-T05: Cast fp32→half 的精度陷阱

fp32 值 97.4727 → half 97.5 → round → 98（应为 97）。
修复：Cast 到 half 前先做 fp32→int32→fp32 in-place round：
```cpp
auto int32L = fp32L.ReinterpretCast<int32_t>();  // 零 UB 开销
Cast(int32L, fp32L, CAST_ROUND, count);
Cast(fp32L, int32L, CAST_NONE, count);
// 现在 fp32L 是精确整数，cast half 无损
```

### P-T06: GM 写字节精确，UB 读写 32B 粒度

DataCopyPad UB→GM：GM 侧写 blockLen 字节（精确）。UB 侧源地址每 block 跳 32B（即使 blockLen<32）。
DataCopy UB→UB：srcStride/dstStride 单位是 32B datablock。
不要假设 UB 可以做 sub-32B stride。

### P-T07: TQue<VECOUT> 深度必须 ≥2

`TQue<VECOUT, 1>` 在多 tile 循环中死锁。原因：depth=1 时 AllocTensor 和 FreeTensor 在同一个 slot 上竞争。改为 depth=2 解决。

### P-T08: FetchEventID 不能跨 tile 复用

FetchEventID 是一次性的：Set+Wait 后 event ID 自动释放。跨 tile 的 SetFlag(tile t) → WaitFlag(tile t+1) 模式会导致 event 失效或死锁。
解决：用 TQue 自动管理同步，或用 FetchEventID per-call（每次调用申请新 event，仅限 within-tile Set+Wait）。

### P-T09: AllocEventID 在 .asc 直调模式不可靠

AllocEventID 分配的 persistent event 在多 tile 场景下精度出错（2 tiles 正确，200 tiles 错误）。
可能是 .asc 直调模式的限制。建议用 TQue 或 FetchEventID 替代。

### P-T10: MTE3_MTE2 同步是必须的

跨 tile fp32 buffer 复用：V(t) 读 fp32 → MTE2(t+1) 写 fp32。
需要确保 V(t) 完成后 MTE2(t+1) 才能写。MTE3_MTE2 event 间接保证这一点
（因为 V_MTE3 确保 V 在 MTE3 前完成，MTE3_MTE2 确保 MTE3 在下一 MTE2 前完成）。
去掉 MTE3_MTE2 → 大 N 时随机精度错误。

### P-T11: NPU 死锁进程会阻塞后续所有 kernel

scatter_vnchwconv_b8 参数错误等会导致 kernel 卡死。卡死的进程占住 NPU，后续所有 kernel（包括正确的）都无法执行。
排查：`npu-smi info` 查看占用进程，`kill -9` 清理后恢复。

## 性能数据参考（910B3, 40 cores）

### [3, 428544] fp32→uint8 融合算子

| 方案 | 耗时 | 瓶颈 |
|------|------|------|
| 标量逐字节(v7) | 532us | scalar 300us |
| uint32 位打包(v14) | 90us | scalar 67us |
| vnchwconv+Gather 单缓冲(v15) | 45us | 串行 MTE2→V→MTE3 |
| vnchwconv+Gather 双缓冲(v16c) | 32us | vec 12us |
| PyTorch 7 小算子 | 247us | launch 开销 + GM 重复读写 |

### [3, 754M] fp32→uint8

| 方案 | 耗时 | 加速比 |
|------|------|--------|
| AscendC v16c | 12.3ms | 11.7× |
| PyTorch | 145ms | 1× |
