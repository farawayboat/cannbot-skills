# matmul_mxfp4 无 Bound 优化分析

## 概述

本文档定义 `matmul_mxfp4` 算子在"无 bound"场景下的分析流程和优化策略。

matmul_mxfp4 的计算流水涉及三级搬运 + CUBE 计算：GM → L1（MTE2）→ L0A/L0B（MTE1）→ CUBE（矩阵乘）→ L0C → GM（FIXP/MTE3）。当所有流水线 busy 占比均较低时，通常意味着流水未充分并行化，存在较大优化空间。

## 第 1 步：分析代码 → 输出计算流水结构

扫描 matmul_mxfp4 源码，识别以下关键代码模式：

| 分析项 | 关键代码模式 | 说明 |
|--------|-------------|------|
| GM → L1 搬运 | `CopyGM2L1`、`CopyScaleGM2L1` | MTE2 流水线 |
| L1 → L0 搬运 | `CopyL12L0`、`load_cbuf_to_ca_mx`、`load_cbuf_to_cb_mx` | MTE1 流水线 |
| CUBE 计算 | `mad_mx`、`BlockMmadMx`、`MmadMx` | CUBE 流水线 |
| L0C → GM 输出 | `CopyL0C2GM`、`FixpipeParams` | FIXP/MTE3 流水线 |
| L1 buffer 数量 | `l1BufNum`、`L1_BUFFER_NUM` | 判断是否 pingpong |
| L0 pingpong | `l0PingPong_`、`HALF_L0_SIZE` | 判断 L0 是否双缓冲 |
| 同步事件 | `SetFlag`、`WaitFlag`、`MTE1_MTE2`、`M_MTE1` | 判断流水是否串行化 |

**输出**：
1. 数据搬运层级（GM → L1 → L0A/L0B）
2. 计算层级（L0A × L0B → L0C）
3. Buffer 使用情况（L1 buffer 数量、L0 buffer 数量、是否 pingpong）
4. 同步事件配对关系

## 第 2 步：查看报告 → 匹配策略类型

从 `pipeline-bound-analysis` 报告中提取各流水线 busy 占比和头开销数据，按以下条件匹配策略：

| 策略类型 | 判定条件 | 优先级 |
|----------|----------|--------|
| **未开启 pingpong** | 所有流水线（MTE2、MTE1、CUBE、FIXP、MTE3、PUSHQ）busy 占比均 **≤ 60%** | 1 |
| **头开销过大** | 头开销时间占 Case 执行总时间 **≥ 30%** | 2 |
| 其它（待扩展） | 存在流水线 busy 占比 > 60% 但仍为"无 bound"，且头开销 < 30% | — |

> **注意**：一个算子可能同时命中多个策略（如既未开启 pingpong，头开销也过大），此时应**全部列出**并标注各自的预期收益。

## 第 3 步：输出优化策略

### 策略 1：未开启 pingpong

**判定条件**：所有流水线 busy 占比均 ≤ 60%

**优化措施**：

1. **L1 双缓冲（pingpong）**：GM → L1 搬运与 L1 → L0 搬运 + CUBE 计算重叠执行
   - 将 L1 buffer 拆分为 2 份（ping/pong），交替使用
   - MTE2 搬下一轮数据到 L1[next]，同时 MTE1+CUBE 处理 L1[cur]

2. **L0 双缓冲（pingpong）**：L1 → L0 搬运与 CUBE 计算重叠执行
   - 将 L0A/L0B buffer 拆分为 2 份
   - MTE1 搬下一轮数据到 L0[next]，同时 CUBE 处理 L0[cur]

3. **同步事件优化**：将串行的 `SetFlag` + `WaitFlag` 改为流水化的事件管理
   - 使用 `MTE1_MTE2`、`MTE2_MTE1`、`M_MTE1`、`MTE1_M` 事件配对
   - 构造函数中预初始化所有事件

4. **预期收益**：MTE2、MTE1、CUBE 三级流水并行后，理论上 case 总时间可缩短至当前的 **~50%–60%**

### 策略 2：头开销过大

**判定条件**：头开销时间占 Case 执行总时间 ≥ 30%

> 头开销 = case 起点（全局最小时间）到第一条 MTE2 指令起点的时间。

**优化措施**：

1. **减少 Kernel 启动前的标量计算**：将复杂的地址计算和参数预处理移到 Host 侧完成，通过 TilingData 传入
   - 检查 Kernel Init 阶段是否有大量的标量除法、取模运算
   - 将可在 Host 侧预计算的结果写入 TilingData 结构体

2. **简化多核调度逻辑**：减少 BlockScheduler 中的分支判断和循环
   - 检查 `GetTileIdx` / `GetBlockShape` 中是否有复杂的条件分支
   - 对固定 pattern 的调度逻辑使用查表法替代运行时计算

3. **减少事件初始化开销**：精简构造函数中的 `SetFlag` 初始化数量
   - 只初始化实际使用的事件 ID，避免冗余初始化

4. **预期收益**：头开销从 ≥30% 降至 **<10%**，Case 总时间缩短约 **20%–30%**

## 使用脚本

```bash
python3 reference/matmul_mxfp4/no_bound_analyze.py \
    --report <pipeline_bound_report.md> \
    --code-dir <算子源码目录> \
    --operator matmul_mxfp4 \
    [--stdout]
```

脚本会自动完成第 1–3 步，输出包含所有匹配策略的优化建议文档。
