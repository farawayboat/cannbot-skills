# 分册 10：示例与排障

## 示例（触发与使用）

**示例 1**

输入：“我有一个 MindSpore 目标检测模型，要部署到昇腾 310P。想做 INT8，加速同时尽量不降精度。”

输出：收集数据与版本（对齐输入预处理）→ MindIR 导出 → INT8 校准/量化 → `atc` 编译生成 OM → 部署运行与基准评测 → 精度/延迟回归报告（含错误定位路径）→ 在项目根目录维护 `mig_docs/mig-report.md`、`mig-readme.md`、`compare.md`，并在测试完成后补齐 `summary.md`；若失败/回退则同步记录 `log_docs/log-error.md`（现象-根因-修复-验证）。

**示例 2**

输入：“我只有 ONNX 模型，迁移到 Ascend 跑推理，并希望给出通用 ATC 编译命令。”

输出：要求确认 `atc --version`、`soc_version`、输入输出 tensor 名称与 shape → 给出 ONNX→OM 编译命令模板（按 CANN 补齐参数）→ 部署与基准命令模板 → 给出“编译失败/运行失败/精度回退”排查路径 → 将完整命令与对比结果写入 `mig_docs/` 核心文档（`mig-report.md`、`mig-readme.md`、`compare.md`，测试后补 `summary.md`），并把排障过程按时间线追加到 `log_docs/log-error.md`。

## 问题排查（当事情不顺时怎么做）

1. 编译失败：先核对输入 shape 与 tensor 名称；再检查不支持算子与后处理链路；最后调整动态 shape/固定 batch/precision 的顺序迭代；首轮失败即在 `log_docs/log-error.md` 建立条目。
2. 运行加载失败：优先检查 OM 与运行时/驱动版本兼容性，以及环境变量/库路径是否就绪；同时保留运行日志用于对比，并回填到 `log-error.md` 的“现象与报错/复现条件”。
3. 精度大幅下降（尤其 INT8）：核对预处理对齐（缩放/均值方差/通道顺序）；检查校准集代表性与样本数量；再回看量化配置与需要的 per-channel/op 级策略；将每次尝试结果写入 `log-error.md` 的“已尝试方案”表。
4. 性能不达标：统一测量口径（warmup、p50/p95、batch、输入数据通道），再定位瓶颈（IO/前后处理/数据搬运/批大小/并发）；最终结论同步到 `log-error.md` 与 `mig_docs/compare.md`。
5. 问题**闭环解决并验证通过后**：按 [part-11-experience-repository.md](part-11-experience-repository.md) 将脱敏摘要同步到 [skill/experience/cases/](experience/cases/)，并更新 [experience/README.md](experience/README.md) 索引。

### 自助诊断 / 问题上报时应收集的材料

让 agent 在用户求助或内部复盘时，按清单索取或整理（脱敏后）：

- 完整 **`atc` 命令行**（含所有参数）与 **编译日志**（或失败时的首尾错误段）
- **`atc --version`**、`npu-smi` 输出、目标 **`soc_version`** 与硬件型号
- 模型侧：**ONNX/MindIR 路径**、输入输出 **名称与 shape**、是否动态维度、opset（ONNX）
- 若运行失败：**加载 OM 的报错栈**、推理框架与版本、相关环境变量
- 若精度问题：**Golden 样本**上基线 vs NPU 的输出对比摘要（shape、误差统计）
- **`log_docs/log-error.md`**：至少包含问题标题、复现步骤、已尝试方案、根因与最终修复、验证结果

常见编译失败归类（便于快速定性）：

- **tensor 名/shape 与模型不一致**：`input_shape` / 多输入顺序错误
- **不支持的算子或组合**：日志中出现具体 op 名；考虑替换子图或外置后处理
- **动态 shape / batch 策略**：先固定最小 shape 验证链路，再恢复动态策略
- **精度路径与数据类型**：INT8 需校准与配置齐全；可先 FP16 通路验证“非量化”是否正常

## 与经验仓的衔接

问题在 `log-error.md` 中**闭环并验证通过后**，将脱敏摘要同步到 [skill 经验仓](experience/README.md)，规范见 [part-11-experience-repository.md](part-11-experience-repository.md)。
