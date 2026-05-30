# NPU 命令速查

## 推荐原则

> **优先使用结构化子命令（`-t` + key:value 格式），避免直接解析 `npu-smi info` 表格输出。**
>
> 原因：`npu-smi info` 主表格的格式随驱动版本变化（列宽、换行、字段名等），脚本解析极易失效。`-t` 子命令返回稳定的 key:value 格式，更适合自动化处理。

## 常用 npu-smi 命令

### 设备查询

```bash
# 查看设备映射（推荐用于脚本获取设备列表）
npu-smi info -m

# 查看所有设备详细信息（人类阅读用，不推荐脚本解析）
npu-smi info

# 查看指定设备信息
npu-smi info -i 0

# 查看设备健康状态（key:value 格式，脚本友好）
npu-smi info -t health -i 0
```

### 资源监控

```bash
# 实时监控（每秒刷新）
npu-smi top

# 查看内存使用（key:value 格式）
npu-smi info -t memory -i 0

# 查看设备温度（key:value 格式）
npu-smi info -t temp -i 0

# 查看设备功耗（key:value 格式）
npu-smi info -t power -i 0

# 查看资源使用率（key:value 格式）
npu-smi info -t usages -i 0
```

### 进程管理

```bash
# 查看占用 NPU 的进程（依赖表格格式，有变化风险）
npu-smi info -t usages -i <device_id>

# 强制释放进程
npu-smi release -i 0 -p <pid>
```

### 设备管理

```bash
# 锁定/解锁设备
npu-smi lock -i 0
npu-smi unlock -i 0

# 查看设备性能模式
npu-smi perf

# 设置性能模式
npu-smi perf -i 0 -m <mode>
```

## 输出格式

### 结构化输出（推荐用于脚本）

`-t` 子命令返回 key:value 格式，例如 `npu-smi info -t health -i 0`：

```
NPU ID                         : 0
Chip Count                     : 1
Health                         : OK
Chip ID                        : 0
```

### 表格输出（人类阅读用）

`npu-smi info` 返回表格格式，例如：

```
+------+---------------+--------+--------+--------+
| ID   | Name          | Health | Power  | Temp   |
+------+---------------+--------+--------+--------+
| 0    | Ascend910     | OK     | 125W   | 58C    |
+------+---------------+--------+--------+--------+
```

> ⚠️ **警告**：此表格格式在不同驱动版本下可能变化（跨行、列宽调整等），**禁止在脚本中通过 awk/regex 解析此格式**。

## 设备 ID 映射

- 设备 ID 从 0 开始（`npu-smi info -m` 显示）
- 芯片 ID（chip_id）可能与设备 ID 不同
- 多卡环境注意配置 `ASCEND_DEVICE_ID` 环境变量
