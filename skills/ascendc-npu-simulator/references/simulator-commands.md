# 仿真命令参考

## 基本命令格式

```bash
cannsim record <executable> [options]
```

---

## 命令参数详解

### 必选参数

| 参数 | 说明 | 示例 |
|------|------|------|
| `<executable>` | 可执行文件路径 | `./ascendc_kernels_bbit` |

### 可选参数

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `-s <chip>` | 目标芯片型号 | 必须指定 |
| `--gen-report` | 生成性能报告 | 不生成 |
| `-o <dir>` | 输出目录 | `cannsim_*` |

---

## 芯片型号参数

### 支持的芯片型号

| 参数值 | 芯片型号 |
|--------|---------|
| `Ascend950` | Ascend 950 系列 |

### 使用示例

```bash
# Ascend 950 仿真
cannsim record ./ascendc_kernels_bbit -s Ascend950 --gen-report
```

---

## 输出目录结构

### 默认输出

```bash
cannsim record ./ascendc_kernels_bbit -s Ascend950 --gen-report
```

生成目录：
```
./cannsim_<timestamp>/
├── cannsim.log           # 仿真日志
└── report/               # 性能报告
    └── trace_core0.json  # 指令流水图
```

### 指定输出目录

```bash
cannsim record ./ascendc_kernels_bbit -s Ascend950 --gen-report -o ./output
```

---

## 完整工作流程

### 步骤 1：编译算子

```bash
mkdir build && cd build
cmake .. && make -j
```

### 步骤 2：设置库路径

```bash
export LD_LIBRARY_PATH=$(pwd)/lib:$LD_LIBRARY_PATH
```

### 步骤 3：运行仿真

```bash
cannsim record ./ascendc_kernels_bbit -s Ascend950 --gen-report
```

### 步骤 4：查看结果

```bash
# 查看日志
cat cannsim_*/cannsim.log

# 查看性能报告
# 在 Chrome 浏览器打开 chrome://tracing，拖入 trace_core0.json
```

---

## 命令返回值

### 返回码说明

| 返回码 | 说明 |
|--------|------|
| 0 | 成功 |
| 非 0 | 失败，查看日志了解详情 |

### 错误处理

```bash
# 检查返回值
cannsim record ./ascendc_kernels_bbit -s Ascend950 --gen-report
if [ $? -ne 0 ]; then
    echo "仿真失败，请查看日志"
    cat cannsim_*/cannsim.log
fi
```
