# FA 族 — Tiling 优化工作流

> FA 类算子 host 侧 Tiling 优化的完整执行流程，覆盖入口定位 → 调用链提取 → TilingData 写入分析 → kernel 验证 → 候选生成 → 实测优先级 → 输出的完整链路。
>
> 配套方法论见 [fallback-algorithm.md](fallback-algorithm.md)。

---

## 1. 流程总览

```
给定：tiling 入口函数 + Shape (B, N_q, N_kv, S_q, S_kv, D, ...) + dtype + soc

Step A — 定位 host tiling 入口：
  ├─ Read 入口文件，定位函数签名
  └─ 记录函数行号范围

Step B — 提取调用链（限 2 层）：
  ├─ 入口范围内 grep 被调函数，跳过 stdlib / 日志 / 琐碎 getter
  └─ 按「算法 / 公式 / 常量」三层归类

Step C — 找 host 侧 TilingData 写入：
  ├─ grep set_<field> / <field> = / BEGIN_TILING_DATA_DEF
  └─ 每个被写入字段记录分组、写入点、声明点

Step D — 字段分类：
  └─ 按关键词匹配：base shape / outer split / inner Q split / inner KV split /
      reduction / workspace / mask / page-attention / PSE / post-quant

Step E — 反推现状 baseline knob：
  ├─ 字面默认值 → 现状 block_skv 等
  ├─ 档位选择函数 → 代入 shape 求出现状值
  └─ 常量值 → 容差 / 预加载深度等

Step F — 读 kernel 验证：
  ├─ F.1 定位配套 kernel
  ├─ F.2 验证字段消费（哪些 TilingData 字段被 kernel 实际读取）
  ├─ F.3 找 buffer 配置 + stepK + 规约入口
  └─ F.4 估算 inner_loop 每轮 scalar 工作量

Step G — 按三层可改区域生成候选：
  ├─ G.1 算法重写候选（high 风险）
  ├─ G.2 公式调整候选（medium 风险）
  └─ G.3 常量调优候选（low-medium 风险）

Step H — 实测优先级：
  ├─ P1：常量调优 / 影响最小的公式调整
  ├─ P2：公式调整或局部算法重写
  └─ P3：完整算法重写

Step I — 渲染输出：
  ├─ kernel 验证摘要
  ├─ baseline 摘要
  ├─ 候选清单（每个含名字 + 优先级 + 类别 + cpp 改动 + 预期变化 + 风险）
  └─ verdict：建议先跑哪个 + wall_clock 命令
```

---

## 2. 输入规范

| 字段 | 必需 | 示例 |
|---|---|---|
| `tiling_entry` | **是** | `<abs_file_path>::<function_name>` |
| shape | **是** | `B, N_q, N_kv, S_q, S_kv, D, D_rope, layout, dtype_q, dtype_kv` |
| `scenario` | 可选 | `PREFILL`/`DECODE`/`TRAIN`（无则按 `S_q==1` 推断） |
| `soc` | 可选 | `ascend910b`/`ascend950`（默认 ascend910b） |
| `--verbose` | 可选 | 多输出调用链 / 字段目录 / kernel 关键代码段 |

格式错误 / 文件不存在 / shape 缺字段 → **拒绝，不要猜**。

---

## 3. SOC 平台预设

| 参数 | ascend910b | ascend950 |
|------|-----------|-----------|
| `aic_num` | 24 | 32 |
| `aiv_num` | 48 | 32 |
| L1 | 512KB | 512KB |
| L0A | 64KB | 64KB |
| L0B | 64KB | 64KB |
| L0C | 128KB | 128KB |
| UB | 192KB | 192KB |
| `max_core_array_len` | 50 | 66 |

---

## 4. Step B — 调用链提取详解

入口范围内 grep `\w+\(`，跳过 stdlib / 日志 / 琐碎 getter。只保留同目录树（`op_host/` 及 `common/op_host/`）。

每条记录：调用点 `file:line`、被调函数名、被调定义 `file:line-line`。

**关键**：把调用链上的函数按"算法 / 公式 / 常量"三层归类，方便 Step G 列候选。

