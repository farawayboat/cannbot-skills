# 借助 Agent 生成算子的工作流程

[English version](../doc/agent_operator_generation_workflow.md)

本文说明如何借助 AI 编程 Agent，将数值意图（例如一份 PyTorch 参考脚本）落地为 `easyasc` kernel，完成校验，并在具备 CANN 时使用 `OpExec` 的**非仿真**路径跑通全流程。

贯穿示例为 A5 上的 **float 矩阵乘 + 偏置融合**：`z = x @ y.t() + b`，实现见 `kernels/a5/matmul_float_mmad_add_bias.py`。

---

## 1. 用户需要提供的环境变量

在打算使用 **`OpExec(..., simulator=False)`**（代码生成 + 执行 `b.sh` / `r.sh`）时，请在**启动 Python 之前**设置下列变量。

| 变量 | 作用 |
|------|------|
| `ASCEND_HOME_PATH` | 已安装 CANN 工具链的根目录（需包含 `bin/setenv.bash` 或其指向的 `set_env.sh`）。示例：`/home/ubuntu/Ascend/cann-9.0.0`。若未设置，可能报错 `cann_path is None and ASCEND_HOME_PATH is not set`。也可在 `OpExec(..., cann_path=...)` 中显式传入路径。 |
| `PYTHONPATH` | 必须包含**仓库根目录**，以便 `import easyasc.a5`（或 `easyasc.a2`）成功。示例：`export PYTHONPATH=/path/to/easyasc`。 |
| `EASYASC_PYTHON_BIN` | 可选但在很多机器上很关键：当 CANN 的 `opbuild` 调用的 `python3` **没有 NumPy** 时，将其设为带 NumPy 的 conda 环境的 **`bin` 目录**（详见仓库根目录 `README.md`）。 |

**操作建议：**

- 若存在 **`torch210npu`** conda 环境，优先 `conda activate torch210npu`（仓库惯例）。
- 尽量在**仓库根目录**下做 codegen，使生成的 `b.sh` / `r.sh` 与 `README.md` 中 `EASYASC_ROOT` 相关约定一致。
- **当前工作目录**会影响非仿真模式：`b.sh` / `r.sh` 会写在 cwd 并在此执行。

---

## 2. 用户需要提供的算子信息

在让 Agent 写实现之前，应把**契约**说清楚。建议至少包含：

| 项目 | 需要说明的内容 |
|------|----------------|
| **目标设备** | A5（`easyasc.a5`，典型 SoC `950`）还是 A2（`easyasc.a2`，`b3`）。缓冲容量、cube/vec 桥接规则不同。 |
| **金标准公式** | PyTorch（或 NumPy）中的**精确**计算，含必要的 cast 顺序。示例：`z_ref = x @ y.t() + b`。 |
| **张量角色与形状** | 每个参数的逻辑排布，如 `x:[M,K]`、`y:[N,K]`、`b:[M,N]`、`z:[M,N]`；并明确 matmul 是 `x @ y.t()` 还是带转置的另一种写法。 |
| **数据类型** | 各输入/输出的 dtype（如 matmul 用 float32 累加、输出 half 等）。 |
| **流水线拓扑** | 例如纯 cube、cube → vec、vec → cube 等；融合方式决定 `CvMutex` / `VcMutex`、UB 暂存与同步。 |
| **分块 / 尺寸约束** | 算子隐含的对齐或可整除条件（本示例的 vec 微码按 `M * N // 64` 循环，故需 **`M * N` 能被 64 整除**，除非后续扩展尾块处理）。 |
| **验证方式** | 仿真（`simulator=True`）还是产物编译运行（`simulator=False`）。若只要非仿真，请给出 CANN 路径，并约定失败时查日志。 |

若多个标量在运行时取**相同整数值**（例如 `M` 与 `K` 都为 32），`OpExec` 可能无法唯一推断维度绑定，Agent 应在调用处增加 **`shape_bindings`**；见 `doc/api/op_exec.md` 与 `doc/10_troubleshooting.md`（或中文版故障排查文档）。

---

## 3. 如何写利于 Agent 理解的 Prompt

把用户消息组织成与 `AGENTS.md`、`agent/ROUTER.md` 可直接对应的小节。

