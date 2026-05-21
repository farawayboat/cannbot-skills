# Catlass 注册调用模式（ops-registry-invoke）

> 本文档描述 catlass 算子开发在 **ops-registry-invoke 注册调用模式**下的增量约束。直调模式（默认）见 AGENTS.md 的 Step 1-7 工作流。

## Catlass 唯一差异

op_kernel 内部用 catlass 模板拼装计算 pipeline。其余工程职责（起骨架、目录、OpDef、Tiling 注册、CMake、构建、UT/ST、上库）全部按 `ops-registry-invoke-workflow`。

## 通用约束

| # | 约束 |
|---|------|
| G1 | `operator_name` 含 `catlass` 子串（snake_case） |
| G2 | 工作区根 `./catlass/` 存在（含 `include/`、`examples/`） |
| G3 | catlass 编译选项由工程模板注入到 op_kernel 编译命令行 |

## 阶段增量

| 阶段 | catlass 增量 |
|------|-------------|
| 1.1 开发准备 | 校验 G1、G2 |
| 1.3 方案设计 | architect 加载 `catlass-op-design` 完成组件选型，嵌入 DESIGN.md |
| 1.3R 方案评审 | 追加 catlass 设计章节完整性检查 |
| 1.4 测试设计 | tester 加载 `catlass-op-develop` 写入 TEST.md（catlass kernel 运行期 shape 约束） |
| 阶段二 A1-Main | developer 加载 `catlass-op-develop` 生成 op_kernel 内 catlass 拼装代码 |
| 3.1 性能验收 | developer 加载 `catlass-op-perf-tune` 调参 |
| 4.2 代码检视 | reviewer 追加 C1–C11 检视项 |

## Subagent 映射

| ops-registry-invoke | catlass-op-developer |
|------|---------|
| `ascendc-ops-architect` | `catlass-op-architect` |
| `ascendc-ops-developer` | `catlass-op-developer` |
| `ascendc-ops-reviewer` | `catlass-op-reviewer` |
| `ascendc-ops-tester` | `catlass-op-tester` |
