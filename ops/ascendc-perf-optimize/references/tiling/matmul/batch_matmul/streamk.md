# batch_matmul — StreamK Tiling

> **B ≥ 2 默认不启用 StreamK。**
>
> 原因：StreamK 要求 M×N 方向 tile 数很少（`mCnt×nCnt ≤ aicNum/2`），但 batch 维已经贡献了大量并行。在这种情况下，batch 维切分已经解决了"核闲置"的问题，不再需要通过切 K 来找并行度。强行开 StreamK 反而会引入跨核归约开销，得不偿失。
>
> 仅当 **B = 1** 退化时，走单 matmul StreamK（[a16w16](../a16w16/streamk.md) 或 [mxfp4](../mxfp4/streamk.md)）。

---

## 1. 判定

```
if B == 1:
    退化为单 matmul → 走对应 dtype 子路径的 StreamK 门禁判定
else:
    return "batch_matmul (B≥2) 不启用 StreamK，batch 维切分已提供足够并行度"
```
