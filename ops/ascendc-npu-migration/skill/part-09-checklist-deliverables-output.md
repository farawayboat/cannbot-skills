# 分册 9：Checklist、mig_docs 交付、对话输出格式

## Checklist（可直接复制粘贴给进度）

任务进度：

- [ ] **门禁**：迁移开始时已确保 **`log_docs/`**、**`mig_docs/`** 目录存在；已按 4.0.1 生成/读取 **`mig_docs/environment.md`**
- [ ] **门禁**：已阅读 README/requirements 等并完成 4.0.3 适配判定（AUTO / MANUAL_STOP / UNKNOWN）
- [ ] 若为 **MANUAL_STOP**：已输出手动需求清单并已停止自动化 CANN/编译步骤（待用户补齐后再刷新 `environment.md`）
- [ ] 明确目标硬件与 CANN/驱动/工具链版本
- [ ] 收集工程依赖与基线推理入口（requirements/setup/脚本）
- [ ] 记录基线：精度指标 + 延迟/吞吐（可复现输入）
- [ ] 已在 `mig-readme.md` 填写数据集与测试用途对照（短测/冒烟/训练/推理等）及下载方式与过程；若涉及性能/baseline，已按推荐顺序在 **§2.6** 准备 **GPU/CPU** 训练与推理调用接口（NPU 数据可先就绪）；`mig-report.md` / `compare.md` 与之一致
- [ ] 确认模型格式与输入/输出 shape（固定/动态策略）
- [ ] 进行可编译性预判（算子/后处理/自定义算子）
- [ ] 填写环境信息快照表（见 [part-03-environment.md](part-03-environment.md) §4.2 表）
- [ ] 环境验证：`npu-smi`、`atc --version`、运行时依赖
- [ ] 若处于沙箱：`npu-smi info` / `atc --version`（或 `atc` 可见性）在沙箱内**检测不到或不稳定**时，已在**沙箱外**用同一组命令复检，并记录两侧结果与最终采信结论（见 part-03 §4.0.1）
- [ ] 环境快照：`mig_docs/environment.md`：已读 / 本次已更新或生成
- [ ] 本轮变更是否已同步更新 `mig-report` / `mig-readme` / `compare` / `environment.md`（在 `mig_docs/` 内）
- [ ] 若出现失败/回滚：`log_docs/log-error.md` 是否已新增或更新（含现象、复现、根因、修复、验证）
- [ ] 已闭环的 `log-error` 条目是否已同步 **skill 经验仓**（`skill/experience/cases/` + 索引更新，见 [part-11](part-11-experience-repository.md)）；不适用则注明原因
- [ ] 本机环境检测结论：可直接测试 / 仅输出环境目标清单落地方案与待补齐项
- [ ] 已按 [`scripts/environment-setup-objectives.md`](../scripts/environment-setup-objectives.md) 对齐环境准备目标，并在 `environment.md` / 对话中留下对应证据或缺口说明
- [ ] FP16/INT8 路径确定（精度目标先行）
- [ ] ONNX/MindIR：核对输入输出名、opset、导出版本
- [ ] 生成 OM（导出/编译命令已填充关键参数）
- [ ] 编译后最小验证：加载 OM + 少量样本前向 + 记录产物路径与日志
- [ ] INT8：校准数据准备完成 + 校准流程可复现
- [ ] Golden 样本：基线与 NPU 数值一致性抽查
- [ ] （可选）模型级推理 smoke：固定输入、输出 shape/无 NaN（由环境检测和用户意愿决定）
- [ ] （可选，若迁移后仍训练）模型级训练 smoke：单 batch 前向+反向一步或极少 step
- [ ] （可选，若迁移后仍训练）**训练短测**（part-06 **§8.1.1**）：**loss** 相对起点**稳定下降约 30%～50%** 即判可行性通过并**停止**，**未**在同配置下做多余重复短测
- [ ] （可选，若迁移后仍训练）正式训练阶段：loss/约定指标不明显时已**适当加大 iteration**；若 **>500** step（或 `mig-readme` §5.3 约定值）仍无改善，已按 **part-06 §8.2** 转查**代码与网络**并记录 `mig-report` / `log-error`
- [ ] 部署运行：模型能稳定加载、无异常日志
- [ ] （可选）精度对比：与基线差异在允许范围内
- [ ] （可选）性能评估：p50/p95（或约定指标）与吞吐统计方法一致；**推荐顺序**：先在 **NPU** 完成短测/约定性能并落数，再在 `mig-readme.md` **§2.6** 给出 **GPU/CPU** 训练与推理调用接口（由用户自测并回填 baseline）；baseline **按原生 CPU/GPU 首选**，无 GPU 时**回退 CPU** 并已在 `compare.md` §2.0～2.1、§4 注明
- [ ] **性能评估与精度对比完成后**，已对已完成文档执行一次**统一数据同步更新**（至少 `mig-report` / `compare` / `mig-readme` / `summary` 的关键指标与结论一致）
- [ ] 形成回归结论文档及迁移报告（含问题材料清单，便于复盘）
- [ ] 训练/推理测试完成后，已执行“归档总结收口”：统一汇总迁移操作、迁移环境、可行性测试结论、训练/推理效果
- [ ] `summary.md` 与 `mig-report.md` §9.0 已填写 **当前进程与适配状态（显式快照）**（成功：**明确 baseline 为 CPU 或 GPU**、**选用原因**与原生一致或环境限制、环境、数据集、指标摘要；失败：算子/依赖等勾选）
- [ ] 已执行文档结构整理：删除重复/无效文档、清理缓存与临时文件、统一目录入口与命名
- [ ] **`mig_docs/` 内四份核心文档 + 环境快照**：`mig-report.md` / `mig-readme.md` / `compare.md` 是否已随进度填写，`summary.md` 是否在测试完成后补齐，**`mig_docs/environment.md`** 是否与 part-03 / objectives 一致
- [ ] **任务结束时** 上述交付物（含 **`environment.md`**）是否已与当前状态一致（见下方「规范输出」）

