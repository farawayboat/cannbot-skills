---
name: catlass-op-develop
description: 根据 catlass 设计选型，生成 op_kernel 内 catlass 模板拼装代码——`using BlockMmad / BlockEpilogue / BlockScheduler / Kernel` 的实例化、`Kernel::Params` 构造、Device 调用、自定义 Tile Epilogue 头文件落盘、MatmulEpilogue / QuantMatmul 的特殊处理。本 skill **只产出 catlass kernel 计算代码**，工程层（目录脚手架、OpDef、Tiling 注册、CMake 配置、构建、UT/ST、aclnn example）由 cannbot 主线负责。
---

# Catlass Kernel 代码生成

> **职责边界**：本 skill 仅决定 op_kernel 内 catlass 模板**怎么写**，不规定 op_kernel 文件名、`arch22/arch35/` 目录划分、TilingData / TilingKey 装配语法、`REGISTER_TILING_DEFAULT` / `GET_TILING_DATA_WITH_STRUCT` 调用形式、CMake 写法、构建命令、aclnn 示例——这些由 cannbot 主线（`ascendc-registry-invoke-template` / `ascendc-tiling-design` / `ascendc-ops-developer`）规定。

## 输入

由调用方（通常是 `catlass-op-developer`）准备：

1. **设计输入**（来自 `catlass-op-design`）：组件选型表、参考 example、需要分支实例化的条件与合法组合、Workspace 量级来源、自定义 Tile 契约（如有）。
2. **工程输入**（来自主线）：op_kernel 文件树位置、TilingData POD struct 已落盘可被 include、TilingKey 模板参数已在主线规定的位置声明、Workspace 取址方式（默认 `AscendC::GetUserWorkspace`）。

## 必读参考

| 文件 | 用途 |
|------|------|
| [op_kernel/kernel-rules.md](references/op_kernel/kernel-rules.md) | catlass kernel 拼装规则：Device 调用、`Kernel::Params` 构造、MatmulEpilogue 独立 X/D、QuantMatmul AIC/AIV 协同 |
| [op_kernel/custom-epilogue.md](references/op_kernel/custom-epilogue.md) | 自定义 Tile Epilogue 实现骨架 |
| [example/example-rules.md](references/example/example-rules.md) | catlass kernel 对测试 shape 的运行期约束（避免 AIV UB 越界） |

> 工程脚手架与 CMake 写法由主线 `ascendc-registry-invoke-template` 负责，本 skill 不再重复。catlass 头路径与 `-DCATLASS_ARCH=` 等编译选项由主线为 catlass 算子预留 hook，本 skill 仅说明它们存在的必要性（详见 [kernel-rules.md](references/op_kernel/kernel-rules.md) 末尾"编译宿主要求"）。

---

## 核心工作流

```
读设计输入 → 选 Kernel 实例化路径 → 写 catlass 拼装类
    → 在 op_kernel 入口分支内构造 Kernel::Params 并 Kernel{}(params)
    → （如有）落盘自定义 Tile 头文件
```

---

## Step 1：catlass 模板拼装

按设计选型表实例化（建议把 `using` 集中在一个 catlass 拼装头文件中，文件名由调用方决定）：

```cpp
// catlass 拼装头（位置由主线决定）
namespace NsCatlassXxx {

using ArchTag         = Catlass::Arch::AtlasA2;
using DispatchPolicy  = Catlass::Gemm::MmadAtlasA2Pingpong<true>;
using L1TileShape     = Catlass::GemmShape<128, 256, 256>;
using L0TileShape     = Catlass::GemmShape<128, 256, 64>;
using AType           = Catlass::Gemm::GemmType<half,  Catlass::layout::RowMajor>;
using BType           = Catlass::Gemm::GemmType<half,  Catlass::layout::RowMajor>;
using CType           = Catlass::Gemm::GemmType<float, Catlass::layout::RowMajor>;
using BlockMmad       = Catlass::Gemm::Block::BlockMmad<DispatchPolicy, L1TileShape, L0TileShape, AType, BType, CType>;
using BlockEpilogue   = void;                                            // 或具体组合
using BlockScheduler  = Catlass::Gemm::Block::GemmIdentityBlockSwizzle<3, 0>;
// 注意：Kernel 实例化通常依赖 op_kernel 入口的模板参数（dtype / 转置 / Swizzle 等）
// 因此真正的 `using Kernel = ...` 一般在 op_kernel 入口的 if constexpr 分支内完成

} // namespace NsCatlassXxx
```

**只能**使用 catlass 提供的 `Kernel` / `Block*` / `Tile*` 组件——不得手写矩阵乘 / 逐元素 / 拷贝循环（AICore 标量循环极慢）。

---

## Step 2：op_kernel 入口分支内 Device 调用（核心）

op_kernel 入口（具体文件名 / 模板形参集合 / 取 tiling 的宏由主线规定）在每个合法分支内做四件事：

1. 取 user workspace 指针：`GM_ADDR userWs = const_cast<GM_ADDR>(AscendC::GetUserWorkspace(workspace));`
2. 实例化 `using Kernel = ...;`
3. 构造 `typename Kernel::Params params{...};`
4. 调用 `Kernel{}(params);`

```cpp
if (/* 主线规定的分支条件，如 if constexpr (TRANS_A == 0 && TRANS_B == 0) */) {
    using Kernel = NsCatlassXxx::BasicMatmulKernel</* ...本分支模板实参 */>;
    GM_ADDR userWs = const_cast<GM_ADDR>(AscendC::GetUserWorkspace(workspace));
    typename Kernel::Params params{ /* problemShape, gmA, layoutA, gmB, layoutB, gmC, layoutC, userWs */ };
    Kernel{}(params);
}
```

