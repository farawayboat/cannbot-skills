---
name: Fusion Precision Guide
description: 融合算子的精度与数值稳定性指南：中间类型选择、累加顺序、掩码与规约、常见数值陷阱
type: knowledge_card
platform: common
patterns: [fusion, precision, numerical_stability]
tags: [precision, fp16, bf16, fp32, accumulation, reduce, softmax, rsqrt, cast]
---

# 融合算子精度指南

融合算子把多个计算步骤"压"进一个 kernel，中间结果留在寄存器/UB，**精度风险高于单步算子**。本卡片列出需要在 design 和 implementation 阶段就考虑的数值问题。

---

## 1. 中间类型选择

### 规则：计算链的"累加"必须用 fp32

即使输入/输出是 fp16 或 bf16，中间累加（Reduce、MatMul、Sum、Mean、Variance）**必须在 fp32 中完成**。

**坏例**（bf16 累加 → 精度大幅下降）：
```cpp
LocalTensor<bfloat16_t> input, sum;
ReduceSum(sum, input, workBuf, N);  // ❌ bf16 累加
```

**好例**（提升到 fp32 累加后再 cast 回 bf16）：
```cpp
LocalTensor<bfloat16_t> input, output;
LocalTensor<float> inputFp32, sumFp32;

Cast(inputFp32, input, RoundMode::CAST_NONE, N);
ReduceSum(sumFp32, inputFp32, workLocal, N);
Cast(output, sumFp32, RoundMode::CAST_RINT, 1);
```

### 常见需要提升到 FP32 的场景

| 计算 | 输入 | 中间必须 FP32 | 备注 |
|------|------|--------------|------|
| Softmax（reduce_sum 阶段） | FP16/BF16 | ✓ | exp 累加易溢出 |
| LayerNorm/RmsNorm（mean/var） | FP16/BF16 | ✓ | 方差计算精度敏感 |
| Attention 输出 reduce | FP16/BF16 | ✓ | 长序列累加 |
| Element-wise add/mul | FP16/BF16 | 可选 | 数量级相近时 bf16 足够 |
| Cast + simple ops | BF16 | 可选 | 若结果再 cast 可不升 |

---

## 2. 累加顺序：Kahan / 分治

当 reduce 轴很长（>1024），单线性累加会放大舍入误差：

```cpp
// 不推荐：单调递增累加
float sum = 0;
for (int i = 0; i < N; ++i) sum += x[i];
```

推荐使用硬件提供的 ReduceSum 指令（内部是二分归并），或显式分段：

```cpp
// 方案 1：使用 MicroAPI 的 WholeReduceSum（内部已分段）
WholeReduceSum(outVal, inVal, ...);

// 方案 2：分 chunk 归并
for (int chunk = 0; chunk < N; chunk += CHUNK_SIZE) {
    RegTensor<float> partial = ReduceSum(x[chunk : chunk + CHUNK_SIZE]);
    accum = Add(accum, partial);
}
```

---

## 2. Cast 的位置（融合中最容易出错）

### 原则：**只在必要处 cast，并且尽早提升精度**

**常见错误**：在链末 cast 到 bf16 保存，但中间某步已经溢出

```cpp
// ❌ 错误：scale 可能很大，fp16 中间会溢出
half x_h = ...;
half scaled = Muls(x_h, 1e4f);        // fp16 溢出！
half exp_val = Exp(scaled);           // NaN
half out = ...
```

**正确**：

```cpp
// ✅ 先 cast 到 fp32 再计算
half x_h = ...;
float x_f = Cast<float>(x_h);
float scaled = Muls(x_f, 1e4f);
float exp_val = Exp(scaled);
half out = Cast<half>(exp_val);       // 只在最后一步降回 fp16
```

### 融合链中的 cast 策略

| 场景 | 策略 |
|------|------|
| 输入 bf16/fp16，内部 > 3 步计算 | **全程 fp32**，最后 cast 回 |
| 输入 bf16/fp16，只有 1-2 步线性运算 | 可保持 bf16/fp16 |
| 含 `exp`、`log`、`rsqrt`、`div` | **必须 fp32** |
| 含 `ReduceSum` 且 N > 1024 | **必须 fp32**（累加误差） |
| Softmax / LayerNorm | **必须 fp32** 中间态 |

---

## 3. 累加顺序与精度

### 问题
融合算子如果改变了原始算子的累加顺序（例如手动展开 reduce 循环），fp16/bf16 下可能出现显著误差。

