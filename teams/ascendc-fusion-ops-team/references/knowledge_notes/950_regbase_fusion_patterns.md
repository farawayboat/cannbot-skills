---
name: 950_regbase_fusion_patterns
description: Ascend950 regbase (arch35) 下融合算子的常见实现模式和 __VEC_SCOPE__ 内 MicroAPI 组合
type: knowledge_card
platform: 950-regbase
verified: true
patterns: [fusion, microapi_chain, regbase]
---

# 950 regbase 融合算子模式

## 适用条件

- 平台：ascend950 (arch35)
- 编程范式：regbase + `__VEC_SCOPE__` + MicroAPI
- 场景：多个 vector 计算步骤组合到一个 VF 内完成，避免中间结果回 UB

## 核心原则

**regbase 的最大优势是寄存器级融合**：`__VEC_SCOPE__` 作用域内的所有 MicroAPI 共享 RegTensor，中间结果留在向量寄存器里，无需读写 UB。

一个 `__VEC_SCOPE__` 内部应尽量放下完整的 fusion chain，每次进出 scope 都有开销。

## 架构图

```
[UB buffer]
    │ LoadData / DataCopy
    ▼
┌──────── __VEC_SCOPE__ ─────────┐
│                                │
│  RegTensor<T> r0, r1, r2, …    │
│                                │
│  r0 = MicroAPI::Mul(a, b);     │  ← MicroAPI 1
│  r1 = MicroAPI::Add(r0, c);    │  ← MicroAPI 2（复用 r0）
│  r2 = MicroAPI::Exp(r1);       │  ← MicroAPI 3
│  … （所有中间结果在寄存器里）     │
│  DataCopy(ub_out, r2);           # 唯一一次写回
└──────────────────────────────┘
    │
    └──→ DataCopy → GM
```

## 常见融合模式

### 模式 A：Elementwise Chain（a * b + c → activate）

```cpp
__aicore__ inline void Compute() {
    LocalTensor<T> a = inQueueA.DeQue<T>();
    LocalTensor<T> b = inQueueB.DeQue<T>();
    LocalTensor<T> c = inQueueC.DeQue<T>();
    LocalTensor<T> out = outQueue.AllocTensor<T>();

    __VEC_SCOPE__ {
        RegTensor<T> ra = LoadUB<T>(a);
        RegTensor<T> rb = LoadUB<T>(b);
        RegTensor<T> rc = LoadUB<T>(c);

        auto tmp1 = Mul(ra, rb);           // a * b
        auto tmp2 = Add(tmp1, rc);         // + c
        auto tmp3 = Relu(tmp2);            // activate

        StoreUB(out, tmp3);                // 唯一写 UB
    }

    outQueue.EnQue(out);
    inQueueA.FreeTensor(a);
    inQueueB.FreeTensor(b);
    inQueueC.FreeTensor(c);
}
```

**收益**：a*b、+c、relu 三个运算在一个 `__VEC_SCOPE__` 内，中间结果全在寄存器，比传统 3 次 UB 读写快 2-3×。

### 模式 2：Reduction + Post-processing（RmsNorm）

`x` → `x²` → sum → `1/sqrt(mean+eps)` → `x * scale`

```cpp
__VEC_SCOPE__ {
    auto rx = LoadUB<float>(xLocal);
    auto rx2 = MulOp(rx, rx);              // x²
    auto sum = ReduceSumOp(rx2);           // 归约（跨 reg）
    auto mean = MulScalar(sum, 1.0f/N);
    auto rsqrt = RsqrtOp(AddScalar(mean, eps));
    auto result = MulOp(rx, rsqrt);
    StoreUB(outLocal, result);
}
```

**关键**：`ReduceSum` 在 regbase 中是 VF 级操作，会阻塞后续 VF，但在 `__VEC_SCOPE__` 内不会落回 UB。

### 模式 3：Softmax 链（max → exp → sum → div）

```cpp
__VEC_SCOPE__ {
    auto rx = LoadUB<float>(xLocal);
    auto rmax = ReduceMaxOp(rx);
    auto rshift = SubOp(rx, rmax);         // x - max (数值稳定)
    auto rexp = ExpOp(rshift);
    auto rsum = ReduceSumOp(rexp);
    auto rinv = ReciprocalOp(rsum);
    auto rout = MulOp(rexp, rinv);
    StoreUB(outLocal, rout);
}
```

### 4. 跨 Block 边界的长算子

如果单个算子输入超过一个 block 大小：
- 使用 tail-split：主循环处理完整 block，尾部单独处理
- `TilingData` 中记录每个 block 处理的 row/col 范围

## 寄存器分配策略

regbase 的 VF 寄存器数量有限（通常 16 个 VF），融合的 MicroAPI 不能超过此数：

| 算子 | VF 占用 |
|------|---------|
| Elementwise (Add/Sub/Mul/Div) | 1 输入 + 1 输出 |
| Cast | 1 输入 + 1 输出 |
| Exp/Log/Sqrt | 1 输入 + 1 输出 + 1 中间 |
| Reduce | 1 输入 + 1 输出 + N 中间（折半归约） |

**规则**：单个 `__VEC_SCOPE__` 内的 VF 总数不应超过 12，留 4 个给临时变量和 mask。

## 陷阱

1. **不要在 `__VEC_SCOPE__` 里做分支**：VF 指令不支持 if/else，用 Mask + Select 代替。
2. **GlobalTensor 访问不能放在 `__VEC_SCOPE__` 内部**：DataCopy 要在 scope 之前/之后。
3. **MaskMode 必须一致**：`__VEC_SCOPE__` 内部所有 VF 的 mask 必须同步更新。
4. **寄存器复用**：RegTensor 是栈对象，scope 结束即释放。不要试图在 scope 外使用。

## 相关卡片

- `950_regbase_api_reference.md` — MicroAPI 完整签名
- `950_regbase_api_whitelist.md` — 可用 API 清单
- `910b_membase_fusion_patterns.md` — 对比 910b 的融合方式
