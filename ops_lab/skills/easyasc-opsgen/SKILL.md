---
name: easyasc-opsgen
description: 使用子目录 easyasc/ 内的 EasyAsc 工程，按「PyTorch 参考脚本 → easyasc Python DSL 算子 → 下沉 AscendC（C++ Kernel）」路径生成并校验算子。触发：easyasc、PyTorch 转算子、DSL kernel、OpExec、AscendC 代码生成、A5/A2、simulator、ASCEND_HOME_PATH、shape_bindings。
---

# EasyAsc：从 PyTorch 到 AscendC 的算子生成技能

## 目录约定

本技能根目录（`easyasc-opsgen/`）**仅保留** `SKILL.md`。  
**其余全部工程文件**（包、kernel、文档、Agent 指引等）均在子目录 **`easyasc/`** 下：

```
easyasc-opsgen/
├── SKILL.md                    # 本文件（技能说明）
└── easyasc/                    # EasyAsc 工程根（PYTHONPATH、工作目录均以此为准）
    ├── easyasc/                # Python 包：import easyasc.a5 / easyasc.a2
    ├── kernels/
    ├── agent/
    ├── doc/、doc_cn/
    ├── AGENTS.md、README.md …
    └── …
```

下文凡未写绝对路径的，均相对于 **`easyasc/`**（工程根）。

---

## 目标流水线（三步）

本技能描述的标准路径是：

| 阶段 | 输入 | 产出 | 说明 |
|------|------|------|------|
| **1. 参考** | 用户提供的 **PyTorch（或 NumPy）脚本** | 明确的 **金标准** `z_ref`、shape、dtype、cast 顺序 | 算子「契约」；Agent 不得凭空改公式。 |
| **2. Python 算子** | 上述契约 + 仓库规范 | **`kernels/a5/` 或 `kernels/a2/` 下的 `.py`**：`@kernel` / `@vf`、标量、`OpExec` 入口 | EasyAsc **DSL 层**：可先用 `simulator=True` 与 `z_ref` 对齐数值。 |
| **3. AscendC 算子** | 已通过的 DSL + `OpExec(..., simulator=False)` | **`op_kernel/` 下 C++**、自定义算子目录树；cwd 下 **`b.sh` / `r.sh`** 编译与运行 | **下沉产物**即设备侧 AscendC/C++ kernel 与 aclnn 集成路径；依赖 CANN/NPU 环境。 |

**关系简述：** 阶段 2 的 Python 文件是「源码」；阶段 3 由框架 **生成** AscendC 侧实现并完成编译运行，不是手写另一套 C++ 再对齐。

---

## 权威文档（工程内）

| 文档 | 路径（相对 `easyasc/`） |
|------|-------------------------|
| 中文：Agent 生成算子全流程 | `doc_cn/13_agent_operator_generation_workflow.md` |
| 英文对应 | `doc/13_agent_operator_generation_workflow.md` |
| `OpExec` API | `doc/api/op_exec.md` |
| 故障排查（中文） | `doc_cn/10_troubleshooting.md` |

---

## 环境变量（非仿真前、启动 Python 前）

| 变量 | 作用 |
|------|------|
| `ASCEND_HOME_PATH` | CANN 根目录；否则可能出现 `cann_path is None and ASCEND_HOME_PATH is not set`。也可 `OpExec(..., cann_path=...)`。 |
| `PYTHONPATH` | **必须包含本技能的 `easyasc/` 目录**（含 `easyasc` 包与 `kernels` 的父目录），例如：`export PYTHONPATH=/abs/path/to/easyasc-opsgen/easyasc`。 |
| `EASYASC_PYTHON_BIN` | 可选；`opbuild` 所用 `python3` 无 NumPy 时，设为带 NumPy 的 conda 的 **`bin` 目录**。 |

**惯例：** 若有 `torch210npu`，优先 `conda activate torch210npu`。非仿真时 **当前工作目录** 影响 `b.sh`/`r.sh` 生成与执行位置。

---

## 阶段 1：用户应提供的 PyTorch 侧信息

在写 DSL 前，建议用户说清楚（可直接制表提问）：

