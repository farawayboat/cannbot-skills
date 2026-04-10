---
type: knowledge_card
platform: 910b-membase
verified: true
patterns: [fusion, elementwise_chain, norm_fusion, matmul_epilogue]
tags: [fusion, TQue, TBuf, CopyIn-Compute-CopyOut, buffer_reuse, pipeline]
aliases: [kc_910b_fusion_patterns]
---

# ascend910b (membase) 融合算子常见模式

## 适用条件

- `kernel_mode = membase`，ascend910b
- 要在单个 kernel 内融合 ≥2 个运算（Elementwise 链、Norm+Residual、Matmul+Bias+Act 等）
- 目标是减少 DDR <-> UB 往返，获得 memory-bound 收益

## 核心原则

### 1. 所有中间结果留在 UB，不回写 GM

融合最大的收益是去掉中间 DDR 读写。所有子算子之间的数据通过 **TQue / TBuf** 在 UB 中传递：

```
  GM (input)  ──DataCopyPad──> TQue(VECIN)   # 只搬一次
                                    │
                                    ▼
                                 Compute1  (eltwise)
                                    │
                                    ▼
                                 Compute2  (reduce / activation)
                                    │
                                    ▼
  GM (output) ←───DataCopyPad───  TQue (VECOUT)   # 只写一次
```

### 2. TBuf 用于"中间临时" vs TQue 用于"流水队列"

| 对象 | 用途 | 特点 |
|------|------|------|
| `TQueBind<TPosition::VECIN/VECOUT, BUFFER_NUM>` | 跨 MTE/V 阶段的数据流水 | 与 MTE2/MTE3 同步，支持 double buffer |
| `TBuf<TPosition::VECCALC>` | 计算中间结果、临时变量 | 无 pipeline 语义，手动管理生命周期 |

**融合算子典型做法**：输入/输出用 TQue（MTE 和 VEC 并行），中间结果用 TBuf 省 GM 回环。

### 3. Buffer 复用（降低 UB 占用）

多个计算步骤可以 **复用同一块 TBuf**：
```cpp
TBuf<TPosition::VECCALC> tmpBuf;
pipe.InitBuffer(tmpBuf, bufferSize);

LocalTensor<float> inter1 = tmpBuf.Get<float>();
Compute1(inter1, input);

// 复用同一块 buffer 做 inter2
LocalTensor<float> inter2 = tmpBuf.Get<float>();
Compute2(output, inter2);
```

前提：Compute1 的结果已被 Compute2 完全消费，且无 PipeBarrier 依赖冲突。

## 常见融合模式

### 模式 1：Elementwise 链

`y = act(x + bias) * scale` 等，所有 op 共享同一个 VECIN → VECOUT 流水。

- 一次 CopyIn → 多次 Compute（就地）→ 一次 CopyOut
- 中间结果复用同一个 LocalTensor，无需分配多个 TBuf

### 模式 2：Reduce + Elementwise（LayerNorm / RmsNorm）

`mean/var → normalize → scale + shift`

- 需要 broadcast 中间结果（mean、std）到整行
- Buffer 分配：input、sum_buf、scale_buf、output
- 注意 DataCopyPad 处理非对齐 C 维

### 模式 3：MatMul + Bias + Activation（MatMul epilogue）

- MatMul 的输出直接进入 VECIN 流水，不回 GM
- 使用 `SetAtomicAdd` 实现在线 accumulation 时，bias 加法要放在所有 K tile 完成后

### 模式 4：Attention QK Softmax

- 流水 5 步：QK^T → scale → mask → softmax → V
- 需要 row-wise max/sum reduce，注意 UB 容量
- Softmax 推荐用 safe-softmax（减 max）避免溢出

## 反模式（禁止）

1. **中间结果写回 GM 再读回**：融合的意义就是避免这一点
2. **过早 FreeTensor**：buffer 在整个融合链中都需要，不要在中间 Free
3. **TQue 容量 < 2**：无法 double buffer，性能损失大
4. **UB 总用量 > 192KB**：会溢出，必须先分析 tiling

## Tiling 策略

融合算子的 tiling 要同时满足所有参与算子的约束：
- 最严格的 buffer 需求 = 各算子需求之 max
- 最小 block = 最大算子的对齐要求
- 留出 double buffer 的 2× 空间
