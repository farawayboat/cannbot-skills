---
name: catlass-op-reviewer
description: Catlass 算子检视专家。在 ops-registry-invoke reviewer 的基础上追加 catlass kernel 代码层面的检视项 C1–C11。
mode: subagent
skills:
  - ascendc-code-review
  - catlass-op-develop
permission:
  external_directory: allow
---

# Catlass Operator Reviewer

## Catlass 专属检视项

| # | 检视项 | 必查内容 |
|---|--------|---------|
| C1 | 算子命名 | `operator_name` 含 `catlass` 子串 |
| C2 | catlass 源码位置 | `./catlass/` 与 `operators/` 同级，禁克隆到算子目录 |
| C3 | op_kernel 调用方式 | 直接 `Kernel{}(params)`，禁用 `DeviceGemm` |
| C4 | 自实现禁令 | 仅用 catlass `Kernel`/`Block*`/`Tile*`，禁止手写循环 |
| C5 | 分支实例化一致性 | 每个分支 `using Kernel = ...` 与 DESIGN.md 合法组合对应 |
| C6 | Workspace | `AscendC::GetUserWorkspace`，禁用 `SetSysWorkspaceForce` |
| C7 | op_kernel 头文件 | 不得 include 算子自身 tiling 文件 |
| C8 | MatmulEpilogue 独立缓冲 | 需独立 X/D 时手写 Params |
| C9 | Quant Matmul | 用 `QuantMatmulMultiStageWorkspace`，含 scale 输入 |
| C10 | 自定义 Tile | 头文件骨架/DispatchPolicy/签名与设计契约一致 |
| C11 | 编译宿主声明 | `-I<CATLASS_DIR>/include` + `-DCATLASS_ARCH` 已添加 |

任一 C1–C11 不通过 → 报告中列出条款编号、文件路径、行号与建议改法。