| 项目 | 内容 |
|------|------|
| 设备 | A5（`from easyasc.a5 import *`）或 A2（`easyasc.a2`） |
| 金标准 | 完整 PyTorch 表达式与 **cast 顺序** |
| 张量与形状 | 如 `x:[M,K]`、`y:[N,K]`、`z:[M,N]`；matmul 是否 `x @ y.t()` 等 |
| dtype | 各张量及累加 dtype |
| 拓扑 | 纯 Cube、Cube→Vec 等 |
| 约束 | 对齐、可整除（如部分 vec 微码要求 **`M * N` 可被 64 整除**） |
| 验证 | 仅仿真 / 必须非仿真；非仿真需 CANN 路径 |

**维度歧义：** 多标量同值时可能需 **`shape_bindings`**（见 `doc/api/op_exec.md`）。

---

## 阶段 2–3：Agent 执行顺序

1. 读 **`easyasc/agent/ROUTER.md`** → **`agent/playbooks/kernel-authoring.md`**。  
2. 在 **`agent/references/examples/kernel-catalog.md`** 中选近邻 kernel。  
3. 在 **`easyasc/kernels/a5/`**（或 **`a2/`**）**新建** `.py`，用 DSL 实现并与 **阶段 1 的 PyTorch `z_ref`** 对齐（可先 `simulator=True`）。  
4. 需要 AscendC 产物时：`OpExec(..., simulator=False)`，按工作流文档验收 **`b.sh`/`r.sh`** 与数值。  
5. 稳定示例可更新 **`agent/references/examples/kernel-catalog.md`**（见根目录 **`AGENTS.md`**）。

**Cube→UB 提示：** 整块 L0C 搬到单一 UB 时常需 **`l0c_to_ub(..., dual_mode=DualMode.SINGLE)`**，避免 `SPLITM` 与整块 `[M,N]` 语义不一致（详见中文工作流 §6.3）。

---

## Prompt 建议（对齐三阶段）

1. **附上或可运行的 PyTorch 小脚本**（shape、dtype、`z_ref`）。  
2. 要求：**在 `easyasc/kernels/...` 新建 Python 算子**，并与参考一致。  
3. 若需 AscendC：**显式要求 `simulator=False`** 与 CANN 路径；失败时收集 **`b.sh.log` / `r.sh.log`**。  
4. 无 NPU/CANN 时说明仅完成阶段 2 或停下说明环境。

---

## 常见错误速查

| 现象 | 方向 |
|------|------|
| `ImportError: easyasc` | `PYTHONPATH` 必须指向 **`…/easyasc-opsgen/easyasc`**（不是仅 `easyasc-opsgen`）。 |
| `shape_bindings` / `Ambiguous scalar` | 见 `doc/api/op_exec.md`。 |
| `cann_path is None` | 设置 `ASCEND_HOME_PATH` 或 `cann_path=`。 |
| `b.sh`/`r.sh` 失败 | 查日志；查 `ASCEND_HOME_PATH`、`PYTHONPATH`；必要时 **`EASYASC_PYTHON_BIN`**。 |
| `l0c_to_ub M=... cannot exceed M_src=...` | 整块搬运试 **`DualMode.SINGLE`**。 |

---

## 命令模板

```bash
# EASYASC_ROOT = 本技能下的工程根（含 easyasc 包与 kernels）
export EASYASC_ROOT=/abs/path/to/easyasc-opsgen/easyasc
conda activate torch210npu   # 若存在
export ASCEND_HOME_PATH=/path/to/cann-root
export PYTHONPATH="$EASYASC_ROOT"
cd "$EASYASC_ROOT"
python kernels/a5/matmul_float_mmad.py
```

文档中若出现 `kernels/a5/matmul_float_mmad_add_bias.py` 而本快照无该文件，**Cube 基线**可对照 `kernels/a5/matmul_float_mmad.py`。

---

## `easyasc/` 内索引

| 路径 | 说明 |
|------|------|
| `easyasc/easyasc/` | Python 包（解析、KernelBase、仿真、资源模板） |
| `kernels/a5/`、`kernels/a2/` | DSL 算子源码 |
| `agent/` | Router、playbooks、约束与示例 |
| `doc/`、`doc_cn/` | API 与流程文档 |
| `demo/`、`testcases/`、`tools/` | 示例与辅助脚本 |

**始终将 `PYTHONPATH` 与终端 `cd` 对准 `easyasc/` 工程根，而非仅 `easyasc-opsgen/`。**