**禁项**（运行期会出问题）：

- 使用 `Gemm::Device::DeviceGemm<Kernel>` 适配器（host 侧调测包装，op_kernel 不能用）
- 调用 `SetSysWorkspaceForce(workspace)` 取 workspace
- 把 `__gm__` 指针 `reinterpret_cast` 成 `uint8_t *` 喂给 `MatmulEpilogue::ToUnderlyingArguments`

详见 [kernel-rules.md](references/op_kernel/kernel-rules.md) 的 Δ3、Δ5、Δ7。

---

## Step 3：MatmulEpilogue 独立 X / D 缓冲（必要时）

`MatmulEpilogue::ToUnderlyingArguments` 默认把 X 与 D 设为同一指针。需要 `D = A·B − X` 且 X / D 是不同 GM 时，**手动**构造 `MatmulKernel::Params` / `BlockEpilogue::Params`（`ptrX=x3`, `ptrD=y`），不照搬只暴露 `Arguments` 的 host 适配器路径。详见 [kernel-rules.md](references/op_kernel/kernel-rules.md) Δ7。

---

## Step 4：Quant Matmul（AIC/AIV 协同）

W8A8 / W8A16 量化场景使用 `QuantMatmulMultiStageWorkspace` Kernel。差异点：

- BlockEpilogue 在 AIV 侧执行（反量化 + 可选激活）
- `Kernel::Params` 多出 `gmScale`、`gmPerTokenScale` 输入
- workspace 用于 AIC→AIV 中间结果传递；`workspaceStages` 通常 2

详见 [kernel-rules.md](references/op_kernel/kernel-rules.md) Δ8。

---

## Step 5：自定义 Tile Epilogue 头文件（如有）

按 [op_kernel/custom-epilogue.md](references/op_kernel/custom-epilogue.md) 落盘自定义 Tile 的头文件——固定 `template <ArchTag_, ComputeType_, COMPUTE_LENGTH_>` + `CATLASS_DEVICE void operator()(...)` 骨架，`operator()` 内仅用 AscendC 向量 API。然后在 catlass 拼装头中 `using TileXxx = TileMyCustom<ArchTag, ComputeType, computeLength>;`。

---

## NEVER / ALWAYS

**NEVER**：
- 在 op_kernel 中自实现矩阵乘 / 逐元素 / 拷贝循环
- 使用 `DeviceGemm` 适配器
- 调用 `SetSysWorkspaceForce`
- 在本 skill 输出中规定算子目录、文件名、CMake 选项、构建命令、TilingData / TilingKey 装配语法、aclnn 示例（这些是主线职责）
- 在 op_kernel 中 `#include` 算子自身的 `*_tiling.cpp` / `*_tiling.h`（仅通过 TilingData POD struct 的头共享 tiling）

**ALWAYS**：
- op_kernel 内只用 catlass `Kernel` / `Block*` / `Tile*` 组件
- Device 调用：直接 `Kernel{}(params)`
- 取 user workspace：`AscendC::GetUserWorkspace(workspace)`
- 严格按设计选型实例化（dtype / 转置 / Swizzle 等模板实参与设计的合法组合一一对应）
- catlass 模板拼装类与 op_kernel 入口可分别落盘（拼装类放头文件，入口写分支）

---

## 编译宿主要求（向调用方提的需求）

catlass kernel 在编译期需要：

| 编译选项 | 说明 |
|----------|------|
| `-I<CATLASS_DIR>/include` | catlass 头文件路径 |
| `-DCATLASS_ARCH=<架构号>` | 910b/910_93=2201；950=3510 |
| `-DBUILD_CATLASS_MODULE=ON` | 量化算子（QuantMatmul）必需 |

**这些选项的注入位置由主线决定**（cannbot 主线一般在 op_kernel CMake 的 kernel 库 `target_compile_options` 中注入）；本 skill 只声明这些选项是 catlass 编译的必要条件。

---

## 检查清单（catlass kernel 代码生成）

- [ ] op_kernel 内只用 catlass `Kernel` / `Block*` / `Tile*` 组件
- [ ] 用 Device 调用（直接 `Kernel{}(params)`），未使用 `DeviceGemm` 适配器
- [ ] 每个分支内 `using Kernel = ...;` 与设计选型表 + 合法组合一一对应
- [ ] `AscendC::GetUserWorkspace(workspace)` 取 user workspace；未调 `SetSysWorkspaceForce`
- [ ] op_kernel 未 `#include` 算子自身的 tiling.cpp/.h
- [ ] MatmulEpilogue 需要独立 X/D 时，手写 `Params`，未走 `Arguments` 默认路径
- [ ] Quant Matmul 走 `QuantMatmulMultiStageWorkspace` 模式（含 scale / perTokenScale 输入）
- [ ] 自定义 Tile（如有）头文件骨架与设计契约一致
- [ ] 已向调用方提出 `-I<CATLASS_DIR>/include` 与 `-DCATLASS_ARCH` 编译选项需求

---

## 参考资料

| 文件 | 用途 |
|------|------|
| [op_kernel/kernel-rules.md](references/op_kernel/kernel-rules.md) | catlass kernel 拼装规则与各类 Kernel 的 Params 写法 |
| [op_kernel/custom-epilogue.md](references/op_kernel/custom-epilogue.md) | 自定义 Tile 实现骨架 |
| [example/example-rules.md](references/example/example-rules.md) | catlass kernel 对测试 shape 的运行期约束 |
| `catlass/examples/` | 选型实现参考 |
| `catlass/docs/3_API/gemm_api.md` | catlass GEMM API 分层模型 |
