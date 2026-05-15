# 迁移后训练与推理说明（Mig_Readme）

> 用途：说明**迁移完成后**如何在当前仓库/环境中做**训练（若适用）与推理**，便于他人按文档复现。  
> 若本项目仅推理、不涉及 NPU 训练，删除或标注「不适用」对应章节即可。

## 1. 适用范围

- **仓库路径**：
- **推理入口**：（脚本路径或命令）
- **训练入口**：（如有；无则写「本项目不在昇腾上训练」）

## 2. 环境准备

### 2.1 依赖安装

```bash
# 示例：按项目实际修改
# pip install -r requirements.txt
```

### 2.2 昇腾/CANN 环境变量

> 以当前 CANN 安装文档为准，下列仅为占位。

```bash
# source <CANN_INSTALL_PATH>/set_env.sh
# 或项目内自定义 env 脚本路径：
```

### 2.3 设备检查

在 **IDE/沙箱** 内执行时，`npu-smi info` 与 `atc --version` **可能检测不到设备或版本**（无输出、命令不存在、偶发失败）；**须在本机终端（沙箱外）用同一命令复检**后再认定环境是否就绪，并写入 `mig_docs/env.md`（与 skill **part-03** §4.0.1 阶段 B 一致）。

```bash
npu-smi info
# atc --version   # 仅编译机需要
```

### 2.4 一键环境配置脚本（建议）

