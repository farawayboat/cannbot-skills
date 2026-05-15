# 环境准备操作目标（原 Linux / Windows 脚本合并说明）

> 本文件替代已移除的 `setup_ascend_env.sh` 与 `setup_ascend_env.ps1`：**只约定要达成什么**，不规定具体 shell / PowerShell 命令；由 agent 或工程维护者按目标组织自检与落盘。

## 适用范围

- 与 skill **part-03** §4.0 门禁、`mig_docs/environment.md.example` 结构一致。
- 与 `mig_docs/Mig_Readme.md` **§3.1** 中声明的数据根目录、短测/冒烟路径对齐；**数据路径约定**见该节，此处仅要求「自检结论与文档互链」。

## 操作目标（逐项完成并记入 `mig_docs/environment.md`）

1. **目录就绪**：在仓库根下存在 **`Log_docs/`** 与 **`mig_docs/`**（用于错误记录与环境快照）。
2. **Python 与依赖**：按工程 **README / requirements（或等价清单）** 准备可复现场景（如 venv/conda），使训练或推理所需依赖在目标解释器下可用。
3. **CANN / 昇腾工具链环境**：按官方安装说明加载 Ascend 环境变量，使 **Toolkit 路径、运行时路径** 与文档要求一致。
4. **设备与编译工具可见性**：完成 **NPU 设备信息**与 **`atc` 版本/可见性** 的观测；若在 IDE/沙箱内不可靠，须在**沙箱外**重复同等观测并采信可部署侧结论（写入 `environment.md` 对应小节）。
5. **关键依赖可导入**：对迁移所需 Python 包做导入或等价自检，结果记入快照或 `Log_error`。
6. **数据路径（若适用）**：对 **§3.1** 中与短测/冒烟/数据就绪自检相关的本地路径做**存在性与可读性**层面的核对，结论与 `Mig_Readme` 互链。
7. **生成或刷新 `mig_docs/environment.md`**：按 `mig_docs/environment.md.example` 补齐元信息、原始输出节与 **「依赖与 README/requirements 适配判定」**；与 part-03 **4.0.3** 判定（AUTO / MANUAL_STOP / UNKNOWN）一致。
8. **异常与缺口**：失败项写入 **`Log_docs/Log_error.md`**，并在对话或报告中给出**下一步类别**（例如：需用户安装驱动/CANN、需调整路径、需网络权限），**不写死具体安装命令**。

## 与交付文档的对应关系

| 主题 | 文档位置 |
|------|-----------|
| 门禁顺序与判定 | [skill/part-03-environment.md](../skill/part-03-environment.md) §4.0～4.0.3 |
| 环境快照模板 | [mig_docs/environment.md.example](../mig_docs/environment.md.example) |
| 数据集路径与下载说明 | [mig_docs/Mig_Readme.md](../mig_docs/Mig_Readme.md) §3.1、§3.2 |
| 设备/atc 等命令级模板（若需要） | [skill/part-08-commands.md](../skill/part-08-commands.md)（与本分册分工：part-08 偏命令示例，**本分册只定目标**） |
