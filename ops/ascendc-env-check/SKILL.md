---
name: ascendc-env-check
description: Ascend C 算子开发环境检查技能。用于：(1) 通过 npu-smi 查询 NPU 设备信息（设备列表、状态、资源使用），(2) 检查 CANN 环境配置（CANN Toolkit、Ops、自定义算子包），(3) 验证开发依赖是否完整。触发关键词：环境检查、NPU设备、npu-smi、CANN安装、设备查询、资源监控、检查CANN环境变量。
---

# Ascend C 环境检查

快速检查开发环境配置和 NPU 设备状态。

## Clean-room 安全模式

当用户或 workflow 明确禁止参考历史同名实现、外部同名目录或外部同名算子包时，必须使用安全模式：

- 只运行 `npu-smi info` 或 `scripts/npu_info.sh` 获取 NPU 设备信息。
- 只记录 `ASCEND_HOME_PATH`、`ASCEND_OPP_PATH` 是否配置；如需路径，确认任务允许后再记录。
- 不运行 `scripts/check_env.sh`，因为该脚本会枚举 custom OPP vendors 和 op_api 库。
- 不列出 `$ASCEND_HOME_PATH/opp/vendors`、`ASCEND_CUSTOM_OPP_PATH`、vendor 名称、自定义算子包、外部 op_api/lib 路径或任何外部同名包/目录。

## 工作流程

```
环境检查
    │
    ├─ NPU 设备检查
    │   └─ npu-smi list / scripts/npu_info.sh
    │
    └─ CANN 环境检查
        └─ scripts/check_env.sh
```

## NPU 设备检查

### 快速命令

```bash
# 查看设备详细信息（包含设备列表）
npu-smi info

# 监控设备资源
npu-smi top
```

### 脚本工具

```bash
# 综合 NPU 信息（推荐）
bash scripts/npu_info.sh
```

详细命令参数见 [npu_commands.md](references/npu_commands.md)，npu-smi 不可用时的回退方案见 [asys_commands.md](references/asys_commands.md)

## CANN 环境检查

```bash
# 完整环境检查（推荐）
bash scripts/check_env.sh
```

### 检查项

| 检查项 | 说明 | 必需 |
|--------|------|------|
| ASCEND_HOME_PATH | CANN Toolkit 路径 | 是 |
| ASCEND_OPP_PATH | CANN Ops 路径 | 运行时必需 |
| 自定义算子包 | op_api 库 | 运行自定义算子必需 |
| CANN 工具 | msprof/cannsim | 可选 |

> ⚠️ **注意**：官方环境变量为 `ASCEND_HOME_PATH`，不是 `ASCEND_HOME`。部分旧文档或示例代码可能使用 `ASCEND_HOME`，这是错误用法。

详细环境配置见 [env_config_guide.md](references/env_config_guide.md)

## 诊断脚本

| 脚本 | 用途 |
|------|------|
| `scripts/npu_info.sh` | NPU 设备信息综合查询 |
| `scripts/check_env.sh` | CANN 环境配置检查 |

## 常见问题

- **NPU 不可见**：检查 `npu-smi list` 是否能识别设备
- **算子运行失败**：优先运行 `check_env.sh` 检查环境配置
- **设备被占用**：使用 `npu-smi info` 查看设备状态

详细排查见 [troubleshooting.md](references/troubleshooting.md)