---

## 5. Step C — TilingData 写入定位

按特异性高到低 grep：

1. `tilingData_.<group>.set_<field>(`
2. `tilingData_.<group>.<field> =`
3. 局部 `set_<field>(`
4. `BEGIN_TILING_DATA_DEF(<Name>)`
5. `struct <Name>TilingData`

每个被写入字段记录分组、写入点 `file:line`、声明 `file:line`。

无 TilingData 写入 → 停止。

---

## 6. Step F — kernel 验证详解

### F.1 定位配套 kernel

候选位置：
- `<op_root>/op_kernel/`（算子私有 kernel）
- `<common>/op_kernel/`（共享 kernel）
- `<common>/op_kernel/arch32/` 或 `arch35/`（按 SoC 分支）

### F.2 验证字段消费

**目的**：验证哪些 TilingData 字段在 kernel 内被实际读取。

grep 模式：`tiling_data->`, `tiling.<field>`, `constInfo.<field>`, `<field>`（在 kernel 文件内）。

### F.3 buffer 配置 + stepK + 规约入口

| 目标 | grep 模式 |
|------|----------|
| buffer 声明 | `TBuf<` / `TQue<` → 推现状 buffer 槽数 |
| buffer 配置常量 | `BUFCNT` / `_SIZE` |
| stepK 粒度 | `K_BASE` / `kBase` / `Split(.*K)` |
| 规约入口 | `flashDecode` / `splitKV` / `accumOut` |

### F.4 估算 inner_loop 每轮 scalar 工作量

读内层循环主体看每轮含：
- 几次跨 pipe 同步事件（`SetFlag` / `WaitFlag`）
- softmax 在线状态更新
- 地址计算 / mask 处理 / quant 处理

**不预设 sweet spot 数字**——根据每轮工作量估"过大 inner_loop 的开销主导拐点"。

---

## 7. Step G — 候选生成规则

