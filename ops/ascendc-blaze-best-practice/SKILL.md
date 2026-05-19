---
name: ascendc-blaze-best-practice
description: Matmul 单算子生成。当需要基于 Blaze/tensor_api 路径生成 Matmul/Cube 算子（bias 完整支持；量化/MX 提供改造 recipe）时使用，覆盖纯AIC / StreamK / FixpOpti 三模板的选择、改造、Tiling 优化及排错。
---

# Ascend C Matmul 单算子生成（Blaze 路径）

该能力解决 Matmul 单算子生成场景下的问题：tensor_api/Blaze API 约束确认、三模板选型（纯AIC / StreamK / FixpOpti）、统一工程模板复用、SWAT/全载 Tiling 改造、流水与排错。

> **架构限定**：核心验证在 `DAV_3510`（CANN 9.0.0-beta.2）。其他架构必须在 DESIGN.md 中显式说明差异并给出适配方案。

## 环境准备（首次必做）

`matmul_custom/` 模板依赖 `tensor_api/`（不在本 skill 仓内提交），首次使用前必须拉取：

```bash
cp -r references/matmul_custom <your_project_name>
cd <your_project_name>
git clone --depth 1 https://gitcode.com/cann/ops-tensor.git /tmp/ops-tensor
cp -r /tmp/ops-tensor/include/tensor_api third_party/
rm -rf /tmp/ops-tensor
# 验证：third_party/tensor_api/include/tensor_api/tensor.h 应存在
```

> CMakeLists.txt 已把 `third_party/tensor_api` 加入 include path。忘拉这一步编译直接报 `file not found`。

## 何时使用

满足以下任一条件时使用该能力：

- Architect 在方案决策中把 Matmul（GEMM/BMM/量化 matmul/matmul+bias）作为算子类型。
- 用户、DESIGN.md 或代码出现 Blaze / tensor_api / `AscendC::Te::` / `MakeMemPtr` / `MakeFrameLayout` / `Mmad.with()` / `matmul_custom` 等信号。
- Developer 或 Reviewer 需要确认 tensor_api 专属 API、选择合适模板（纯AIC/StreamK/FixpOpti）、进行 Tiling 改造或排错。

不要把该能力当成默认算子开发路径的通用替代品。Vector 类逐元素/归约算子、matmul+eltwise 深度融合（含激活/残差等 Vector 后处理）、matmul+softmax 等不在本 skill 模板直接覆盖范围内；这些场景使用本 skill 的 FixpOpti 模板做 Cube 段，epilogue 部分需自行扩展。

## 三模板速览

Matmul 单算子生成提供 3 种模板，对应不同 AIC/AIV 执行模式：

| 模板 | 执行模式 | 典型场景 |
|------|---------|---------|
| **纯AIC** (`matmul_custom/`) | `__aicore__ __cube__`，AIV 直接 return | 通用场景（默认） |
| **StreamK** | AIC+AIV 混合，CrossCore 同步，workspace 归约 | MN 欠并行（`mCnt·nCnt < aicNum`）+ 长 K（≥4096） |
| **FixpOpti** | AIC+AIV 混合，Fixpipe→UB→MTE3，CV 同步 | 需 AIC/AIV 流水重叠或可定制 epilogue |

> 三模板详细对比（AIC/AIV 职责、调度器、同步、Workspace、ASCII 数据流图、决策树）见 [`references/matmul_pattern.md`](references/matmul_pattern.md) §10，唯一权威。
>
> **注意**：StreamK 和 FixpOpti 的 "混合" 指 **Matmul 计算本身由 AIC 和 AIV 协作完成**，而非 Cube 之后追加激活/残差/scale 等 Vector 后处理。激活融合等场景需要在相应模板的 epilogue 中自行扩展。
>
> **实现完备度**：纯AIC 模板（`matmul_custom/`）含 NO_FULL_LOAD_MODE + A_FULL_LOAD_MODE 完整代码；StreamK / FixpOpti 当前仅有设计文档，工程模板尚未交付，按文档自行搭建。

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

- 模板核心验证在 `DAV_3510`（CANN 9.0.0-beta.2）。其他架构（dav-2201/2202/A2）因 `tensor_api` 依赖和 L1/L0 容量差异，需要额外适配评估。如目标架构非 `DAV_3510`，必须在 DESIGN.md 中显式说明差异并给出适配方案。
- 引用 API 前必须查阅 `references/tensor_api_user_guide.md` 或官方文档；不要凭函数名猜测 `AscendC::Te::` 系列接口的签名与重载。
- 设计伪代码不能直接当作可编译实现；写代码时必须回到对应模板工程和 API 签名。
- 编写新 Matmul 算子前，若对应模板已交付（当前仅纯AIC），必须基于模板复制并按 `[MODIFY]` 三档（N/C/A）标记改造，禁止从零搭建；StreamK/FixpOpti 在模板未交付前，按对应深度文档（`matmul_streamk.md` / `matmul_fixpopti.md`）搭建。
- 看到 Blaze / tensor_api / `Mmad.with()` / `MakeMemPtr` / `MakeFrameLayout` 等关键词时，优先检查 `tensor_api_user_guide.md` 与统一模板的 `[MODIFY]` 注释。
- mode 选择（`NO_FULL_LOAD_MODE` vs `A_FULL_LOAD_MODE` vs `B_FULL_LOAD_MODE`）必须显式说明依据：默认 `NO_FULL_LOAD_MODE`；切到 `A_FULL_LOAD_MODE` 需给出 `Align(m,16)·Align(k,16)·sizeof(A) ≤ ~256KB` 且 `N ≫ M` 的判据；切到 `B_FULL_LOAD_MODE` 需给出 `Align(n,16)·Align(k,16)·sizeof(B) ≤ ~256KB` 且 `M ≫ N` 的判据（A 全载的对称情形）。
- 模板选择（纯AIC / StreamK / FixpOpti）必须在 DESIGN.md 中显式说明依据，不可凭感觉选型。

## 与 CANNBot 集成

本 skill 在 CANNBot 工作流（见 `~/.claude/CLAUDE.md`）中被以下阶段引用：

| CANNBot 阶段 | 调用方 | 加载方式 |
|---|---|---|
| Step 2 设计 | Architect Subagent | 当用户需求路径判定为「tensor_api / CUTLASS 风格高阶 API」时显式加载本 skill |
| Step 3 开发 | Developer Subagent | 按设计选定模板，复用 `references/matmul_custom/` |
| Step 4 审查 | Reviewer Subagent | 用 `matmul_pattern.md` §8 排障速查交叉验证 |

> 路径说明：本 skill 当前位于 `skills/ops/`，与 CANNBot 默认 `skills/plugins-official/ops-direct-invoke/` 不在同一 plugin 命名空间。调用时按完整 skill 名 `ascendc-blaze-best-practice` 加载即可。