## mig_docs 规范输出（交付物）

- **目录**：迁移**开始**即应存在 **`mig_docs/`**（与 **`log_docs/`**）；若为空，尽快从本 skill **复制** [../mig_docs/](../mig_docs/README.md) 中的 `mig-report.md`、`mig-readme.md`、`compare.md`、`summary.md`、`README.md`、`environment.md` 等模板并随进度填写（`environment.md` 由 agent 按 [../scripts/environment-setup-objectives.md](../scripts/environment-setup-objectives.md) 补全占位节并覆盖更新）。
- **维护**：迁移过程中可阶段性更新；在**性能评估与精度对比完成后**，必须执行一次对已完成文档的**统一数据同步更新**（`mig-report` / `mig-readme` / `compare` / `summary` 关键数据一致）。
- **错误记录**：若出现编译失败、加载失败、精度/性能异常，需同步维护 **`log_docs/log-error.md`**，并与 `mig_docs/` 结论保持一致。
- **归档总结**：在训练/推理测试完成后，必须新增“归档总结”段落，覆盖：迁移操作、迁移环境、可行性测试、网络训练/推理效果、最终结论与后续建议；**须含显式「当前进程与适配状态」快照**（成功：**写明 baseline 实测为 CPU 还是 GPU**、**选用原因**为与原生一致或因机器/环境限制；测试环境；在何数据集上完成性能/精度结论；失败：算子缺失、NPU 依赖缺失等勾选与说明），与 `summary.md` / `mig-report.md` §9.0 对齐。
- **收口清理**：任务收尾时应执行“结构清理”并记录结果：删除重复/过期文档，清理缓存与临时文件（如 `__pycache__/`、`*.pyc`、`*.tmp`、`*.log`），确认目录中仅保留有效交付物。

| 文件 | 必填内容要点 |
|------|----------------|
| **`mig_docs/mig-report.md`** | 元信息、成功标准、**数据集与测试用途摘要**、环境快照、模型/OM 路径、**完整 `atc` 命令**、**代码/配置/依赖变更清单**、算子与后处理变更、验证勾选、风险与回滚、日志路径 |
| **`mig_docs/mig-readme.md`** | 环境准备（§2.4 对齐 [`scripts/environment-setup-objectives.md`](../scripts/environment-setup-objectives.md)；§2.5 **`environment.md`**；依赖、CANN set_env、设备检查）、**§2.6 基线 GPU/CPU 训练与推理调用接口**（NPU 短测/性能落数后补齐）、**数据集与测试用途对照**（§3.1 含**训练短测**说明：loss **30%～50%** 达标即停）、下载方式与过程、数据与预处理（与 IO 契约一致）、**NPU 推理命令与参数表**；若存在 NPU 训练则写训练入口、**§5.3**（正式训练迭代，与短测区分）、与迁移前差异，否则明确「仅推理」 |
| **`mig_docs/compare.md`** | 基线 vs 昇腾环境表、**基线选取与无 GPU 回退 CPU**（§2.1）、**数据集与测试用途**、**测量口径**、精度对比表、Golden 样本摘要、性能对比表（§4 注明实际采用 baseline）、瓶颈与原始日志路径 |
| **归档总结（建议新增 `mig_docs/summary.md` 或并入 `mig-report.md`）** | 迁移全程摘要、**显式快照**（**CPU/GPU baseline**、**选用原因**：原生一致或环境限制）、关键决策、测试结论（训练/推理）、达标性判断、遗留问题与下一步计划 |

