---
name: ascendc-no-bound-analysis
description: 针对判定为"无 bound"的算子，分析代码并输出性能优化策略。当前支持 matmul_mxfp4 算子。当用户提到"无 bound 分析"、"无 bound 优化"、"no bound 策略"、"流水优化建议"时使用。
---

# 无 Bound 性能优化分析

接收 `pipeline-bound-analysis` 的报告（判定为"无 bound"），结合算子源码，分析计算流水结构与 buffer 使用情况，输出性能优化策略。

## 使用方式

```bash
python3 scripts/no_bound_analyze.py \
    --report <pipeline_bound_report.md> \
    --code-dir <算子源码目录> \
    --operator matmul_mxfp4 \
    [--stdout]
```

- `--report`：`pipeline-bound-analysis` 生成的 Markdown 报告路径
- `--code-dir`：算子源码根目录（含 `include/` 子目录）
- `--operator`：算子类型，当前支持 `matmul_mxfp4`
- **默认**：在与 report **同目录** 生成 `{report_stem}_optimization.md`
- `--stdout`：将结果打印到标准输出，不写文件

## 分析流程

### 第 1 步：分析代码 → 输出计算流水图

脚本扫描源码，识别各层级搬运与计算操作，输出如下信息：

1. **数据搬运层级**：GM → L1（MTE2）、L1 → L0A/L0B（MTE1）、L0C → GM（MTE3/FIXP）
2. **计算层级**：L0A × L0B → L0C（CUBE）
3. **Buffer 使用**：L1 buffer 数量、L0 buffer 数量、是否使用 pingpong 双缓冲
4. **同步事件**：`SetFlag` / `WaitFlag` 的配对关系，判断流水是否被串行化

### 第 2 步：查看报告 → 判定策略类型

从报告中提取各流水线 busy 占比：

| 策略类型 | 判定条件 |
|----------|----------|
| **未开启 pingpong** | 所有流水线（MTE2、MTE1、CUBE、FIXP、MTE3、PUSHQ）busy 占比均 ≤ 60% |
| 其它（待扩展） | 存在流水线 busy 占比 > 60% 但仍为"无 bound" |

### 第 3 步：输出优化策略

#### 策略：未开启 pingpong

1. **L1 双缓冲（pingpong）**：GM → L1 搬运与 L1 → L0 搬运 + CUBE 计算重叠执行
2. **L0 双缓冲（pingpong）**：L1 → L0 搬运与 CUBE 计算重叠执行
3. **同步事件优化**：将串行的 `SetFlag` + `WaitFlag` 改为流水化的事件管理
4. **预期收益**：MTE2、MTE1、CUBE 三级流水并行后，理论上 case 总时间可缩短至当前的 ~50%–60%

## 支持的算子

| 算子类型 | 关键代码模式 |
|----------|-------------|
| `matmul_mxfp4` | `BlockMmadMx` + `CopyGM2L1` + `CopyL12L0` + `mad_mx` 三级搬运 + 计算 |

## 依赖

Python 3.6+，仅使用标准库（re、argparse、os），无外部依赖。
