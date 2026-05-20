# catlass kernel 拼装规则

> 本文档只规定 **op_kernel 内 catlass 模板怎么写**。具体文件名、`arch22/arch35/` 划分、模板形参声明语法、取 tiling 宏的名字（`REGISTER_TILING_DEFAULT` / `GET_TILING_DATA_WITH_STRUCT` 等）由 cannbot 主线 `ascendc-registry-invoke-template` 决定。

---

## Δ1：仅使用 catlass 提供的实现

- op_kernel 中**只能**使用 catlass 提供的 `Kernel` / `Block*` / `Tile*` 组件
- **禁止**手写矩阵乘 / 逐元素 / 拷贝循环（AICore 标量循环极慢，且违反 catlass 设计意图）
- 设计阶段已确认无现成组件时按 [custom-epilogue.md](./custom-epilogue.md) 扩展

---

## Δ2：必须使用 Device 调用

catlass example 中存在两种调用模式，op_kernel **只能**使用 Device 调用：

| 模式 | 适用场景 | 关键类 |
|------|---------|--------|
| **Device 调用**（必须） | op_kernel | 直接构造 `Kernel::Params` 并调用 `Kernel{}(params)` |
| Host 调用（禁用） | example/main 调测 | `Gemm::Device::DeviceGemm<Kernel>` 适配器 |

正确写法（在主线规定的 op_kernel 入口分支内）：

```cpp
{
    using Kernel = NsCatlassXxx::CatlassXxx</* 本分支模板实参 */>;
    GM_ADDR userWs = const_cast<GM_ADDR>(AscendC::GetUserWorkspace(workspace));
    typename Kernel::Params params{
        problemShape,                // GemmCoord{m, n, k}
        gmA, layoutA,
        gmB, layoutB,
        gmC, layoutC,
        userWs                        // 必要时
    };
    Kernel{}(params);
}
```

错误写法（DeviceGemm 是 host 适配器，不可出现在 op_kernel）：

```cpp
// ❌ op_kernel 禁用
using MatmulAdapter = Gemm::Device::DeviceGemm<MatmulKernel>;
MatmulAdapter matmulOp;
matmulOp.Initialize(arguments, deviceWorkspace);
matmulOp(stream, aicCoreNum);
```

理由：`DeviceGemm` 包装的是 host 侧 workspace 分配 / stream 调度，那部分在 cannbot 工程里由主线 op_host tiling 与框架完成。

---

## Δ3：分支实例化

任何会改变 catlass 模板参数的条件（dtype / 转置 / Swizzle / Activation 变体 / BUFFER_MODE 等）都要在 op_kernel 入口对应分支内**实例化对应的 `using Kernel = ...`** 与 `Kernel::Params`。每个合法分支与设计阶段产出的"合法组合"表一一对应。

> 分支选择**机制**（条件用什么变量表达、用什么语法做分支）由主线规定。本文档只要求每个分支内都按 catlass 模板正确实例化。

---

## Δ4：Workspace 必须用 GetUserWorkspace

```cpp
GM_ADDR userWs = const_cast<GM_ADDR>(AscendC::GetUserWorkspace(workspace));
// catlass Params{ ..., userWs, ... };
```

- 必须使用带命名空间的 `AscendC::GetUserWorkspace`
- **禁止**使用 `SetSysWorkspaceForce(workspace)`

---

## Δ5：op_kernel 不得 include 自身 tiling.h/cpp

- **禁止** `#include` 算子自身 op_host tiling 实现文件
- TilingData POD struct 由主线放在 host / kernel 共享头中；op_kernel 仅 include 该头，不关心其具体路径
- 取 tiling 数据用主线规定的宏

---

## Δ6：MatmulEpilogue 独立输出缓冲

`MatmulEpilogue::ToUnderlyingArguments` 默认把 X 与 D 设为同一指针。需要 **Y = A·B − X** 且 `y` 与 `x3` 是不同 GM 时，须**手动**构造：

```cpp
typename BlockEpilogue::Params epilogueParams{ /* ..., ptrX = x3, ... */ };
typename MatmulKernel::Params params{
    problemShape, gmA, layoutA, gmB, layoutB,
    /*ptrD=*/ y, layoutD,
    userWs,
    epilogueParams
};
Kernel{}(params);
```

不要照搬只暴露 `Arguments` 的 host 适配器路径。`MatmulActivation` + GM workspace 同理：`ToUnderlyingArguments(..., uint8_t *workspace)` 的指针为非 GM，**禁止**把 `__gm__` 指针 `reinterpret_cast` 成 `uint8_t *`；按头文件字段顺序手写 `typename MatmulKernel::Params{ ..., userWs, epilogueParams }`。

---

## Δ7：Quant Matmul 的 Device 调用（AIC/AIV 协同）

量化矩阵乘使用 `QuantMatmulMultiStageWorkspace` Kernel：

```cpp
using Kernel = Gemm::Kernel::QuantMatmulMultiStageWorkspace<
    BlockMmad, BlockEpilogue, BlockScheduler, /*workspaceStages=*/2>;
GM_ADDR userWs = const_cast<GM_ADDR>(AscendC::GetUserWorkspace(workspace));
typename Kernel::Params params{problemShape, gmA, layoutA, gmB, layoutB,
                               gmScale, layoutScale, gmPerTokenScale, layoutPerTokenScale,
                               gmD, layoutD, userWs};
Kernel{}(params);
```

差异点：

- BlockEpilogue 在 AIV 侧执行（反量化 + 可选激活），不是 AIC 侧
- 多出 `ptrScale`、`ptrPerTokenScale` 输入
- workspace 用于 AIC→AIV 的中间结果传递，大小由 `Kernel::GetWorkspaceSize` 计算
- `workspaceStages` 通常 2

`12_quant_matmul` + `27_matmul_gelu` 组合时，BlockEpilogue Tile 尾部追加 `TileElemWiseGelu`，注意 `computeLength` 与 EpilogueTileShape 匹配。

---

## Δ8：Epilogue 向量长与矩阵规模

固定模板 `COMPUTE_LENGTH` 的 `TileElemWise*` 与过小矩阵 / 尾块组合时，运行期可能 AIV UB 越界——这是**测试 shape 选择**的约束（详见 [../example/example-rules.md](../example/example-rules.md)），不是 op_kernel 写法本身的问题。

---

## 编译宿主要求

catlass kernel 编译需要：

| 选项 | 说明 |
|------|------|
| `-I<CATLASS_DIR>/include` | catlass 头文件路径 |
| `-DCATLASS_ARCH=<架构号>` | 910b/910_93=2201；950=3510 |
| `-DBUILD_CATLASS_MODULE=ON` | 量化 Kernel 必需 |

注入位置由主线工程模板决定（一般在 op_kernel 库的 `target_compile_options`）。本 skill 只声明必要性。

---

## 检查清单

- [ ] op_kernel 仅使用 catlass `Kernel` / `Block*` / `Tile*`
- [ ] 用 Device 调用（直接 `Kernel{}(params)`），未使用 `DeviceGemm` 适配器
- [ ] 每个分支正确实例化 `using Kernel = ...` 与 `Kernel::Params`
- [ ] `AscendC::GetUserWorkspace(workspace)` 取 user workspace；未调 `SetSysWorkspaceForce`
- [ ] op_kernel 未 `#include` 算子自身的 tiling.h/.cpp
- [ ] MatmulEpilogue 需要独立 X/D 时，手写 `Params`，未走 `Arguments` 默认路径
- [ ] Quant Matmul 走 `QuantMatmulMultiStageWorkspace` 模式