**命名约定**：`mig_docs/`、`log_docs/` 交付物与 `log_docs/log-error.md` 使用 **小写 kebab-case**（如 `mig-report.md`、`compare.md`）；目录名小写 snake_case；`skill/part-*.md`、`scripts/*.md` 同风格；经验案例 `YYYYMMDD-标题-slug.md`；模板 `_template.md`；仓库入口 `SKILL.md`、各目录 `README.md` 保持大写；总览 `workflow.md`。

**对话中的输出规范**（除写文件外，回复正文应包含）：

1. 说明四份核心文档与 **`mig_docs/environment.md`** 是否已创建/更新及**相对仓库根路径**（例如 `mig_docs/mig-report.md`），并说明 `log_docs/log-error.md` 本轮是否更新；若有 **log-error 闭环**，说明是否已同步 [skill 经验仓](experience/README.md)（见 [part-11](part-11-experience-repository.md)）。
2. 用简短摘要覆盖：`mig-report` 中的主要变更行数或关键文件列表；`compare` 中的达标结论一行话。
3. 若用户未指定路径，默认建议：项目根目录下的 `mig_docs/`。

## 输出格式（要求 agent 按以下结构输出）

最终回复建议包含：

1) 一段“迁移结论/下一步”（若 **MANUAL_STOP**，结论须为「暂停自动化，待手动项完成」）  
2) 迁移步骤清单（Checklist）  
3) **4.0.3 适配判定**（AUTO / MANUAL_STOP / UNKNOWN）一行结论；若为 MANUAL_STOP，附**手动需求清单**  
4) 环境快照路径与状态（**`mig_docs/environment.md`**：已读 / 本次已更新）与本机环境检测结果、执行策略（直接测试 / 仅输出环境目标落地方案与待补齐项）  
5) **`mig_docs/` 交付状态**：本轮创建/更新了哪些文件；四份核心文档与 **`environment.md`** 是否已从 skill 复制/生成并按阶段填写  
6) **`log_docs/` 状态**：`log_docs/log-error.md` 是否创建/更新；若未更新需说明原因（例如本轮无失败）  
7) 可执行的命令（命令模板 + 已知参数填充 + 待确认参数列表；**MANUAL_STOP** 时不应包含误导性的 `atc` 完整执行链）  
8) 环境信息快照表（[part-03-environment.md](part-03-environment.md) §4.2）与产物命名/路径说明  
9) 精度/性能验证计划（可选执行项需标注触发条件；含 Golden 样本与全量指标；**推荐测量顺序**见 [part-06](part-06-performance-accuracy.md) §7.0 与 `compare.md` §2.0：先 **NPU** 落数，再经 `mig-readme.md` §2.6 补 **GPU/CPU** baseline；性能结论须注明 baseline：**原生首选 CPU 或 GPU**；**无 GPU 时回退 CPU** 须在 `compare.md` 写明）  
10) **文档数据同步更新结果**：在性能/精度完成后，已对 mig-report / mig-readme / compare / summary 做统一回填与一致性校验
11) 风险点与回滚策略（详见 [part-07-risk-rollback.md](part-07-risk-rollback.md))
12) 归档总结：迁移操作、迁移环境、可行性测试、训练/推理效果与最终结论（建议落盘到 `mig_docs/summary.md` 或 `mig-report.md`）；**须含显式当前进程快照**（成功时：**CPU/GPU baseline 与选用原因**、环境、数据集与指标摘要；失败时的失败类型勾选与阻塞说明）
13) 收口清理结果：本轮删除了哪些冗余文档/缓存文件；若无可删项需明确“已检查，无冗余”  
14) **经验仓状态**（若本轮有已闭环 `log-error`）：是否已在 `skill/experience/cases/` 新增条目并更新 `skill/experience/README.md` 索引；无则写「不适用」

**仅“检查当前 NPU 适配情况”时的简化输出**：

- 从 [part-03](part-03-environment.md) 直接执行并输出：`environment.md` 状态、沙箱内/外检测、4.0.3 判定（AUTO/MANUAL_STOP/UNKNOWN）、待补齐项。
- **不进入 part-07、part-08**；回复中明确“本次为适配状态检查路径，未执行完整迁移链路”。