```bash
# Linux（示例，按实际路径调整）
# bash scripts/setup_ascend_env.sh \
#   --cann-env /usr/local/Ascend/ascend-toolkit/set_env.sh \
#   --requirements requirements.txt \
#   --data-dir /path/to/data \
#   --venv-dir .venv

# Windows PowerShell（示例，按实际路径调整）
# powershell -ExecutionPolicy Bypass -File scripts/setup_ascend_env.ps1 `
#   -CannEnv "C:\Ascend\ascend-toolkit\set_env.ps1" `
#   -Requirements "requirements.txt" `
#   -DataDir "D:\path\to\data" `
#   -VenvPath ".venv"
```

> 建议在脚本中包含：虚拟环境创建与依赖安装、CANN 环境加载、`npu-smi`/`atc --version`/Python 依赖自检，并输出通过/失败（PASS/FAIL）。

**交叉引用**：`--data-dir` / `-DataDir` 应指向 **§3.1 数据集对照表**中与「短测 / 冒烟 / 数据就绪自检」对应行的**本地路径**（或经团队约定的上级目录，并在 §3.1 注明映射关系）。脚本说明见仓库 [`scripts/setup_ascend_env.sh`](../scripts/setup_ascend_env.sh) / [`setup_ascend_env.ps1`](../scripts/setup_ascend_env.ps1) 头部注释；命令模板见 skill 分册 [part-08-commands.md](../skill/part-08-commands.md)。

### 2.5 环境快照 `env.md`（推荐）

- **路径**：固定为 **`mig_docs/env.md`**。迁移开始时应已存在 **`mig_docs/`** 与 **`Log_docs/`**（无则创建；一键脚本运行时会自动创建）。
- **维护**：由 `scripts/setup_ascend_env.ps1` / `setup_ascend_env.sh` 或 agent 按模板维护；迁移过程中应**随环境变化持续更新**（无文件或 `-RefreshEnvMd` / `--refresh-env-md` 时写入）。
- **历史 `Log_docs/env.md`**：若存在旧快照，应合并入 `mig_docs/env.md` 后避免双份并存。
- **已有快照文件**：脚本会先**读取预览**，默认不覆盖；需刷新时使用 `-RefreshEnvMd` / `--refresh-env-md`。

### 2.6 基线侧 GPU / CPU 训练与推理调用接口（在 NPU 短测与性能数据就绪后补齐）

> **填写时机（推荐）**：**短测、冒烟、约定性能路径**已在**昇腾 NPU** 跑通并写入 [`Compare.md`](Compare.md)（至少 NPU 列或等价日志）之后，在本节给出原生栈上的**可复现入口**，供用户在他机或另一虚拟环境自行执行 CPU/GPU baseline，再回填 `Compare.md` 基线列。  
> **目的**：与 **§4～§5** 的 NPU 推理/训练说明对称，专门承载「非昇腾」基线命令，避免与 OM 推理混在同一小节难以检索。

| 场景 | 设备 | 入口（脚本或命令） | 关键参数（如 `--device`、`CUDA_VISIBLE_DEVICES`、batch、权重路径） | 与 §3.1 哪一行数据集对齐 | 备注 |
|------|------|-------------------|---------------------------------------------------------------------|---------------------------|------|
| 推理 baseline | GPU | | | | |
| 推理 baseline | CPU | | | | |
| 训练 baseline（若适用） | GPU | | | | |
| 训练 baseline（若适用） | CPU | | | | |

- **环境**：GPU/CPU 栈的 conda/venv、框架版本（与 `Compare.md` §2.1 一致处请互链）。  
- **与 Golden**：同一固定输入时，建议先落 NPU 输出，再由用户按上表在 GPU/CPU 补跑基线，误差阈值见 `Compare.md` §3.1。

## 3. 数据与预处理

**交叉引用**：

- 一键脚本中的 `--data-dir` / `-DataDir`：见上文 **§2.4 一键环境配置脚本**；须与本章 **§3.1** 表中「本地路径」对齐（或写明相对关系）。  
- **基线 GPU/CPU 调用**：见 **§2.6**（在 NPU 短测/性能数据就绪后补齐；由用户自行执行）。
- 迁移报告中的数据集摘要：见 [`Mig_report.md`](Mig_report.md) §2.1。
- 精度/性能表中的数据集列：见 [`Compare.md`](Compare.md) §2.4。
- 命令与自检模板：见 skill [part-08-commands.md](../skill/part-08-commands.md)。

### 3.1 数据集与测试用途对照（必填）

说明**分别在哪个数据集上**完成短测、冒烟、训练与推理；若某类测试与另一项共用同一数据集，须写明「与 xxx 相同」并给出唯一数据源标识（名称、版本、校验和）。

| 测试类型 | 使用的数据集 | 子集/规模（如样本数、划分） | 与基线/全量是否一致 | 本地路径（相对仓库根或绝对路径） |
|----------|----------------|-----------------------------|----------------------|-------------------------------------|
| **短测** | **推理向**：最小可编译/最小前向（如 1～3 样本）。**训练向（若适用）**：少 step/短子集上观测 **loss** 是否**稳定明显下降约 30%～50%**（相对短测起点）；**达到即判定可行性通过并停止本阶段短测**，不重复多轮（见 skill **part-06 §8.1.1**、**part-02 §3.4**） | | | |
| **冒烟测试**（推理 smoke：跑通、shape/无 NaN） | | | | |
| **Golden / 数值对齐**（若单独数据集） | | | | |
| **全量精度 / 性能评测** | | | | |
| **INT8 校准**（若适用） | | | | |
| **训练**（若适用） | | | | |
| **推理（线上/验收口径）** | | | | |

- **训练数据**：（路径、格式、划分；与上表「训练」行一致）
- **推理输入**：（尺寸、NCHW/NHWC、归一化参数；须与 `Mig_report.md` 中 IO 契约一致；与上表「推理」行一致）
- **INT8 校准集**：（若适用；与上表「INT8 校准」行一致）

### 3.2 数据集获取方式与下载过程（必填）

按实际来源填写其一或多项；无公开链接时写「内网/需权限」并给出申请入口或对接人（勿写账号密码）。

- **官方名称 / 版本 / 许可证**：
- **下载入口**：（官网、论文附录、Hugging Face、ModelScope、Kaggle、企业内部对象存储等 URL 或文档章节）
- **推荐下载方式**：
  - **浏览器**：步骤摘要（注册、同意协议、获取直链等）
  - **命令行**：（示例，按项目替换）

```bash
# 示例：wget / curl / huggingface-cli / git lfs 等，二选一或组合
# wget -O <local_archive> "<download_url>"
# huggingface-cli download <repo_id> --local-dir ./data/<name>
```

- **校验**：（可选但强烈建议）`sha256sum` / `certutil -hashfile` 等与官方公布校验值比对
- **解压与目录结构**：（解压命令、期望得到的顶层目录名）
- **与代码/脚本的对接**：环境变量名或配置文件键（如 `DATA_ROOT=`）；若推理/训练命令使用 `--input` 或数据根目录，须与 **§3.1** 一致。
- **与一键脚本 `setup_ascend_env`**：`--data-dir` / `-DataDir` 仅做**目录存在性**自检；取值应与 **§3.1** 中用于环境自检或冒烟的数据路径一致（见脚本头部注释：[setup_ascend_env.sh](../scripts/setup_ascend_env.sh)、[setup_ascend_env.ps1](../scripts/setup_ascend_env.ps1)）。
- **脱敏说明**：若不能提交真实路径，写占位规则与团队内约定路径

## 4. 推理（部署后）

### 4.1 一键命令

```bash
# 示例：替换为实际命令
# python infer_ascend.py --model <path/to/model.om> --input <path>
```

### 4.2 参数说明

| 参数 | 含义 | 默认值 |
|------|------|--------|
| | | |

### 4.3 OM / 模型路径

- 生产/测试使用的 OM 路径：
- 与 `Mig_report.md` 中产物版本对应关系：

## 5. 训练（若在昇腾或混合环境训练）

> 若无训练，本节可写：**本项目推理部署在昇腾，训练仍在 GPU/CPU，见原训练文档。**

### 5.1 启动命令

```bash
# 示例
```

### 5.2 与迁移前差异

- 分布式/单卡策略：
- 精度策略（AMP/FP16）：
- checkpoint 与导出到 OM 的流程：

### 5.3 训练迭代策略与「步数不够 vs 代码/网络问题」（推荐默认）

> **与训练短测区分**：**part-06 §8.1.1** 的**训练短测**以 **loss** 相对起点**稳定下降约 30%～50%** 为可行性通过并**即停**，**禁止**同配置下多余重复短测。**本节**仅针对**正式训练**仍长期不明显改善时的加 **iteration** 与 **>500** 步排查；勿用本节对「已通过短测」再堆短跑。

与 skill [part-06-performance-accuracy.md](../skill/part-06-performance-accuracy.md) **§8.2** 一致，可按项目改写数值与指标名：

1. **loss 或其它约定指标改善不明显时**：在资源允许下**适当增大 iteration**（或 epoch / `max_steps`），并记录每次调整与 tensorboard/日志路径。  
2. **若累计 iteration（或等价总优化步）> 500 仍无明显效果**：按默认准则视为**高概率模型/网络或训练代码问题**，应**检查并修复代码**（数据与标签、loss、学习率、网络 head、NPU 相关替换层等），而非继续盲目加步数；结论记入 `Mig_report.md` / `Log_docs/Log_error.md`。

**本项目约定**（可覆盖上条默认）：

- 实际采用的「无明显改善」判定指标：（如验证 loss / mAP / …）  
- 实际累计步数上限或等价阈值：（若与 500 不同请写明）  
- 相关训练命令与日志路径：

## 6. 常见问题

| 现象 | 可能原因 | 处理 |
|------|----------|------|
| 加载 OM 失败 | 运行时与编译 CANN 版本不一致 | 对齐版本或重编 OM |
| 输出与基线不一致 | 预处理或输出头接错 | 对照 Mig_report IO 与 Golden 样本 |
| INT8 精度差 | 校准集或预处理不一致 | 重校或改量化配置 |
| 训练已加大 iteration 仍 loss/指标不动 | 步数已 >500（或本项目 §5.3 约定阈值）仍无改善 | 按 §5.3 转查模型与代码；见 `Log_error` |

## 7. 可选测试策略（由本机检测结果决定）

- **可直接执行**：NPU/ATC/依赖/数据均已就绪，按第 4～5 节直接跑推理或训练 smoke。
- **暂不执行**：任一前置条件缺失，先运行一键环境脚本并补齐缺口，再执行测试。
- **建议记录**：在 `Mig_report.md` 中附上检测结果表（检测项、通过/失败、补齐动作）。

## 8. 相关文档

- [Mig_report.md](Mig_report.md) — 迁移变更与产物
- [Compare.md](Compare.md) — 精度与性能对比
- [Summary.md](Summary.md) — 测试完成后归档总结

## 9. 测试后归档指引（交接必读）

- 训练/推理测试完成后，将最终结论回填到 `Mig_report.md` 的“归档总结”章节。
- 若本项目仅推理，请在归档中明确“训练不适用”的原因与替代验证方式。
- 将可直接复现的最终命令、模型版本、数据版本固定到文档，避免口头交接。
- 若存在异常或回滚，确保 `Log_docs/Log_error.md` 与归档结论一致。
