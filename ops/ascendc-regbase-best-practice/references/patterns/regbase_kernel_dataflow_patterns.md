---
title: RegBase Kernel 数据流模式
purpose: 展示 RegBase kernel 如何从 GM/UB pipeline 进入 VF/寄存器计算，再回到 UB/GM。
read_when:
  - 需要设计 `CopyIn -> Compute -> CopyOut`。
  - 不清楚 UB address 与 `RegTensor` 的关系。
not_for:
  - 单独选择 Host tiling key。
keywords:
  - 数据流
  - CopyIn
  - Compute
  - CopyOut
  - RegTensor
next_reads:
  - regbase_buffer_partitioning.md
  - ../api/regbase_api_reference.md
  - ../api/datacopy_best_practices.md
depth: foundation
topic_type: pattern
---

# RegBase Kernel 数据流模式

RegBase 数据流的核心是两级 pipeline：外层 GM/UB tile pipeline，内层 UB/寄存器 VF pipeline。

## 1. 外层：GM / UB

```text
GM input
  -> CopyIn
UB input tile
  -> Compute
UB output tile
  -> CopyOut
GM output
```

外层负责数据所有权和 tile 生命周期，不负责具体数学。

## 2. 内层：UB / 寄存器

```text
UB address
  -> AscendC::Reg::Load* + LoadDist
RegTensor input
  -> AscendC::Reg::* 或 AscendC::MicroAPI::*
RegTensor output
  -> AscendC::Reg::Store* + StoreDist
UB address
```

内层必须进入 `__VEC_SCOPE__` 或 `__simd_vf__`，用 `MaskReg` 控制有效通道。这里的 load/store 是 UB address 与 `RegTensor` 之间的 VF 侧搬运；GM/UB 之间的 `DataCopy` 属于外层。

## 3. `Compute` 的职责

`Compute` 是桥接层：

- 从 UB buffer 取得当前 tile address。
- 计算 VF loop count 和 tail mask。
- 调用 `__simd_vf__` 或在 `__VEC_SCOPE__` 中运行 VF body。
- 确保寄存器结果 store 回正确 UB address。

## 4. 典型伪代码

```cpp
__aicore__ inline void Compute(uint32_t count) {
    auto inLocal = queIn_.DeQue<T>();
    auto outLocal = queOut_.AllocTensor<T>();
    auto inAddr = inLocal.GetPhyAddr();
    auto outAddr = outLocal.GetPhyAddr();

    __VEC_SCOPE__ {
        RegTensor<float> vin, vout;
        MaskReg mask = UpdateMask<float>(count);
        LoadAlign<float, LoadDist::DIST_NORM>(vin, inAddr);
        // 在这里运行 RegBase 数学链
        StoreAlign<float, StoreDist::DIST_NORM_B32>(outAddr, vout, mask);
    }

    queOut_.EnQue(outLocal);
    queIn_.FreeTensor(inLocal);
}
```

## 5. 审查重点

- `CopyIn`、`Compute`、`CopyOut` 的 ownership 是否清晰。
- VF body 是否只处理 UB/寄存器，不直接处理 GM。
- tail mask 是否同时覆盖 load、compute、store。
- `RegTensor` 生命周期是否局限在 VF 内。

## 相关文档

- [[regbase_buffer_partitioning]]
- [[../api/regbase_api_reference]]
- [[../api/datacopy_best_practices]]
