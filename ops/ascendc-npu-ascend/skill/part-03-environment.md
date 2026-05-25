# 分册 3：准备环境并验证（含 4.0 门禁）

> 对应主流程 §4。**在执行任何 `atc` 或推理测试前必须先完成 §4.0。**

让 agent 按下面顺序做环境检查，并把命令与关键结果回填到最终输出里。

## 4.0.0 快速检查路径（仅“检查当前 NPU 适配情况”时）

当用户明确要求“**检查当前 NPU 适配情况**”（而非完整迁移）时，流程从本分册直接开始，并遵循：

- 仅执行本分册的门禁、环境检测、适配判定与结论输出（`environment.md`、AUTO/MANUAL_STOP/UNKNOWN、待补齐项）。
- **不进入 part-07 与 part-08**（不展开风险回滚分册、不进入命令模板分册流程）。
- 该路径输出以“当前是否可适配/可执行下一步”为目标，不要求进入完整编译、性能与对比闭环。

## 4.0 环境与依赖门禁：`environment.md` → README/requirements → 判定（必须作为环境步骤起点）

在**执行任何**编译（`atc`）或推理测试命令之前，agent 必须按**下列顺序**完成门禁；**不得跳过**「`environment.md`」与「文档/依赖适配判定」。

### 4.0.1 第一步：检测并生成/更新 `environment.md`（机器快照）

目标：把本机 Ascend/CANN、驱动侧可见性、`atc`、Python/venv 等**可观测事实**写入快照文件，作为后续对比基线。

在具备沙箱执行能力的场景下，环境检测必须采用“**先沙箱内、后沙箱外**”的双阶段策略：

- **阶段 A（沙箱内检测）**：先在当前沙箱执行 **`npu-smi info`**、**`atc --version`**（及 `atc` 是否在 PATH）、Python/依赖检查，记录结果与限制信息。
- **阶段 B（沙箱外检测）**：若沙箱内出现下列任一情况，**必须**切换到沙箱外（宿主机 / 本机真实终端，非受限会话）用**同一组命令**复检后再写入结论，**不得**仅凭沙箱内一次失败认定机器无 NPU 或无 CANN：
  - **`npu-smi info`** 无设备信息、输出为空、报错，或**有时能读到、有时读不到**等不稳定表现；
  - **`atc --version`** 或 `which atc` / `where atc` **检测不到**版本、路径或命令不存在；
  - 其它明显属于「受限环境不可见硬件/系统路径」的迹象。
- **结果采信原则**：`environment.md` 中需同时记录“沙箱内结果”和“沙箱外结果”；最终判定以**可直接用于目标部署环境**的一侧结果为准，并注明原因。
- **安全边界**：沙箱外仅执行只读检测命令（版本/可见性/路径检查），不在未授权情况下执行破坏性系统变更。

- **迁移适配开始时（最先执行）**：检查项目根下是否存在 **`log_docs/`** 与 **`mig_docs/`**；若不存在则**创建空目录**（具体创建方式随宿主操作系统与团队规范而定，此处不规定命令）。**不**要求此时已放入 `mig-report.md` 等模板文件；目录可先空，仅保证路径存在。
- **路径约定**：
  - **`mig_docs/environment.md`**：环境快照**固定写入此路径**（与 [`scripts/environment-setup-objectives.md`](../scripts/environment-setup-objectives.md) 所列目标一致）。若已存在则**先读取**作为事实来源；迁移过程中应**持续更新** `mig-report.md`、`mig-readme.md`、`compare.md` 与 `environment.md`；需刷新快照时重新检测并**覆盖更新**。
  - **`log_docs/`**：用于过程性记录（如 **`log_docs/log-error.md`** 等）；与 `mig_docs/` 分工明确，避免混放。
  - 若历史遗留 **`Log_docs/`**（旧目录名）：将 `log-error.md` 等有效内容迁入 **`log_docs/`** 后删除旧目录。
  - 若历史遗留 **`log_docs/env.md`**、**`mig_docs/env.md`** 或错误命名的 **`env.md.exe`** 等：将有效内容**合并入** `mig_docs/environment.md`（去重后）并注明迁移日期，**删除**旧文件与误用扩展名；避免两套快照并存或触发二进制合规扫描。
