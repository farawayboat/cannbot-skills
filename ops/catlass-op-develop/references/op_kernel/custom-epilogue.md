# 自定义 Tile Epilogue 实现骨架

**前置**：[catlass-op-design 的 custom-epilogue.md](../../../catlass-op-design/references/custom-epilogue.md)（设计阶段已确认无现成 Tile 并写出契约）。

**侧重点**：在设计契约的基础上，落盘自定义 Tile 头文件，并在 catlass 拼装中 `using` 进 `BlockEpilogue` / `MatmulEpilogue`。**算子 op_kernel 必须用 Device 调用**，禁止写 `DeviceGemm` 适配器（见 [kernel-rules.md](./kernel-rules.md)）。

> 头文件**具体放在哪**由主线工程模板决定（如 `op_kernel/custom_epilogue/`）。本 skill 不规定具体路径。

---

## 1. 自定义 Tile 骨架（固定写法）

```cpp
#pragma once
#include "catlass/catlass.hpp"

namespace Catlass::Epilogue::Tile {

template <class ArchTag_, class ComputeType_, uint32_t COMPUTE_LENGTH_>
struct TileMyCustom {
    using ArchTag        = ArchTag_;
    using ElementCompute = typename ComputeType_::Element;
    static constexpr uint32_t COMPUTE_LENGTH = COMPUTE_LENGTH_;

    CATLASS_DEVICE void operator()(
        AscendC::LocalTensor<ElementCompute> const &ubOut,
        AscendC::LocalTensor<ElementCompute> const &ubIn0,
        AscendC::LocalTensor<ElementCompute> const &ubIn1)
    {
        // 仅用 AscendC 向量 API：Add / Mul / Muls / Div / Exp / ...
        // 与 COMPUTE_LENGTH 对齐
    }
};

} // namespace Catlass::Epilogue::Tile
```

- **NoSource** policy 的 Tile 若签名不同，对照 catlass 同 policy 的现有 Tile（如 `epilogue/tile/tile_elemwise_*.hpp`）。
- 头文件 guard + `namespace Catlass::Epilogue::Tile { ... }` 与 catlass 习惯保持一致。
- `operator()` 内**仅用** AscendC 向量 API，不调 host 类工具。

---

## 2. 在 catlass 拼装中引用

```cpp
#include "/* 主线决定的自定义 Tile 头路径 */"

using TileElemWiseEpilogue = Catlass::Epilogue::Tile::TileMyCustom<
    ArchTag, ComputeType, /*COMPUTE_LENGTH=*/computeLength>;

using BlockEpilogue = Catlass::Epilogue::Block::BlockEpilogue<
    EpilogueDispatchPolicy, CType, DType, TileCopy, TileElemWiseEpilogue>;
```

`using` 与设计文档中的契约（DispatchPolicy 类别、computeLength、组装顺序）一一对应。

---

## 3. op_kernel 入口分支

入口分支按 [kernel-rules.md](./kernel-rules.md) 的 Δ2 / Δ4 写法实例化 `Kernel` + `Kernel::Params`，调用 `Kernel{}(params)`。

---

## 4. 检查清单

- [ ] 自定义头文件的 `template <ArchTag_, ComputeType_, COMPUTE_LENGTH_>` 与 `operator()` 签名与设计契约一致
- [ ] `operator()` 内仅用 AscendC 向量 API
- [ ] 未修改 catlass 上游源码
- [ ] catlass 拼装类中 `using TileXxx = TileMyCustom<...>;` 并组装进 `BlockEpilogue` / `MatmulEpilogue`
- [ ] op_kernel 未使用 `DeviceGemm` 适配器