**建议在 Prompt 中包含：**

1. **目标** — 一句话：算什么、是否融合（如「A5 上 cube 矩阵乘 + vec 加偏置，公式与我的参考脚本一致」）。
2. **参考** — 粘贴或指向小脚本（如 `test_mmad_add.py`），含 shape、dtype、`z_ref = ...`。
3. **硬性要求** — 例如「在 `kernels/a5/` **新建文件** 实现」「用 **`simulator=False`** 验证」「CANN 在 `/home/ubuntu/Ascend/cann-9.0.0`」。
4. **非目标** — 例如「最终验收不用仿真」与「调试阶段可用仿真」要一致，避免与 CI 或团队规范矛盾。
5. **停止条件** — 例如「若无 CANN/NPU，停下来说明要配置哪些环境变量」「若编译失败，收集 `b.sh.log` 后停下」。

**有助于理解的表述：**

- 写出**完整** PyTorch 表达式与张量布局（`[M,K]`、`[N,K]` 等）。
- 指明 API 面：**`from easyasc.a5 import *`** 还是 **`easyasc.a2`**。
- 要求 Agent 按 **router-first** 阅读：`agent/ROUTER.md` → `agent/playbooks/kernel-authoring.md` → 相关约束 → `agent/references/examples/kernel-catalog.md` → 再读源码。

---

## 4. Agent 应完成的工作（路径与产物）

### 4.1 规划与阅读顺序

1. 阅读 `agent/ROUTER.md`，再读 `agent/playbooks/kernel-authoring.md`。
2. 从 `agent/references/examples/kernel-catalog.md` 选参考（本例：cube 基线 `kernels/a5/matmul_float_mmad.py`；cube → vec 可参考 `kernels/a5/basic_cube_vec_mix.py` 或 `kernels/a5/matmul_half_splitn_bias10p2_vf.py`）。
3. **新建 kernel 文件** 实现，避免大段无关粘贴；同步、缓冲、数据搬运须能对照公式说明理由。

### 4.2 源码侧（由 Agent 编写）

以「矩阵乘 + 偏置」为例：

| 路径 | 作用 |
|------|------|
| `kernels/a5/matmul_float_mmad_add_bias.py` | `@kernel` 主体、可选 `@vf` 微码、`SHAPE_BINDINGS`、含 PyTorch 参考与 `OpExec(...)` 的 `__main__`。 |

该文件中值得对照学习的要点（供理解，勿盲目复制）：

- **Cube**：`matmul(l0c, l1x, l1y, m=M, n=N, k=K, is_init=True)`，float `L1` / `L0C`。
- **交接**：`CvMutex`，`src_end_pipe=Pipe.FIX`，`dst_end_pipe=Pipe.V`。
- **L0C → UB**：`l0c_to_ub(mat_ub, l0c, dual_mode=DualMode.SINGLE)`。默认的 `UB <<= L0C` 可能走 **`DualMode.SPLITM`**，逻辑 `M` 与整块 `[M,N]` 的 `L0C` 行数**不一致**，仿真中常见 `l0c_to_ub M=... cannot exceed M_src=...`。将整块结果搬到单一 `UB` 时宜显式 **`SINGLE`**。
- **Vec**：偏置载入 `UB`，`@vf` 按 64 宽做逐元加法，再写 `z`。

### 4.3 生成物侧（`OpExec(..., simulator=False)`）

`generate` 成功后，典型目录与文件（具体文件名随 kernel 名变化）：

| 位置 | 内容 |
|------|------|
| `{out_dir}/` 或 `{out_dir}_aclnn_test/` | 类自定义算子目录树：`op_host/`，以及 `*_aclnn_test/` 下的输入输出等。 |
| `{out_dir}/op_kernel/` | 下沉后的 C++，例如 `matmul_float_mmad_add_bias_kernel.cpp`、`matmul_float_mmad_add_bias_kernel_cube.h`、`matmul_float_mmad_add_bias_kernel_vec.h`。 |
| 仓库 **当前工作目录** | `b.sh`、`r.sh`（编译与运行）；框架常同时写出 `b.sh.log` / `r.sh.log`。 |