- **推荐操作**：将本 skill 的 [../scripts/environment-setup-objectives.md](../scripts/environment-setup-objectives.md) **并入目标工程的迁移说明或内部 Runbook**，由 agent / 维护者按其中**操作目标**逐项落实，并把证据写入 **`mig_docs/environment.md`**（结构见 [../mig_docs/environment.md](../mig_docs/environment.md) 占位骨架）。**不**在本分册规定具体 shell / PowerShell 命令；若需命令级参考，见 [part-08-commands.md](part-08-commands.md) 与官方 CANN 文档。

**落盘摘要**：环境快照**始终**使用 **`mig_docs/environment.md`**；与 **`log_docs/`** 分工不变。

### 4.0.2 第二步：阅读「网络模型/工程」文档与依赖声明（适配性输入）

在已有 `environment.md` 机器快照后，agent 必须**阅读并摘录**目标工程中至少下列来源（按存在性逐项处理，不存在的注明 N/A）：

- **README / README.md / docs 中安装说明**：声明的 Python 版本、操作系统、CUDA/GPU 依赖、是否提及 CANN/昇腾版本或官方样例链接。
- **依赖文件**：`requirements.txt`、`requirements-*.txt`、`environment.yml` / `conda-lock`、`pyproject.toml` / `setup.cfg`、`Pipfile`、`Dockerfile` / `docker-compose.yml` 中的 Python 与关键包版本约束。
- **模型侧说明**：若单独有 `model/README`、论文复现脚本说明，一并核对与主 README 是否冲突。

摘录输出应能回答：**工程期望的 Python/框架版本区间**、**是否与仅 GPU/CUDA 强绑定**、**文档是否要求特定 CANN/驱动/芯片工具链版本**。

### 4.0.3 第三步：适配性判定与「停止线」（在配置环境前分支）

将 **4.0.1 的 `environment.md` 事实**与 **4.0.2 的文档/依赖声明**对照，按下表判定（须在对话与 `environment.md` 的「依赖与文档适配」节或 `mig-report.md` 环境部分中**写清结论**）：

| 判定结果 | 含义 | agent 动作 |
|----------|------|------------|
| **AUTO** | 差距仅体现在：缺虚拟环境、缺可通过 `pip`（或项目文档允许的等价方式）安装的 Python 包；`environment.md` 中 `npu-smi`/`atc` 已满足或用户确认本机 CANN 无需更换 | **继续**：按 **4.2** 与 [`scripts/environment-setup-objectives.md`](../scripts/environment-setup-objectives.md) 落实 venv、依赖安装、CANN 环境加载与自检，更新 `environment.md` 后进入 4.1。 |
| **MANUAL_STOP** | 任一成立：文档/官方要求与当前机上的 **CANN 主版本**、**驱动**、**Ascend Toolkit 安装包**不一致且需**重新下载/离线安装**；目标 **SoC/芯片** 与当前 `atc`/工具链目标不匹配需换套件；操作系统或 glibc 等**不满足文档硬门槛**；README 要求使用**仅官方容器/特定镜像**且当前无法复现 | **停止自动化配置**：不要执行 `atc` 或大规模 pip 强行覆盖系统栈。输出**「手动需求清单」**（逐项：需下载的安装包名称或文档链接、目标版本号、芯片型号、驱动与 CANN 对应关系、建议安装顺序），并明确「待用户完成后再从 4.0.1 重新刷新 `environment.md` 继续」。 |
| **UNKNOWN** | 关键信息缺失（例如未写明 CANN 版本、多份 README 冲突） | **先提问或标注假设**；在假设未确认前，默认按 **MANUAL_STOP** 处理与 CANN/驱动相关的危险操作（不擅自替用户升级系统级 Ascend 套件）。 |

**须写入记录**：在 `environment.md` 末尾追加「## 依赖与 README/requirements 适配判定」（可参考 [../mig_docs/environment.md](../mig_docs/environment.md) 占位骨架），包含：摘录要点、上表判定（AUTO / MANUAL_STOP / UNKNOWN）、若为 MANUAL_STOP 则完整「手动需求清单」。

