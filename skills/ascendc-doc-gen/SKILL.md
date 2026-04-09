---
name: ascendc-doc-gen
description: 为 Ascend C 算子生成接口文档（README.md）。适用于算子直调开发模式。触发场景：编译测试通过后需要生成接口文档，或用户提到"生成算子文档"、"创建README"、"文档化算子"、"帮我写文档"（算子上下文）、"算子文档"时使用。
---

# Ascend C 算子接口文档生成

从算子源代码提取接口信息，生成结构化的中文 API 接口文档。

**适用场景**：Ascend C 算子直调开发模式（ops-direct-invoke）

**前置条件**：编译测试通过，以下文件均已就绪：
- `ops/{operator_name}/op_kernel/{operator_name}.cpp` — Kernel 实现代码
- `ops/{operator_name}/op_host/{operator_name}.cpp` — Host 端代码和参数处理逻辑
- `ops/{operator_name}/op_host/{operator_name}_tiling.h` — Tiling 数据结构定义
- `ops/{operator_name}/docs/DESIGN.md` — 设计文档（算法描述、参数说明、dtype 支持、约束条件）
- `ops/{operator_name}/gen_data.py` — 测试数据生成脚本（包含使用示例）

## 工作流程

```
信息提取 → 文档结构组装 → 文件生成 → 聊天界面展示
```

---

## 阶段 1: 信息提取

从以下源文件中提取接口文档所需的全部信息。**MUST** 逐一读取这些文件，不可跳过。

### 1.1 从 `op_host/{operator_name}.cpp` 提取函数签名和参数

找到 Host 端的主函数定义（通常是 `void {operator_name}(...)` 或 `at::Tensor {operator_name}(...)`）。

**提取内容**：
- 函数名
- 参数列表（含类型和参数名）
- 返回类型
- 参数的语义说明（从注释或代码逻辑推断）

**示例**：
```cpp
void add_custom(at::Tensor& output, const at::Tensor& input1, const at::Tensor& input2) {
  // 实现代码
}
```
→ 签名: `add_custom(output, input1, input2) → void`

**C++ 类型到文档类型映射**：

| C++ 类型 | 文档类型 | 说明 |
|---------|---------|------|
| `at::Tensor&` | *Tensor* | 输出张量（原地修改） |
| `const at::Tensor&` | *Tensor* | 输入张量 |
| `int64_t` / `int` | *int* | 整数参数 |
| `float` / `double` | *float* | 浮点参数 |
| `bool` | *bool* | 布尔参数 |
| `const std::vector<int64_t>&` | *list[int]* | 整数列表 |

### 1.2 从 `op_host/{operator_name}_tiling.h` 提取 Tiling 参数

找到 Tiling 数据结构定义（通常是 `struct {OpName}TilingData`）。

**提取内容**：
- Tiling 参数名称和类型
- 参数的含义（从结构体成员名推断）
- 是否为可配置参数

**示例**：
```cpp
struct AddCustomTilingData {
  uint32_t tiling_size;
  uint32_t block_size;
  uint32_t repeat_times;
};
```

### 1.3 从 `docs/DESIGN.md` 提取算法和设计信息

**提取内容**：

| 提取项 | 设计文档章节 | 文档用途 |
|--------|------------|---------|
| 算法描述 / 数学公式 | § 1 算子设计 | 功能描述段落 |
| 参数语义说明 | § 1.2 API 映射 / 接口定义 | 参数说明段落 |
| 支持的数据类型 | § 0.1 基本信息 | 支持的数据类型段落 |
| 输入输出 shape 约束 | § 1 算子设计 / § 2 Tiling 策略 | Shape 段落 |
| 有效输入范围 / 约束 | § 4 风险评估 / 注意事项 | 约束条件段落 |

### 1.4 从 `op_host/{operator_name}.cpp` 提取运行时约束

搜索所有参数检查语句（通常是 `ASCEND_CHECK` 或 `ASCEND_LOGE` 等），提取：

| 检查内容 | 文档用途 |
|---------|---------|
| 维度检查（`ndim == N`） | Shape 约束 |
| dtype 检查（`dtype == DT_FLOAT16`） | 支持的数据类型 |
| 值域检查（数值范围限制） | 约束条件 |
| 参数互斥/依赖关系 | 约束条件 / 参数说明 |

### 1.5 从 `gen_data.py` 提取使用示例

找到最简洁且完整的调用示例（通常在 `main()` 或 `test_*()` 函数中）。

**提取内容**：
- 输入 tensor 构造方式（shape、dtype、device）
- 算子调用语句
- 输出处理和验证方式

**示例**：
```python
input1 = np.random.randn(1, 128).astype(np.float16)
input2 = np.random.randn(1, 128).astype(np.float16)
output = add_custom(input1, input2)
```

---

## 阶段 2: 文档结构组装

按以下 **固定结构** 组装文档内容。**文档正文使用中文**。

