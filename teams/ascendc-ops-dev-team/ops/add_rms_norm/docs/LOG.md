# 开发日志 - AddRmsNorm

## 基本信息

| 项目 | 内容 |
|------|------|
| 算子名称 | add_rms_norm (AddRmsNorm) |
| 创建日期 | 2026-03-27 |
| 当前阶段 | 1.1 开发准备 |

---

## 用户原始需求

开发一个 addrmsnorm 算子（AddRmsNorm），实现 Add + RMS Normalization 的融合算子。

---

## 环境信息

### NPU 设备

| 项目 | 值 |
|------|-----|
| 芯片型号 | Ascend 910B3 |
| 设备数量 | 1 |
| 健康状态 | OK |
| npu-smi 版本 | 25.5.0 |
| HBM 使用 | 3456 / 65536 MB |
| Bus-Id | 0000:0A:00.0 |

### CANN 环境

| 项目 | 值 |
|------|-----|
| CANN 版本 | 9.0.0 (build: 20260311_000324498) |
| ASCEND_HOME_PATH | /home/developer/Ascend/cann-9.0.0 |
| ASCEND_OPP_PATH | /home/developer/Ascend/cann-9.0.0/opp |
| CANN Toolkit | 已安装，set_env.sh 存在 |
| CANN Ops | 已安装（7 个 vendors） |
| msprof | 可用 |
| cannsim | 可用 |

### 环境检查警告

- 自定义算子包 LD_LIBRARY_PATH 未配置（7个 vendor 均未配置，运行时按需配置即可）
- 日志打屏未开启（建议：`export ASCEND_SLOG_PRINT_TO_STDOUT=1`）

---

## 当前开发状态

| 项目 | 状态 |
|------|------|
| 当前阶段 | 1.1 开发准备 |
| 阶段状态 | 已完成 |
| 下一步 | 1.2 需求分析 |

---

## 阶段记录

### 1.1 开发准备 - 2026-03-27

- 算子目录 `ops/add_rms_norm/` 已创建
- 开发日志已初始化
- 环境检查已通过（Ascend 910B3, CANN 9.0.0, NPU 状态正常）