### 规则
- `ReduceSum` 必须使用 AscendC 提供的白名单 API，不要手写循环累加
- 对于归一化类算子（LayerNorm、RMSNorm），`sum` 和 `sum_sq` 必须用 fp32 累加，最后再 cast 回
- 小心 bf16 的 7-bit 尾数：1000 + 0.1 在 bf16 下可能直接吞掉 0.1

---

## 4. 中间结果的 ULP 容差

### 对比基准
融合前（pytorch eager）的结果本身就不是 ULP-0。融合后的结果应与「串行调用每个原始算子」的 golden 做对比：

| dtype | 典型容差（相对） |
|-------|---------------|
| FP32 | 1e-6 |
| FP16 | 1e-3 |
| BF16 | 1e-2（尾数只有 7 位） |

### 对比基准的选择

**❌ 错误**：用 pytorch 在 FP32 上算，然后 cast 到 FP16 比较 — 这只能算上限。

**✅ 正确**：在同 dtype 下，用 pytorch 分步调用每个 primitive，中间结果也保持原 dtype，得到 golden 后再和融合算子对比。

---

## 3. 检查清单（设计阶段用）

- [ ] 列出所有中间 tensor 及其 dtype
- [ ] 标出每个计算节点的"理论提升点"（如 reduce_sum/mean/softmax 之前）
- [ ] 检查 exp/log/div/sqrt/rsqrt 等非线性算子的输入是否已提升到 fp32
- [ ] 如有 Matmul + Accumulate：累加 dtype 至少是 fp32
- [ ] 若输入是 bf16，检查 mantissa 是否够（例如 QKV * scale 时 scale 不能太大导致溢出）
- [ ] 若涉及 normalization（div by variance），variance 一定要 fp32

---

## 4. 常见陷阱

### 4.1 rsqrt/sqrt 先于提升

```cpp
// ❌ 错：fp16 rsqrt 误差很大
LocalTensor<half> var = ...;
Rsqrt(inv_std, var);  // fp16 精度不足

// ✓ 对：先 cast 再 rsqrt
LocalTensor<float> var_f;
Cast(var_f, var);
Rsqrt(inv_std, var_f);
```

### 2. Sum of squares 直接用输入 dtype

```cpp
// ❌ 错：bf16 累加 N^2 项误差爆炸
LocalTensor<bfloat16> sq;
Mul(sq, x, x);
ReduceSum(sum, sq);

// ✓ 对：计算过程中用 fp32
LocalTensor<float> x_f, sq_f;
Cast(x_f, x);
Mul(sq_f, x_f, x_f);
ReduceSum(sum, sq_f);
```

### 3. Softmax 忘记减 max

```cpp
// ❌ 错：大值直接 exp 导致溢出
Exp(y, x);
ReduceSum(sum, y);
Div(out, y, sum);

// ✓ 对：先减 max 保证数值稳定
ReduceMax(mx, x);
Sub(x_sub, x, mx);  // broadcast
Exp(y, x_sub);
ReduceSum(sum, y);
Div(out, y, sum);
```

### 4. Accumulate 用 fp16

融合内部累加（比如 MHA 的 KV 累加）必须用 fp32：

```cpp
// ❌ 错误：bf16 累加精度丢失严重
LocalTensor<bfloat16_t> acc;

// ✓ 正确：fp32 累加，最后 cast 回 bf16
LocalTensor<float> acc_f;
...
Cast(acc_bf, acc_f);  // 只在最后 cast 一次
```

---

## 3. 与精度规范的对应

- 和 `ops/precision_standard.md` 里的误差指标对齐：
  - Absolute Error: ULP-based
  - Relative Error: 1e-3 (fp32) / 1e-2 (fp16) 典型
- 融合算子要求：融合后精度**不劣于**原始 sequential 实现
- 测试时 golden 生成必须用 **同样的** dtype 路径（不能用 numpy 的 fp64 作参考）

---

## 4. 调试建议

| 现象 | 可能原因 | 排查 |
|-----|---------|------|
| 小概率输出异常 | Rsqrt / Reciprocal 的 0 值 | 加 eps |
| 累加性算子误差大 | bf16 累加 | 改 fp32 |
| Softmax 出 NaN | 未做 max 减法 | 先 ReduceMax |
| LayerNorm 输出不对 | variance 计算顺序错 | 先求 E[x²]-E[x]² vs E[(x-E[x])²] |

---

## 5. 相关卡片

- `910b_membase_double_buffer_tque.md` — TQue 流水
- `950_regbase_fusion_patterns.md` — 950 融合模式
- `910b_membase_fusion_patterns.md` — 910b 融合模式
- `api/950_regbase_api_reference.md` — 各 cast/reduce API 的精度语义
