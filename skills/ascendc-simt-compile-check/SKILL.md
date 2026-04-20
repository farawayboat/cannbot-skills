---
name: ascendc-simt-compile-check
description: SIMT 编译验证技能。用于验证对SIMT算子文件的修改是否能正确编译。通过执行编译命令并分析输出结果，快速判断修改是否引入编译错误。
---

# SIMT 编译验证技能

## 概述

本技能用于验证对SIMT算子文件的修改是否能正确编译。通过执行编译命令并分析输出结果，快速判断修改是否引入编译错误。

## 使用场景

- 修改SIMT kernel文件后验证编译
- API替换后确认兼容性
- 代码重构后检查正确性
- 提交代码前的最终验证

---

## 编译命令

### 标准格式

```bash
bash build.sh --opkernel --soc={平台} --ops={算子名}
```

### 参数说明

| 参数 | 值 | 说明 |
|------|-----|------|
| `--opkernel` | - | 编译算子kernel |
| `--soc` | `ascend950` | 目标平台（当前使用ascend950） |
| `--ops` | 算子名称 | 如 `max_pool3d_with_argmax_v2` |

### 执行位置

```bash
/mnt/workspace/gitCode/cann/ops-nn-ctype/build.sh
```

---

## 执行流程

### Step 1: 确认算子名称

从kernel文件路径提取算子名：

| 文件路径 | 算子名 |
|---------|--------|
| `pooling/max_pool3d_with_argmax_v2/op_kernel/arch35/*.h` | `max_pool3d_with_argmax_v2` |
| `pooling/max_pool3d_grad_with_argmax/op_kernel/arch35/*.h` | `max_pool3d_grad_with_argmax` |

规则：取 `op_kernel` 所在目录的父目录名

### Step 2: 执行编译

```bash
# 使用子agent执行，避免污染上下文
bash build.sh --opkernel --soc=ascend950 --ops={算子名}
```

### Step 3: 分析输出

#### 成功标志

```
[SUCCESS] Build binary success!
[SUCCESS] Build libs ophost_nn success!
Built target exe_compile_ascend950_*
```

#### 失败标志

```
[ERROR] ...
compilation terminated
error: ...
fatal error: ...
```

### Step 4: 返回结果

| 项目 | 内容 |
|------|------|
| 编译状态 | 成功/失败 |
| 生成文件 | 列出生成的 `.o` 文件 |
| 错误信息 | 完整错误日志 |
| 警告信息 | 非致命警告（如有） |

---

## 结果判断

### 编译成功

**判定条件**：
1. 日志包含 `[SUCCESS] Build binary success!`
2. 生成 `.o` 二进制文件
3. 无 `[ERROR]` 或 `compilation terminated`

**输出示例**：
```
编译状态：成功
生成文件：6个 .o 文件
错误：0
警告：4个（非致命）
```

### 编译失败

**判定条件**：
1. 日志包含 `error:` 或 `[ERROR]`
2. 出现 `compilation terminated`
3. 未生成二进制文件

**常见错误类型**：

| 错误类型 | 特征 | 处理方式 |
|---------|------|---------|
| 语法错误 | `error: expected ';'` | 检查代码语法 |
| 未声明标识符 | `error: use of undeclared identifier` | 检查API是否存在、头文件是否包含 |
| 类型不匹配 | `error: no matching function` | 检查API参数类型 |
| 链接错误 | `undefined reference` | 检查实现文件 |

---

## 子Agent执行规范

### 任务描述模板

```
请执行以下编译命令验证{算子名}算子：

```bash
bash build.sh --opkernel --soc=ascend950 --ops={算子名}
```

返回：
1. 编译是否成功
2. 关键编译输出
3. 错误信息（如有）
4. 警告信息（如有）
```

### 使用Task工具

```python
task(
    description="编译验证{算子名}",
    prompt="执行编译命令...",
    subagent_type="general"
)
```

---

## 批量验证

### 验证多个算子

```bash
for op in max_pool3d_with_argmax_v2 max_pool3d_grad_with_argmax; do
    echo "编译 $op..."
    bash build.sh --opkernel --soc=ascend950 --ops=$op
done
```

### 验证结果记录

| 算子名 | 编译状态 | 错误数 | 警告数 |
|--------|---------|--------|--------|
| max_pool3d_with_argmax_v2 | 成功 | 0 | 4 |
| max_pool3d_grad_with_argmax | 成功 | 0 | 3 |

---

## 与其他技能配合

### 工作流

```
1. ascendc-simt-api-analyze   # 分析API使用
2. ascendc-simt-cpp-to-c-conversion  # API转换
3. ascendc-simt-compile-check  # 编译验证  ← 本技能
4. 提交代码
```

### 验证时机

- **必须验证**：
  - 修改SIMT kernel文件后
  - 替换API后
  - 添加新功能后

- **建议验证**：
  - 重构代码后
  - 更新头文件后
  - 合并分支后

---

## 注意事项

1. **子Agent执行**：编译任务在子Agent中执行，避免污染主上下文
2. **编译时间**：完整编译可能需要1-3分钟
3. **平台选择**：当前统一使用 `ascend950` 平台
4. **构建目录**：生成文件在 `build/binary/ascend950/bin/ascend950/{算子名}/`
5. **清理缓存**：如遇奇怪错误，可尝试清理build目录后重新编译

---

## 常见问题

### Q: 编译命令找不到build.sh

**A**: 确认在正确的工作目录：`/mnt/workspace/gitCode/cann/ops-nn-ctype/`

### Q: 编译超时

**A**: 检查是否有死循环或大数组导致编译器优化困难

### Q: 只有警告没有错误

**A**: 警告通常不影响编译成功，但建议关注并修复

### Q: 如何清理重新编译

**A**: 
```bash
rm -rf build/
bash build.sh --opkernel --soc=ascend950 --ops={算子名}
```