> 三层可改区域的定义、风险等级和适用范围见 [fallback-algorithm.md §2](fallback-algorithm.md#2-三层可改区域)。
> 本节聚焦「在当前 shape + baseline 下，哪些层值得改、怎么列候选」。

### G.1 算法重写候选（high 风险）

考虑：
- 重写**核间分配算法**内部分配策略
- 重写**规约启用判据**让规约在更多场景启用
- 重写**单核 KV 分块公式**让块大小按 shape 自适应而非固定档

判据：当 baseline 在某层（split / block）明显失衡，且 §G.2 / §G.3 的小改动无法显著扭转。

### G.2 公式调整候选（medium 风险）

考虑：
- **负载估算公式**系数权重调整
- **单核 KV 分块公式 / 单核 Q 分块公式**微调（档表加密、阈值调整）

判据：算法主结构合理，仅是参数偏好需要修正。

### G.3 常量调优候选（low-medium 风险）

考虑：
- **负载分配容差**常量
- **pingpong 预加载深度**常量
- 其它单常量

判据：已有充分理由相信现状常量在某 case 下偏离最优。

### G.4 候选准入规则

每个候选必须：

1. **改变 TilingData 实际取值**——不改值的"理论 patch"直接淘汰（wall-clock 必然 within noise）
2. **kernel 端有意义**——通过 §F.2 验证字段被 kernel 消费
3. **风险等级标明**：high / medium / low-medium

---

## 8. Step H — 实测优先级排序

> 优先级排序的原理（为什么先读 kernel → split → block → pingpong）见 [fallback-algorithm.md §7](fallback-algorithm.md#7-调优顺序)。

| 优先级 | 风险 | 候选类型 |
|--------|------|---------|
| **P1** | low / medium | 常量调优 / 影响最小的公式调整（单常量改 → 最快出 wall-clock 结果） |
| **P2** | medium-high | 公式调整或局部算法重写 |
| **P3** | high | 完整算法重写（需开发新算法 + 完整回归） |

如果**所有候选都改不动 baseline 字段值**：报告"现 baseline 已在 host 算法可达最优，建议走 kernel 层"。

---

## 9. Step I — 输出格式

**默认（紧凑）**：

1. 一行头：`op tiling entry: <file>::<func>  |  shape: <...>  |  soc: <...>`
2. **kernel 验证摘要**（3-5 行）
3. **baseline 摘要**（Step E 产物）：3-5 行
4. **候选清单**：每个一段，含名字 + 优先级 + 类别（算法/公式/常量）+ cpp 改动 + 预期 TilingData 变化 + 风险
5. **末尾 verdict**：建议先跑哪个，附 wall_clock 命令

**`--verbose`**：额外加调用链概览、字段目录全表、kernel 关键代码段引用。

---

## 10. 调用示例

> **以下是 FIA 算子的示意示例**——函数名、字段名、文件路径因算子而异，执行者需在目标算子源码中识别等价物。
> 示例中的行号（如 `:317`、`:274`）仅为演示，实际位置随源码版本变化。

```
按 tiling-flow.md 执行 FA tiling 调优:
  tiling_entry = /mnt/.../fia_tiling_nonquant.cpp::DoOpTiling
  shape        = B=2, N_q=8, N_kv=4, S_q=32, S_kv=16384, D=128, layout=BNSD, dtype_q=FP16, dtype_kv=FP16
  scenario     = PREFILL
  soc          = ascend910b
```

预期输出：

```
op tiling entry: fia_tiling_nonquant.cpp::DoOpTiling | shape: ... | soc: ascend910b

Kernel verification:
  kernel: common/op_kernel/arch32/fia_block_cube_nonquant_gqa.h
  现状 buffer: L1_Q=2, L1_V=2, L1_KP=3
  stepK 粒度: K_BASE=128 (kernel 内层 for kL0 : kL1.Split(128))
  字段消费验证: tiling.bN2End/gS1End/s2End 在 kernel 主循环被读
  规约入口: 仅 S_q=1 触发，本 case 不可用

Baseline:
  block_sq=512 (mBaseSize, fia_tiling_nonquant.cpp:317)
  block_skv=512 (sInnerSize_, fia_tiling_nonquant.cpp:274)
  inner_loop ≈ 32  (16384/512)
  CalcCost(512,512) = 6*32 + 10*8 = 272
  FA_TOLERANCE_RATIO = 2
  Split path: AssignByBlock (B*N_kv=8 < aic=24)

候选:

[C2 P1 常量调优] FA_TOLERANCE_RATIO 2 → 4
  patch: split_core.h:25
  预期 TilingData 变化: bN2End/gS1End/s2End 数组内容变化
  改动幅度: 1 行
  风险: low-medium

[C4 P2 公式调整] CalcInnerSize 自适应 S_kv
  patch: fia_tiling_nonquant.cpp:274
  预期 TilingData 变化: s2BaseSize 从 512 变为 ~672
  风险: medium

[C1 P3 公式调整] CalcCost 系数 6:10 → 4:14
  patch: split_core.cpp:95
  预期 TilingData 变化: 通过 SplitCore 重新分配 → bN2End/gS1End/s2End 数组变化
  风险: high

verdict:
  按 P1 → P2 → P3 顺序，建议先跑 wall-clock 验证 C2。

  实测命令:
    python3 script/run_benchmark.py --tag baseline --iters 20
    # apply C2 patch + rebuild + install
    python3 script/run_benchmark.py --tag c2_tolerance4 --iters 20
    python3 script/compare_runs.py baseline c2_tolerance4
```

---

## 11. 禁止事项

- 不许编造字段名：改动里每一个字段必须 Step C 出现且 Step D 分类
- 不许建议改 TilingData 结构体（违反三不变）
- **不许跳过 Step E**：baseline 列是报告**最有价值**的输出
- **不许跳过 Step F**：不读 kernel 给的推荐就是盲推
- **不许只看 kernel 的 `if` 阈值**：核间分配算法 / 负载估算公式 / 单核分块公式等 host 算法都是可重写的
- **不许给"不改字段值"的 patch**：wall-clock 必然 within noise
- 不许预设经验档表 / sweet spot 数字
- **不要给单一推荐**——永远 1-3 个候选 + 优先级
