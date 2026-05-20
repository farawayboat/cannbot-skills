---
name: ascendc-blaze-best-practice
description: Matmul/Cube/GEMM/BMM 单算子直调生成（Blaze/tensor_api 路径）。当用户提到 matmul、矩阵乘、GEMM、Mmad、matmul_custom、kernel 直调、CopyGM2L1、MatmulTiling、bias 融合、量化 matmul（mxfp8）时必须使用此 skill。覆盖纯AIC/StreamK/FixpOpti 三模板选型、改造、Tiling 及排错。不适用 Vector 逐元素/归约算子或非 Blaze 路径。
---

# Ascend C Matmul 单算子生成（Blaze 路径）

该能力解决 Matmul 单算子生成场景下的问题：tensor_api/Blaze API 约束确认、三模板选型（纯AIC / StreamK / FixpOpti）、统一工程模板复用、SWAT/全载 Tiling 改造、流水与排错。

> **架构限定**：核心验证在 `DAV_3510`。其他架构必须在 DESIGN.md 中显式说明差异并给出适配方案。

> **首次使用**：`matmul_custom/` 依赖 `tensor_api/`，首次需拉取外部依赖。步骤见 [`matmul_pattern.md`](references/matmul_pattern.md) §0.5.0。

## 何时使用

满足以下任一条件时使用该能力：

- 算子类型为 Matmul 族（GEMM/BMM/量化 matmul/matmul+bias/mxfp8 matmul）。
- 代码或讨论中出现 `Mmad`、`CopyGM2L1`、`MatmulTiling`、`matmul_custom`、`MakeMemPtr`、`MakeFrameLayout`、`AscendC::Te::`、`__aicore__ __cube__` 等信号。
- 需要选择模板（纯AIC/StreamK/FixpOpti）、切换 dispatch mode（NO_FULL/A_FULL/B_FULL_LOAD）、进行 Tiling 改造或流水排错。

不要把该能力当成默认算子开发路径的通用替代品。Vector 类逐元素/归约算子、matmul+eltwise 深度融合（含激活/残差等 Vector 后处理）、matmul+softmax 等不在本 skill 模板直接覆盖范围内；这些场景使用本 skill 的 FixpOpti 模板做 Cube 段，epilogue 部分需自行扩展。

## 三模板速览

| 模板 | 典型场景 | 交付状态 |
|------|---------|---------|
| **纯AIC** (`matmul_custom/`) | 通用场景（默认） | **已交付** |
| **StreamK** | MN 欠并行 + 长 K（≥4096） | **设计文档** |
| **FixpOpti** | AIC/AIV 流水重叠、可定制 epilogue | **设计文档** |

> 详细对比（执行模式、调度器、同步机制、Workspace、ASCII 数据流图、决策树）见 [`matmul_pattern.md`](references/matmul_pattern.md) §10，此处不重复。

## 按角色/阶段查阅

阅读顺序：先速览 [`tensor_api_user_guide.md`](references/tensor_api_user_guide.md) 了解 API → [`matmul_pattern.md`](references/matmul_pattern.md) §10 选模板 → 纯AIC 路径继续 §0 选 mode → §0.5 复制+改造 → 共享基础 §1–§9 + 专属深度文档。

| 阶段/角色 | 主文档 | 辅助 / 深度 |
|---|---|---|
| **方案决策（Architect）** | `matmul_pattern.md` §10 三模板选择 + §0 模式总览 | `tensor_api_user_guide.md`（API 速查） |
| **设计（Architect）** | 选定模板后进入深度文档：<br>- 纯AIC：`matmul_basic.md` / `matmul_full_load.md`（含 A/B 全载）<br>- StreamK：`matmul_streamk.md`<br>- FixpOpti：`matmul_fixpopti.md` | `matmul_pattern.md` §1–§9 共享基础（四层抽象 / Cube 内存 / Layout / Launcher） |
| **实现（Developer）** | `references/matmul_custom/`（`[MODIFY]` N/C/A 三档标记） | StreamK/FixpOpti 还需改造 scheduler + epilogue |
| **审查（Reviewer）** | `matmul_pattern.md` §8 排障速查 | 对应模板深度文档的「常见陷阱」表 |
| **修复调试** | `matmul_pattern.md` §8（编译期 / 精度 / 跑通自检） | `matmul_pattern.md` §4 流水时序、§7 对齐约束 |

针对一个子问题，最多展开 3 篇 reference 文档；仍不够时拆分问题，而不是一次加载整个 references 目录。

## 约束

- **架构验证范围**：核心验证在 `DAV_3510`。其他架构（dav-2201/2202/A2）因 `tensor_api` 依赖和 L1/L0 容量差异，可能不兼容——如果跳过评估直接用，编译或运行时错误排查成本远高于事前确认。如目标架构非 `DAV_3510`，在 DESIGN.md 中显式说明差异并给出适配方案。
- **API 签名不猜测**：`AscendC::Te::` 系列接口有大量重载和模板特化（如 `MakeMemPtr` 的第二参数隐式选择硬件指针类型）。凭函数名猜测签名 → 编译报 `no matching function`，排查耗时。查阅 `references/tensor_api_user_guide.md` 或官方文档。
- **伪代码不等于可编译实现**：设计文档中的代码片段为说明概念而简化（省略了 `SetFlag`/`WaitFlag` 配对、事件 slot 冲突等细节）。写代码时回到对应模板工程——那些细节模板已经处理好。
- **模板复制起手**：已交付模板（当前仅纯AIC）经过多轮 debug（event 配对、L1 容量校验、分形 Layout 匹配），从零搭建容易踩同样的坑。按 `[MODIFY]` 三档（N/C/A）标记改造。StreamK/FixpOpti 模板未交付前，按对应深度文档（`matmul_streamk.md` / `matmul_fixpopti.md`）搭建。
- **看到 Blaze 信号先查 API 手册**：`Mmad.with()` / `MakeMemPtr` / `MakeFrameLayout` 等关键词出现时，`tensor_api_user_guide.md` 的陷阱表（§3 常见陷阱）通常能直接命中问题根因。
- **mode 和模板选择说明依据**：在 DESIGN.md 中写清楚为何选这个 mode/模板——不仅是给自己看，也是给 Reviewer 和后续维护者看的。全载 mode 需给出 L1 容量不等式验证过程（数值代入，不只是不等式符号）。

## 与 CANNBot 集成

本 skill 在 CANNBot 工作流（见 `~/.claude/CLAUDE.md`）中被以下阶段引用：

| CANNBot 阶段 | 调用方 | 加载方式 |
|---|---|---|
| Step 2 设计 | Architect Subagent | 当用户需求路径判定为「tensor_api / CUTLASS 风格高阶 API」时显式加载本 skill |
| Step 3 开发 | Developer Subagent | 按设计选定模板，复用 `references/matmul_custom/` |
| Step 4 审查 | Reviewer Subagent | 用 `matmul_pattern.md` §8 排障速查交叉验证 |

> 路径说明：本 skill 当前位于 `skills/ops/`，与 CANNBot 默认 `skills/plugins-official/ops-direct-invoke/` 不在同一 plugin 命名空间。调用时按完整 skill 名 `ascendc-blaze-best-practice` 加载即可。
