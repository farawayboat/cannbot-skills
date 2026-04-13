# EleWise 类算子场景路由

> 本文档用于**场景判定**和**策略选择**。确定场景后，按链接进入对应详细文档。

---

## 场景判定流程

EleWise（Elementwise）：输入输出 Shape 相同，逐元素独立计算，无跨元素依赖。不区分一元/二元，Sin、Cos、Abs、Add、Mul 等均可。

```
给定: N 个输入 shape + M 个输出 shape

Step 1 — Shape 判定:
  所有输入输出 shape 完全相同？
    ├─ YES → EleWise，展平为 dim0，1D 线性处理 → 进入 Step 2
    └─ NO  → Broadcast → [../broadcast/patterns.md]

Step 2 — dtype × 运算 判定（决定 Compute 路径）:
  运算为加/减/乘累加/归一化类 AND dtype ∈ {FP16, BF16} AND spec 未声明"输入同量级"？
    ├─ YES → 升精度分支：Cast→FP32 计算→Cast，需额外临时 Buffer
    └─ NO  → 原 dtype 直接计算分支
  两分支的 tiling/buffer 细节见 [tiling.md](tiling.md)
```

**Step 2 策略出处**：半精度"大数吃小数"默认规则详见 [api-arithmetic.md §场景3](../../../ascendc-api-best-practices/references/api-arithmetic.md#场景3半精度加法精度优化)。tiling-design 负责落地（bufferNum、ubFormer、伪代码），api-best-practices 负责策略权威。

---

## 通用规则

- **多核对齐**：元素数对齐到 512 的倍数（ELEM_ALIGN_FACTOR），每个核至少 4KB 数据
- **UB 对齐**：按 256B 对齐，确保 Vector 指令效率
- **区分首/尾 block**：尾 block 数据量可能小于首 block，循环次数和 tail 大小不同

常量定义和计算公式详见 [tiling.md](tiling.md)。

---

## 跨场景参考

| 主题 | 文档 |
|------|------|
| EleWise Tiling 详细计算（常量、公式、模板、dtype 分支） | [tiling.md](tiling.md) |
| 半精度升精度策略原文 | [api-arithmetic.md §场景3](../../../ascendc-api-best-practices/references/api-arithmetic.md#场景3半精度加法精度优化) |
| Broadcast 场景路由（输入 Shape 不同时） | [../broadcast/patterns.md](../broadcast/patterns.md) |
