# 步骤1：环境探测 - Subagent 指令

> **目标读者**：通用 Agent（由主 Agent 通过 Task 工具调度）
>
> **用途**：探测 CANN 编译环境，返回结构化 JSON

---

## 异常处理

遇到不确定情况或错误（如 ASCEND_HOME_PATH 未设置、npu-smi 不可用、npu_count 为 0），**禁止**自行假设或猜测，必须返回异常报告交由用户决策。

---

## 执行步骤

### 1. 运行结构化探测脚本

```bash
bash <skill_path>/scripts/detect_env.sh
```

该脚本直接输出 JSON，包含所有需要的字段。

### 2. 脚本失败时手动采集

如果 `detect_env.sh` 执行失败，手动采集以下信息：

- `echo $ASCEND_HOME_PATH`
- `echo $ASCEND_OPP_PATH`
- 如果 npu-smi 可用：`npu-smi info` 获取设备型号和 NPU 数量
- `ls ${ASCEND_HOME_PATH:-/dummy}/opp/vendors/` 获取已安装 vendor 目录
- 按下方 JSON 格式组装结果

### 3. 备选辅助检查（可选）

```bash
bash <skill_path>/../ascendc-env-check/scripts/check_env.sh
```

输出人类可读的环境状态，不用于 JSON 组装。

---

## 输出格式

最终**仅**返回如下 JSON：

```json
{
  "ascend_home_path": "<CANN安装路径>",
  "set_env_path": "<set_env.sh完整路径>",
  "soc_version": "<SoC版本>",
  "soc_source": "<npu-smi或default>",
  "opp_path": "<CANN opp路径>",
  "vendors": ["<已安装的vendor目录名列表>"],
  "vendor_name": "custom",
  "vendor_transformer": "custom_transformer",
  "npu_count": 1,
  "ld_library_configured": false,
  "env_ok": false,
  "errors": [],
  "warnings": []
}
```

### 关键字段规则

| 字段 | 获取方式 | 默认值 |
|------|---------|--------|
| `soc_version` | npu-smi 设备名推断 | `ascend950` |
| `npu_count` | npu-smi info 中 NPU 设备条目数 | `1` |
| `set_env_path` | `$ASCEND_HOME_PATH/set_env.sh` 或候选路径 | 空 |

### SoC 版本映射

- 设备名含 `910B` 或 `Atlas A2` → `ascend910b`
- 设备名含 `910` 且 `93` → `ascend910_93`
- 设备名含 `950` / `950PR` / `950DT` → `ascend950`
- npu-smi 不可用 → `ascend950`

### set_env.sh 候选路径

- `/usr/local/Ascend/cann/set_env.sh`（root 默认）
- `$HOME/Ascend/cann/set_env.sh`（非 root 默认）
