# Wall-Clock 验证 Harness

验证 FA tiling 改动在真实 NPU 上的实际收益。**3 套候选模式**：tiling-flow 工作流产出 3 套差异化候选，你挑 1-K 套各自 patch + rebuild + benchmark，最后 compare_runs 选实测胜出者。

> **Harness only** — 不自动改 cpp、不自动 rebuild。tiling-flow 给的是 cpp 改动清单，你按清单手动修改源码 + rebuild custom 包。

## 文件

| 文件 | 作用 |
|---|---|
| `run_benchmark.py` | 一键跑 N 次 FIA，用 `torch.npu.Event` 测 per-call 时延；`--msprof` 抓 PipeUtilization；输出 `metrics_<tag>.json` |
| `compare_runs.py` | 双 metrics.json 出 delta + Welch t-test + 三档 verdict |
| `README.md` | 本文件 |

## 完整流程

### Step 1：执行 tiling-flow 工作流拿候选

```
按 tiling-flow.md 执行 FA tiling 调优:
  tiling_entry = <abs_file_path>::<function_name>
  shape        = B=..., N_q=..., N_kv=..., S_q=..., S_kv=..., D=..., layout=..., dtype_q=..., dtype_kv=...
  soc          = ascend910b | ascend950
```

工作流（定义见 [tiling-flow.md](../tiling-flow.md)）输出：

- baseline 摘要（现状 tiling 各 knob 取值）
- **1-3 套候选**，每套含：
  - 优先级（P1 / P2 / P3）—— 决定先跑哪套
  - cpp 改动表（仅列 baseline ≠ candidate 的字段）
  - 预期 TilingData 变化
  - 风险等级
- verdict：建议先跑哪套

### Step 2：跑 baseline（CANN 内置 kernel）

```bash
unset ASCEND_CUSTOM_OPP_PATH                                     # 走 CANN 内置
python3 run_benchmark.py --tag baseline --iters 20 [--msprof]
```

baseline 是 1 份对照，所有候选都跟它比。

### Step 3：对每套候选实测（按优先级）

按 verdict 的优先级 P1 → P2 → P3 顺序，**每套独立**做：

1. **手动应用 cpp 改动**（按 tiling-flow 给的改动表）
2. **Rebuild custom 包**：

```bash
cd <ops-transformer repo root>
bash build.sh --pkg --soc=ascend910b --ops=<op_name> --vendor_name=custom -j16
./build_out/*.run --install-path=$ASCEND_HOME_PATH
```

3. **Source vendor 后跑 benchmark**（注意 tag 用候选名）：

```bash
source $ASCEND_HOME_PATH/vendors/custom_<...>/bin/set_env.bash
echo "$ASCEND_CUSTOM_OPP_PATH"   # 必须指向 custom_<...>
python3 run_benchmark.py --tag balanced --iters 20 [--msprof]
```

4. **Git checkout 回滚**（准备下一套）：

```bash
cd <ops-transformer repo root>
git checkout <修改的 cpp 文件>
```

### Step 4：对比所有候选 vs baseline

```bash
python3 compare_runs.py baseline balanced
python3 compare_runs.py baseline large_block
python3 compare_runs.py baseline small_block_fd
```

或一次性对照 baseline 看哪套胜出。

### Step 5：挑实测胜出者，正式提交

按 `compare_runs` 的 verdict 选 FASTER 的那套，**保留它的 cpp 改动**，其他候选丢弃。

## 输出解读

`compare_runs.py` 输出：

1. **NPU latency**：median / p10 / p90 delta + 百分比
2. **speedup**：`baseline_median / tuned_median`
3. **Welch's t-test**：双尾 p 值
4. **msprof delta**（若 `--msprof`）：`aiv_vec_ratio`, `aic_cube_ratio`, `aic_mte2_ratio`, `cube_utilization` 等
5. **verdict**（三档阈值，避免误报）：
   - `|Δ| < 3%` → **within noise**（共享 NPU 上 run-to-run 方差通常 3-4%）
   - `3% ≤ |Δ| < 5%` → **INCONCLUSIVE**（建议 `--iters ≥ 50` 重跑）
   - `|Δ| ≥ 5%` 且 `p < 0.01` → **FASTER / REGRESSED**

3 套候选都 within noise → 该 case tiling 层无显著优化空间，走 kernel 层。

## msprof 注意事项

不同 CANN 版本 + 文件系统权限差异较大：

- 本 harness 用 `msprof --application` 真实 NPU 模式（不是 `msprof op simulator`，那个会走 cannsim 仿真器，使时延失真）
- msprof 采集后用 `msprof --export=on` 二次生成 CSV；若目录被 msprof 判为 "writable by any other users"，手动 `chmod -R 755 <output_dir>` 后再 `msprof --export=on --output=<output_dir>`
- 关键 CSV：`PROF_*/mindstudio_profiler_output/op_summary_*.csv`，含 `aiv_vec_ratio`, `aic_mte2_ratio`, `aic_scalar_ratio`, `cube_utilization` 等

## Python 端 vs kernel 端

实测：FIA decode 单算子 kernel `Task Duration` 约 40 μs，Python 端 `torch.npu.Event` 测出来约 320 μs。**约 87% 是 torch_npu + ACL dispatch 开销。**

含义：kernel 层优化在 Python 端会被稀释。**有 msprof 时，以 op_summary.csv 的 `Task Duration(us)` 作 ground truth；无 msprof 时，Python 端时延仅看相对量级**。

## 改 case

修改 `run_benchmark.py` 顶部的 `CASE` 字典即可；其他文件不动。

## 为什么多套候选而不是单点最优推荐

静态评估器对真实 kernel 行为预测不可靠——曾经给出 score=0.77 的"最优"推荐，实测 +1.5% 在噪声内。结论：**不让静态评估单点拍板，而是产出差异化候选让 wall-clock 来定**。

多套候选覆盖不同轴向（大 block / 均衡 / 小 block + 规约），实际能跑哪套、哪套真的更快，**只有 NPU 知道**。
