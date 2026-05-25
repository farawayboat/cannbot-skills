# 分册 8：命令模板

> agent 需要按 CANN 版本替换参数。

说明：昇腾/ATC/编译器参数会随 CANN 版本与工具链变化。agent 在给出最终命令前，应先让用户确认 `CANN/atc` 版本（或从 `atc --version` 推断），并只在确定的参数上写死，其余用占位符。

## 环境验证

```text
# 0) 若在沙箱中，先做沙箱内检测；失败再到沙箱外复检
# （以下命令在两侧保持一致，便于对比）

# 设备是否可见（以系统命令为准；不同安装包可能有等价命令）
npu-smi info

# 验证 atc 存在与版本
atc --version

# Python 与关键依赖自检（示例）
python --version
python -c "import numpy; print('numpy ok')"
```

建议输出两组结果：`sandbox_in` 与 `sandbox_out`，并给出最终采信结论（例如“沙箱受限，宿主机可用”）。

**注意**：在 Cursor/CI 等**沙箱或受限会话**里，`npu-smi info` 与 `atc --version` **常出现无输出、命令找不到或偶发失败**；此时**不代表**宿主机未安装驱动或 CANN。应在本机终端（**沙箱外**）重复上述命令，并与 [part-03-environment.md](part-03-environment.md) §4.0.1 **阶段 B** 一致地记录两侧结果。

## 环境准备目标（与 `environment.md` 对齐）

> **本分册不重复** [`scripts/environment-setup-objectives.md`](../scripts/environment-setup-objectives.md) 中的目标条目；环境门禁与快照结构见 [part-03-environment.md](part-03-environment.md) §4.0、[mig_docs/environment.md](../mig_docs/environment.md)。

### 与交付文档的交叉引用

- **数据根目录 / 短测冒烟路径**：与目标仓库 [`mig_docs/mig-readme.md`](../mig_docs/mig-readme.md) **§3.1**「本地路径」对齐；下载与解压过程写在同文件 **§3.2**。
- **环境快照 `environment.md`**：与 **§2.5** 及 [`mig_docs/mig-report.md`](../mig_docs/mig-report.md) §2.1（数据集摘要）一致。
- **操作目标清单（无命令）**：[`scripts/environment-setup-objectives.md`](../scripts/environment-setup-objectives.md)。

## 编译：ONNX -> OM（示例模板）

```text
atc --model="<path/to/model.onnx>" \
  --framework=<ONNX_framework_id> \
  --output="<path/to/output_dir>" \
  --input_format=<NCHW_or_NHWC> \
  --input_shape="<input_name>:<shape>" \
  --soc_version="<target_soc>" \
  --precision=<FP16_or_INT8>
```

若启用 INT8 量化/校准，agent 需要补上与你的 CANN 版本匹配的 `calib/quant` 参数，并明确“这些参数来自哪里”（例如配置文件路径、量化策略文件）。

## 编译：MindIR -> OM（示例模板）

```text
atc --model="<path/to/model.mindir>" \
  --framework=<MINDIR_framework_id> \
  --output="<path/to/output_dir>" \
  --soc_version="<target_soc>" \
  --precision=<FP16_or_INT8>
```

## 部署/基准测试（示例模板）

```text
# 具体工具/入口取决于你使用的推理框架（StreamManager / 推理样例 / 自研）
# agent 应根据当前工程选择“可复现”的基准命令与日志路径。
benchmark_app --model="<path/to/model.om>" --input="<path/to/input>" --batch_size=<N>
```

**交叉引用**：`--input` 或数据根路径须与 [`mig_docs/mig-readme.md`](../mig_docs/mig-readme.md) **§3.1**（推理/全量评测所用数据集）一致；精度与性能对比表填写 [`compare.md`](../mig_docs/compare.md) **§2.4**。

## 失败日志与修复记录（推荐模板）

```text
# 1) 保留关键错误片段到 log_docs（Linux 示例）
mkdir -p log_docs
{ your_command_here; } > log_docs/last_run.log 2>&1

# 2) 在 log_docs/log-error.md 追加“问题标题 + 命令 + 关键报错 + 结论”
# （可手工编辑；也可由 agent 按模板补齐）
```

要求：当编译失败、加载失败、精度异常、性能不达标时，最终回复中应明确指出对应的 `log_docs/log-error.md` 是否已更新。