### 文档模板

详见 [`templates/readme-template.md`](templates/readme-template.md)

### 各段落详细规范

详见 [`templates/section-guidelines.md`](templates/section-guidelines.md)

---

## 阶段 3: 文件生成

将组装好的文档写入：

```
ops/{operator_name}/docs/README.md
```

**文件写入规则**：
- 如果 README.md 已存在，**覆盖**旧内容
- 使用 UTF-8 编码
- 数学公式使用标准 LaTeX 语法（`$...$` 行内，`$$...$$` 块级）

---

## 阶段 4: 在交互界面展示文档（MANDATORY）

文件生成后，**MUST** 将完整的 README.md 内容直接输出到聊天界面中。

**展示格式**：

```
### 接口文档已生成

文件路径: `ops/{operator_name}/docs/README.md`

<完整 README.md 内容>
```

**要求**：
1. 展示完整文档内容，不要截断
2. 展示文件路径供用户查看
3. 如果某个段落因信息不足无法填写，用 `[TODO: ...]` 标注并提醒用户补充

---

## 完整示例

以下是一个假设的 `add_custom` 算子的接口文档示例：

````markdown
# add_custom 算子接口文档

## 功能描述

逐元素计算两个输入张量的和。

$$
\text{output} = \text{input1} + \text{input2}
$$

## 函数签名

\`\`\`cpp
void add_custom(at::Tensor& output, const at::Tensor& input1, const at::Tensor& input2)
\`\`\`

## 参数说明

- **output** (*Tensor*) – 输出张量，存储计算结果。形状与输入相同。
- **input1** (*Tensor*) – 第一个输入张量。
- **input2** (*Tensor*) – 第二个输入张量。

## 支持的数据类型

`float16`, `float32`

## 输入输出 Shape

- **输入**: (N, C, H, W) 或任意形状，两个输入 shape 必须相同
- **输出**: 与输入 shape 相同

## 约束条件

- input1 和 input2 的 shape 必须完全相同
- 仅支持 float16 和 float32 数据类型
- 输出张量必须预先分配，大小与输入相同

## 使用示例

\`\`\`python
import numpy as np
from ascend_kernel import add_custom

# 构造输入
input1 = np.random.randn(1, 128).astype(np.float32)
input2 = np.random.randn(1, 128).astype(np.float32)
output = np.zeros_like(input1)

# 调用算子
add_custom(output, input1, input2)

# 输出结果
print(output)
\`\`\`

## 返回值

*void* – 无返回值，结果存储在 output 张量中。

## 性能特性

- **支持芯片**: Ascend910B, Ascend950
- **Tiling 策略**: 按 (N, C) 维度进行多核切分，每个核处理 (1, C/num_cores) 的数据
- **内存占用**: UB 内存占用约 256KB（用于双缓冲）

## 注意事项

- 输出张量必须预先分配，不会自动创建
- 输入和输出张量必须在同一设备上（NPU）
- 数据必须 32 字节对齐
````

---

## 检查清单

文档生成后按以下清单逐项验证：

- [ ] **签名一致性**: C++ 函数签名与 `op_host/{operator_name}.cpp` 完全一致
- [ ] **参数完整性**: 每个参数都有类型标注和中文语义描述
- [ ] **dtype 准确**: 支持的数据类型与 op_host 检查语句和 DESIGN.md 一致
- [ ] **Shape 清晰**: 输入输出 shape 描述使用了有语义的维度符号
- [ ] **约束完整**: 所有参数检查的条件都已体现
- [ ] **示例可运行**: 使用示例中的代码是从 gen_data.py 中提炼的可执行代码
- [ ] **返回值明确**: 返回类型、shape、dtype 都已说明
- [ ] **中文表述**: 功能描述、参数说明、约束条件、返回值均使用中文
- [ ] **文件已生成**: README.md 已写入 `ops/{operator_name}/docs/README.md`
- [ ] **已在聊天界面展示完整文档内容**

## 反模式清单

- **NEVER** 编造参数或 dtype 信息，所有信息必须从源代码提取
- **NEVER** 跳过参数检查约束的提取
- **NEVER** 使用与 op_host 函数签名不一致的参数名或类型
- **NEVER** 省略使用示例段落
- **NEVER** 仅输出文件路径而不在聊天界面展示完整文档内容
- **NEVER** 修改算子源代码，本 skill 是只读文档生成
- **NEVER** 使用英文撰写文档正文（标题签名、代码、数学公式除外）

## 可读取文件范围

| 文件 | 读取内容 |
|------|---------|
| `op_host/{operator_name}.cpp` | 函数签名、参数检查语句 |
| `op_host/{operator_name}_tiling.h` | Tiling 数据结构定义 |
| `docs/DESIGN.md` | 算法描述、参数说明、dtype、约束 |
| `gen_data.py` | 使用示例 |
