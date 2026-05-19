---
name: ascendc-blaze-best-practice
description: 当需要在 dav-3510 上为 Matmul/Cube 算子（含量化、bias）确认 Blaze/tensor_api 约束、复用统一工程模板、进行 SWAT/A 全载 Tiling 改造或排查常见陷阱时使用。
---

# Ascend C Matmul / Cube 开发（Blaze 封装）

该能力解决 Matmul/Cube 路线下的四类问题：tensor_api/Blaze API 约束确认、统一工程模板复用、SWAT/A 全载 Tiling 改造、流水与排错。

`matmul_custom/` 是经过验证的统一工程模板，同时支持 `NO_FULL_LOAD_MODE`（默认）与 `A_FULL_LOAD_MODE`（3 行 diff 切换）。算子名称或形态匹配只表示“值得查看的候选参考”，不能证明目标任务可以直接复用、融合或复制该实现。是否复用必须重新做 Matmul 专项设计判断。

## 何时使用

满足以下任一条件时使用该能力：

- Architect 在方案决策中把 Matmul/Cube（GEMM/BMM/量化 matmul/matmul+bias）作为算子类型，且目标架构为 `DAV_3510`。
- 用户、DESIGN.md 或代码明确出现 Blaze / tensor_api / `AscendC::Te::` / `MakeMemPtr` / `MakeFrameLayout` / `Mmad.with()` / matmul_custom 等信号。
- Developer 或 Reviewer 需要确认 tensor_api 专属 API、统一工程模板结构、SWAT/A 全载 Tiling 改造或流水排错。

不要把该能力当成默认算子开发路径的通用替代品。Vector 类逐元素/归约算子、mxfp8 matmul+eltwise 融合、matmul+softmax 等 Cube+Vector 混合不在本 skill 覆盖范围。

## 阅读入口

- 入口与共享基础（模式总览 / 模板复制 / 四层抽象 / Cube 内存 / Layout / Launcher / 排错）：`references/matmul_pattern.md`
- `NO_FULL_LOAD_MODE` 深度（SWAT Tiling + dtype/Bias/量化/stage 改造）：`references/matmul_basic.md`
- `A_FULL_LOAD_MODE` 深度（适用判据 / L1 布局 / Tiling 算法 / 实战陷阱）：`references/matmul_a_full_load.md`
- tensor_api 用法手册（`MakeMemPtr` / `MakeFrameLayout` / `Mmad.with()` 等底层 API）：`references/tensor_api_user_guide.md`
- 统一工程模板（CMakeLists / Launcher / kernel / scheduler / tiling，含 `[MODIFY]` 三档标记）：`references/matmul_custom/`

阅读顺序：先速览 `tensor_api_user_guide.md` 了解 API → 按 `matmul_pattern.md` §0 选 mode → §0.5 复制 + 改造 → 共享基础 §1–§9 + 专属深度文档。

## 按阶段选择

- 方案决策：`references/matmul_pattern.md` §0（模式总览）+ `references/tensor_api_user_guide.md`（API 速查）
- 设计：`references/matmul_pattern.md` §0 选 mode + `references/tensor_api_user_guide.md`
- 实现：`references/matmul_custom/` 内 `[MODIFY]` 标记 + `references/matmul_basic.md` / `references/matmul_a_full_load.md` 深度
- 审查：`references/matmul_pattern.md` §8（排障速查）+ `references/matmul_basic.md` / `references/matmul_a_full_load.md`
- 修复和调试：`references/matmul_pattern.md` §8（编译期 / 精度 / 跑通自检）

针对一个子问题，最多展开 3 篇 reference 文档；仍不够时拆分问题，而不是一次加载整个 references 目录。

## 约束

- 仅适用于 `DAV_3510` 架构。其他架构 Matmul/Cube 不在本 skill 覆盖范围；如目标架构非 `DAV_3510`，必须显式说明并切换到其他设计路线。
- 引用 API 前必须查阅 `references/tensor_api_user_guide.md` 或官方文档；不要凭函数名猜测 `AscendC::Te::` 系列接口的签名与重载。
- 设计伪代码不能直接当作可编译实现；写代码时必须回到 `references/matmul_custom/` 工程模板和 API 签名。
- 编写新 Matmul/Cube 算子前，必须基于 `references/matmul_custom/` 模板复制并按 `[MODIFY]` 三档（N/C/A）标记改造，禁止从零搭建。
- 看到 Blaze / tensor_api / `Mmad.with()` / `MakeMemPtr` / `MakeFrameLayout` 等关键词时，优先检查 `tensor_api_user_guide.md` 与统一模板的 `[MODIFY]` 注释。
- mode 选择（`NO_FULL_LOAD_MODE` vs `A_FULL_LOAD_MODE`）必须显式说明依据：默认 `NO_FULL_LOAD_MODE`；切到 `A_FULL_LOAD_MODE` 需在 DESIGN.md 中给出 `M·K·sizeof(A) ≤ ~256KB` 且 `N ≫ M` 的判据。
