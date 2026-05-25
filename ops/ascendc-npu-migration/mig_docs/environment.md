# 环境快照（environment.md）

> 本仓库内为**占位骨架**（便于复制到目标工程）；实际内容由 agent / 维护者按 [../scripts/environment-setup-objectives.md](../scripts/environment-setup-objectives.md) 与 [../skill/part-03-environment.md](../skill/part-03-environment.md) §4.0～4.2 填写并**覆盖更新**。将「元信息」「Ascend / CANN」「Python」「设备与 atc 原始输出」等节补齐；**勿提交敏感信息**。

## 元信息

- **generated_at**: （ISO 或本地时间）
- **check_summary**: PASS=… FAIL=…
- **set_env**: `（set_env.sh / set_env.ps1 路径，未加载写「未加载」）`
- **requirements**: `（实际使用的 requirements 路径）`
- **venv_dir**: `（如 .venv）`
- **data_dir**: `（可选，与 mig-readme §3.1/§3.2 对齐时填写）`

## Ascend / CANN（set_env 后）

- **ASCEND_TOOLKIT_HOME**: `…`
- **ASCEND_INSTALL_PATH**: `…`

## Python

- **system_python**: `…`
- **venv_python**: `…`

## 设备可见性（原始输出，可含沙箱内/外对照）

```text
（粘贴 npu-smi info 或等价只读检测的完整输出；若做过沙箱外复检，分别标注）
```

## atc --version（原始输出）

```text
（粘贴 atc --version 完整输出）
```

## 依赖与 README/requirements 适配判定（agent 在 4.0.2～4.0.3 填写）

- **readme_python_hint**: （README 声明的 Python / OS / CUDA 等要点）
- **requirements_notable_pins**: （关键包及版本约束摘录）
- **文档是否声明 CANN/驱动版本**: （有则摘录；无则写「未声明」）
- **与 environment.md 机器事实对比摘要**: （一两句话：一致 / 冲突点）
- **判定**: **AUTO** | **MANUAL_STOP** | **UNKNOWN**
- **手动需求清单**（仅当 MANUAL_STOP）：逐项列出需用户下载/安装的驱动、CANN、Toolkit 版本、官方文档或包名、建议顺序；**勿在此阶段继续给出可执行的 `atc` 全链路命令**。