### 4.0.4 仅当判定为 AUTO 时

方可进入 **4.1** 的「可直接执行测试」路径与 **4.2** 的环境目标落地（含 venv 创建与依赖安装）。若判定为 **MANUAL_STOP**，本节与后续编译步骤**暂停**，直至用户完成手动项并刷新环境快照。

其后按常规项核对（可与 `environment.md` 对照）：

1. GPU/NPU 驱动可见性：使用 `npu-smi` 或等价命令检查设备
2. 编译工具可用性：确认 `atc` 存在且版本正确
3. 运行时库路径/环境变量就绪（以 CANN 安装说明为准）

## 4.1 本机环境检测与执行策略（先判断能不能“直接测”）

让 agent 在给测试命令前，先输出“检测结论 + 执行策略”：

- 必检项：`npu-smi info`、`atc --version`、Python 版本、关键依赖可导入、数据集路径是否存在（**在沙箱内若上述两条检测不到信息，一律到沙箱外复检**，见上 §4.0.1 阶段 B）
- 可选项：推理框架 CLI 可用性（如 `benchmark_app --help`）、容器运行状态（若用户使用容器）
- 沙箱策略（若适用）：
  - 先给出“沙箱内检测结论”；若 **`npu-smi info` / `atc --version` 检测不到或不稳定**，必须再给出“沙箱外复检结论”（同一组命令）
  - 若沙箱内 FAIL 但沙箱外 PASS：标注为“**沙箱限制，不等同于宿主环境缺失**”
  - 若沙箱内/外均 FAIL：按真实缺失处理，进入补齐清单或 MANUAL_STOP 评估
- 判定规则：
  - 满足 NPU/ATC/依赖/数据四类前置条件 -> **可直接执行测试**
  - 任一关键前置条件缺失 -> **不直接执行测试，改为输出环境目标清单落地方案 + 待补齐清单**
- 输出格式建议：`检测项 | 沙箱内结果 | 沙箱外结果 | 最终判定 | 影响 | 建议动作`

## 4.2 环境准备落地（必须给出方案，不强制可执行脚本）

让 agent 在迁移方案中**对齐**本 skill 的 [../scripts/environment-setup-objectives.md](../scripts/environment-setup-objectives.md)，写明如何逐项达成目标（已完成 / 待用户 / 阻塞原因），并把可观测结果写入 **`mig_docs/environment.md`**。

- **与 4.0.3 的衔接**：判定为 **AUTO** 时，应覆盖目标清单中的：venv 或等价隔离环境、按 README/requirements 的依赖安装、CANN 环境加载、**`npu-smi`/`atc --version`** 与关键依赖自检、（若适用）与 `mig-readme` §3.1 对齐的数据路径核对。判定为 **MANUAL_STOP** 时：**不宣称环境已可编译**；仍可按目标清单做**只读检测**并刷新 `environment.md`，在文档中指向「手动需求清单」。
- **输出要求**：在对话或 `mig-report` 环境章节中给出**自检结论表**（项 → 沙箱内/外 → 采信结论 → 下一步类别）；**不**在本节粘贴冗长可执行命令块。
- 若用户未授权在本机执行任何操作，agent 仅输出目标清单落实计划与待用户动作，不擅自代跑。

环境信息快照（建议写入迁移报告，便于复现与排障）：

| 项 | 值 |
|---|---|
| 机器/板卡型号 | |
| `npu-smi` 关键信息（驱动/设备） | |
| CANN / `atc --version` | |
| 推理运行时版本（若与编译分离） | |
| 目标 `soc_version` 与依据 | |

## 关联索引

- **交付物与对话输出**：[part-09-checklist-deliverables-output.md](part-09-checklist-deliverables-output.md)
- **错误记录**：`log_docs/log-error.md`（见 [log_docs/README.md](../log_docs/README.md)）
- **已闭环经验沉淀**：[part-11-experience-repository.md](part-11-experience-repository.md)、[experience/README.md](experience/README.md)
- **命令与数据路径模板**：[part-08-commands.md](part-08-commands.md)
