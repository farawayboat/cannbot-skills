# group_matmul — StreamK Tiling

> **group_matmul 默认不启用 StreamK。**
>
> 原因有两层：
> 1. **M_i 不等导致核分配不均**：StreamK 把 K 轴切分给多核，要求各核处理的数据量相近。但 group_matmul 的 M_i 不等，各核分配到的工作量本就不均，再加上 K 切分会让调度的复杂度翻倍。
> 2. **group 维已提供并行度**：g 个 group 已经贡献了并行维度（g 通常在 4-64 之间，对 MoE 场景足够）。

---

## 1. 判定

```
return "group_matmul 不启用 StreamK，与 group 维核分配冲突"
```
