# 算子 Tiling 理论建模

> 按算子 pattern 路由到对应的 Tiling 建模参考目录。每个 pattern 有独立的建模文件夹，包含该族算子的 Tiling 理论模型、参数推导和门禁决策逻辑。
>
> 输出统一格式的理想 tiling data（多核切分、UB 切分、Buffer 规划、分支覆盖）。

---

## Pattern 路由表

| 算子类别 | 典型算子 | 建模目录 |
|---------|---------|---------|
| MatMul 矩阵乘类 | MatMul, BatchMatMul, MatMul_MXFP4, MatMul_A16W16, MatMul_AllReduce | [matmul/](matmul/) |
| Reduction 归约类 | ReduceSum, Softmax, LayerNorm, ArgMax | [reduction/](reduction/) |
| Elementwise 逐元素类 | Sin, Cos, Abs, Exp | [elewise/](elewise/) |
| Broadcast 广播类 | Add, Mul, Sub | [broadcast/](broadcast/) |
| Conversion 数据转换类 | Transpose, Concat, Split | [conversion/](conversion/) |
| Convolution 卷积类 | Conv2D, DepthwiseConv | [convolution/](convolution/) |
| NN 神经网络类 | FlashAttention, GroupNorm | [nn/](nn/) |

## 路由流程

```
给定：算子名 + Shape + dtype

Step 0 — 算子分类：
  ├─ MatMul 族 → matmul/analysis.md（五层渐进决策树入口）
  ├─ Reduction 族 → reduction/
  ├─ Elementwise 族 → elewise/
  ├─ Broadcast 族 → broadcast/
  ├─ Conversion 族 → conversion/
  ├─ Convolution 族 → convolution/
  ├─ NN 族 → nn/
  └─ 未匹配 → 返回「该算子 pattern 暂未收录，请提供更多信息」
```

## 理想 Tiling Data 输出格式

```yaml
tiling_data:
  multicore:
    split_dim: "M,N"
    single_core_m: 128
    single_core_n: 256
    core_num: 8
  ub_split:
    base_m: 64
    base_n: 128
    base_k: 32
    need_chunk: false
    chunk_formula: ""
  buffers:
    - name: L1_A
      size_formula: "baseM * baseK * sizeof(AType) * depthA1"
    - name: UB_in
      size_formula: "baseM * baseN * sizeof(dtype)"
  branches:
    - dim: dtype
      conditions: ["fp16", "bf16", "fp32"]
    - dim: shape_size
      conditions: ["large", "small"]
```

> 详细 Tiling 设计方法见 `ascendc-tiling-design` skill。