`out_dir` 即传入 `OpExec` 的路径，示例 `__main__` 中为 `kernels/a5/tmp_matmul_mmad_add_bias`。

### 4.4 目录索引维护（变更稳定后）

若该 kernel 作为长期示例，应按 `AGENTS.md` 更新 `agent/references/examples/kernel-catalog.md`，便于后续 Agent 检索。

---

## 5. 预期结果

### 5.1 仿真路径（`simulator=True`）

- 终端出现 cube/vec 缓存摘要及 “Starting simulation run”。
- Python 执行到 `torch.testing.assert_close(z_kernel, z_ref, ...)` 且容差内通过。
- 可选：打印 `max_abs_diff=...`。

### 5.2 非仿真路径（`simulator=False`）

- `KernelBase.generate` 无异常结束。
- `b.sh` 成功：自定义算子 / host 侧编译与打包完成。
- `r.sh` 成功：aclnn 冒烟二进制运行，输出张量读回 PyTorch。
- 最终与仿真类似：对读回的 `z_kernel` 与 `z_ref` 做 `assert_close`。

若机器**无 NPU** 或 **CANN 不完整**，即使 DSL 正确也可能编译或运行失败；应**先当环境问题**排查。

---

## 6. 出错时如何调试

### 6.1 构建前的 Python 侧错误

| 现象 | 处理方向 |
|------|----------|
| `shape_bindings[...] out of range` | 标量顺序为 `(M, N, K)` 时，绑定下标只能是 `0,1,2`。修正 `shape_bindings`；见 `doc/api/op_exec.md`。 |
| `Ambiguous scalar match for tensor #...` | 为各 `GMTensor` 增加 `shape_bindings`：张量序号 → 各维对应哪个标量下标。 |
| `cann_path is None and ASCEND_HOME_PATH is not set` | 设置 `ASCEND_HOME_PATH`，或给 `OpExec` 传 `cann_path=`。 |

### 6.2 编译 / 运行脚本失败

1. 打开 cwd 下的 **`b.sh.log`**、**`r.sh.log`**（或工具打印的路径）。
2. 确认 **`ASCEND_HOME_PATH`** 指向的目录**确实**含 `bin/setenv.bash`。
3. 确认 **`PYTHONPATH`** 含仓库根目录。
4. 若 `opbuild` 报 **`python3` 缺少 NumPy**，设置 **`EASYASC_PYTHON_BIN`** 为带 NumPy 的 conda 的 `bin` 目录。

部分模式（见 `doc/api/op_exec.md`）：

- `gen_only=True`：只生成产物，不跑完整运行脚本。
- `skip_compile=True`：跳过 `b.sh`（慎用，仅适合非编译类迭代）。

### 6.3 数值 / 仿真错误（DSL 与下沉）

| 现象 | 常见原因 |
|------|----------|
| `l0c_to_ub M=... cannot exceed M_src=...` | `L0C → UB` 使用的逻辑 `M` 大于 `L0C` 实际行数；多为默认 **`SPLITM`** 与「整块 `[M,N]`」语义不符。整块搬到单一 `UB` 时优先 **`l0c_to_ub(..., dual_mode=DualMode.SINGLE)`**（同示例 kernel）。 |
| `auto_sync` / 跨 pipe 告警 | 重读 `agent/references/constraints/autosync.md` 与互斥锁配对（`CvMutex` / `VcMutex`）。 |
| 数值不对 | 检查 matmul 布局（`x @ y.t()` vs 在调用处转置）、累加 dtype、vec 循环次数与张量大小是否一致（如 **64 宽微码循环**）。 |

### 6.4 何时应停下来问人

按 `agent/playbooks/kernel-authoring.md`：公式、布局或硬件行为**无法从仓库证据自洽**时，或读完真实下沉/仿真路径后**告警仍无法解释**时，应停止猜测并向人确认。

---

## 非仿真快速命令参考

```bash
conda activate torch210npu   # 若存在该环境
export ASCEND_HOME_PATH=/home/ubuntu/Ascend/cann-9.0.0
export PYTHONPATH=/path/to/easyasc
cd /path/to/easyasc
python kernels/a5/matmul_float_mmad_add_bias.py
```

请按本机实际修改 `ASCEND_HOME_PATH` 与路径。
