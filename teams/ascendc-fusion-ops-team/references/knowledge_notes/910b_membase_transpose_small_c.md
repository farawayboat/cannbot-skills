---
type: knowledge_card
platform: 910b-membase
verified: true
patterns: [transpose]
tags: [transpose, vnchwconv, NCHW2NHWC, Gather, small_channel, channel_interleave]
related_apis: [Cast, DataCopyPad]
note_id: kc_transpose_small_c_910b
aliases: [kc_transpose_small_c_910b]
---

# 小通道 NCHW→NHWC 转置（C≤16）

## 适用条件

- 通道数 C ≤ 16
- 输入 NCHW `[C, ...]`，输出 NHWC `[..., C]`
- 数据类型任意（通过 half 中转）

## 核心思路

fp16 vnchwconv 将 C 通道交织到 16-element block（C 有效 + 16-C padding），Gather 提取有效通道。全向量化，零标量。

## 方案对比（C=3, uint8, N=428K, 910B3）

| 方案 | 耗时 | 问题 |
|------|------|------|
| **vnchwconv + Gather** | **32us** | 最优 |
| uint32 标量位打包 | 90us | 有 GetValue/SetValue |
| DataCopyPad(blockLen=C) | 652us | 每 block 42ns DMA 开销 |
| Transpose(NCHW2NHWC) API | 743us | 内部标量循环 |

## 代码模板

### Step 1: vnchwconv

```cpp
constexpr uint32_t EPB16 = 16;
uint32_t repeats = curNA / 16;

LocalTensor<half> srcList[16], dstList[16];
for (int i = 0; i < 16; i++) {
    srcList[i] = halfIn[(i < C) ? (i * curNA) : 0];
    dstList[i] = vnBuf[EPB16 * i];
}
uint16_t dstRS = (repeats == 1) ? 0 : EPB16;
uint16_t srcRS = (repeats == 1) ? 0 : 1;
TransDataTo5HDParams p(false, false, (uint8_t)repeats, dstRS, srcRS);
TransDataTo5HD<half>(dstList, srcList, p);
```

### Step 2: Gather

```cpp
// offset table (host 预计算): offset[p*C+c] = (p*16+c) * sizeof(half)
Gather(halfOut, vnBuf, offsetTable, 0, curNA * C);
```

### Gather offset table 构造

```cpp
// Host 端
for (uint32_t p = 0; p < tileNA; p++)
    for (uint32_t c = 0; c < C; c++)
        offset[p * C + c] = (p * 16 + c) * sizeof(half);
// Kernel Init: DataCopyPad(offsetBuf, gmOffset, ...) 搬入 UB
```

## vnchwconv 参数

- `repeats = tileNA / 16`，≤ 255 → `tileNA ≤ 4080`
- `dstRS = EPB16`（repeats > 1），`= 0`（repeats == 1）
- `srcRS = 1`（repeats > 1），`= 0`（repeats == 1）
- **repeats == 1 时 stride 必须设 0**

## UB 预算

```
halfIn:  C × tileNA × 2
vnBuf:   tileNA × 16 × 2 (= tileNA × 32)
offset:  C × tileNA × 4
halfOut: C × tileNA × 2 (可复用 halfIn)
```

## 已知陷阱

1. **Gather 不支持 uint8** — 必须 Cast 到 half 再 Gather
2. **Cast fp32→half 精度丢失** — 非整数值被 half 舍入（97.47→97.5→98）。修复：Cast 前做 in-place round：`Cast(int32,fp32,ROUND) → Cast(fp32,int32,NONE)` via `ReinterpretCast<int32_t>()`
3. **UB 读写 32B 粒度** — DataCopyPad UB→GM blockLen<32 时源跳 32B
4. **Transpose API 对小 C 极慢** — 内部标量 600us+，不要用
5. **DataCopyPad(blockLen=C) 极慢** — 每 block 42ns，不要用于逐像素提取

## Related

- [[api_Cast]] — related_apis references Cast
- [[api_DataCopyPad]] — related_apis references DataCopyPad
