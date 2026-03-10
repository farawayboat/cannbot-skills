# CANN Simulator (cannsim) 参考手册

## 概述

cannsim 是 SoC 级芯片仿真工具，用于 AscendC 算子开发。无需物理硬件即可获得比特精确的精度结果和指令流水线性能数据。

## 命令

### cannsim record

在仿真环境中运行算子二进制。

```
cannsim record [options] <user_app> [--user_options]
```

| 参数 | 是否必填 | 说明 |
|------|---------|------|
| `-s <soc>` / `--soc_version <soc>` | 是 | 目标 SoC（如 `Ascend950`） |
| `-o <path>` / `--output <path>` | 否 | 输出目录（默认当前目录） |
| `-g` / `--gen-report` | 否 | 仿真完成后自动生成性能报告 |
| `<user_app>` | 是 | 编译好的算子可执行文件 |
| `--user_options` | 否 | 传递给可执行文件的参数 |

### cannsim report

从仿真结果生成指令流水线可视化。

```
cannsim report [options]
```

| 参数 | 是否必填 | 说明 |
|------|---------|------|
| `-e <path>` / `--export <path>` | 是 | 仿真结果目录（`cannsim_<ts>_<app>`） |
| `-o <path>` / `--output <path>` | 否 | 报告输出目录 |
| `-n <ids>` / `--core-id <ids>` | 否 | 核 ID：`'all'`、`'0-3'`、`'5'`（默认 core 0） |

## 输出目录结构

```
cannsim_<timestamp>_<app>/
├── cannsim.log              # 执行日志（含算子 stdout 输出）
├── log/                     # 硬件仿真日志
│   ├── AIC_*.log            # AI Core 互连
│   ├── L2cache_stats.log    # L2 Cache 统计
│   ├── STARS_*.log          # STARS 调度器
│   └── ub_log/              # Unified Buffer 日志
├── log_ca/                  # 核级别日志
│   ├── core0_summary_log    # Core 0 执行摘要
│   ├── core0.cubecore0_su_perf_summary_log
│   ├── mcu_log.dump         # MCU 执行 trace
│   └── stars_log*.dump      # STARS 详细日志
└── report/                  # 性能分析（需 --gen-report）
    └── trace_core0.json     # 指令流水线（Chrome Tracing 格式）
```

## 流水线 Trace 字段

在 Chrome 浏览器 `chrome://tracing` 中打开 `trace_core*.json`。

| 字段 | 说明 |
|------|------|
| VECTOR | 向量计算单元指令 |
| SCALAR | 标量计算单元指令 |
| Cube | 矩阵乘法单元指令 |
| MTE1 | 数据搬运：L1 → {L0A/L0B, UBUF} |
| MTE2 | 数据搬运：{DDR/GM, L2} → {L1, L0A/B, UBUF} |
| MTE3 | 数据搬运：UBUF → {DDR/GM, L2, L1}，L1 → {DDR/L2} |
| FIXP | 固定流水线：L0C → OUT/L1 |
| FLOWCTRL | 流程控制指令 |
| ICACHELOAD | 指令缓存未命中 |

导航：W=放大、S=缩小、A=左移、D=右移。

## 约束

- 仅支持单卡仿真（device ID 必须为 0）
- 仅支持 AI Core 计算算子（不支持 MC2 或 HCCL）
- 建议配置：16+ CPU 核、32GB+ 内存
- 无需安装驱动或固件
- 二进制兼容：相同 kernel 可在仿真器和真实硬件上运行

## 典型仿真耗时

| 算子类型 | 示例 | 大致耗时 |
|---------|------|---------|
| VECTOR（简单） | Softmax regbase | ~24s |
| CUBE（矩阵乘） | 非量化 M16N32K16 | ~31s |
| CV MIX（混合） | Attention 类 | ~94s |

## 常见问题

**仿真卡住或非常慢**：检查 CPU/内存资源。大算子多 tile 场景下每个核可能需要几分钟。

**直接运行报 "aclnnXxxGetWorkspaceSize failed"**：在非匹配硬件上直接运行二进制失败是正常现象，二进制仍可用于仿真。

**输出目录未创建**：确认当前目录有写权限。

**找不到 cannsim**：执行 `source <CANN_PATH>/set_env.sh` 配置 PATH。

**仿真过程中报错**：检查算子定义文件和安装是否正确。

**平台限制**：cannsim **仅支持 ascend950**，模拟 Ascend950 SoC (arch35) 指令流水线。不能用于 ascend910b、ascend310p 或其他平台。如需在 ascend910b 上测试，请使用物理硬件或 msprof 仿真。
