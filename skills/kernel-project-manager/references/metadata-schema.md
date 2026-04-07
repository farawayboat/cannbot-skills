# 元数据格式规范

本文档描述了开发需求文档的 YAML 元数据格式规范。

## 1. 元数据位置

开发需求文档的头部,必须包含 YAML 前置数据,用 `---` 符号包围。

例如:
```markdown
---
requirement_name: basic_matmul development
project_name: basic_matmul
ops_name: basic_matmul
description: 基于昇腾 tensor api 开发支持不同数据类型的matmul算子
---
```

## 2. 元数据字段

### 必需字段（共4个）

| 字段 | 类型 | 说明 | 示例 |
|------|------|------|------|
| `requirement_name` | string | 需求名称（用于显示和日志） | `basic_matmul development` |
| `project_name` | string | 工程目录名（在 ops/ 下创建） | `basic_matmul` |
| `ops_name` | string | 算子名称（用于 kernel 函数命名） | `basic_matmul` |
| `description` | string | 需求描述（用于文档和注释） | `基于昇腾 tensor api...` |

### 无可选字段

**说明**：元数据仅用于快速获取开发需求的核心信息,详细的算子接口、约束、实现方案等需要阅读需求文档正文。

## 3. 字段详细说明

### requirement_name
- **用途**: 用于显示、日志和注释
- **格式**: 字符串
- **建议**: 简洁明了
- **示例**: 
  - `basic_matmul development`
  - `softmax operator implementation`

### project_name
- **用途**: 工程目录名称,将决定创建的目录路径（`ops/{project_name}/`）
- **约束**: 
  - 必须符合目录命名规范（小写字母、数字、下划线）
  - 不能为空字符串
  - 不能包含空格或特殊字符
- **示例**: 
  - `basic_matmul`
  - `softmax_op`
  - `layer_norm`

### ops_name
- **用途**: 算子名称,用于 kernel 函数命名和文件生成
- **影响**:
  - 生成 kernel 文件名: `kernel_{ops_name}.cpp`
  - 生成 kernel 函数名: `{ops_name}KernelLaunch`
- **约束**:
  - 必须符合 C++ 函数命名规范
  - 建议使用小写字母、数字、下划线
- **示例**: 
  - `basic_matmul` → 生成 `kernel_basic_matmul.cpp`
  - `softmax` → 生成 `kernel_softmax.cpp`
  - `add_op` → 生成 `kernel_add_op.cpp`

### description
- **用途**: 需求描述,用于 README 文件和代码注释
- **格式**: 字符串
- **建议**: 简洁明了,1-2 句话
- **示例**: 
  - `基于昇腾 tensor api 开发支持不同数据类型的matmul算子`
  - `实现标准的 softmax 激活函数`

## 4. 命名规范

### project_name 命名规范
```
✅ 正确示例:
- basic_matmul
- softmax_op
- layer_norm_v2
- add_123

❌ 错误示例:
- Basic_Matmul (包含大写)
- basic-matmul (包含连字符)
- basic matmul (包含空格)
- _basic (以下划线开头)
```

### ops_name 命名规范
```
✅ 正确示例:
- basic_matmul
- softmax
- add_op

❌ 错误示例:
- 123op (以数字开头)
- op-name (包含连字符)
```

## 5. 完整示例

### 示例 1: Matmul 算子
```yaml
---
requirement_name: basic_matmul development
project_name: basic_matmul
ops_name: basic_matmul
description: 基于昇腾 tensor api 开发支持不同数据类型的matmul算子
---
```

生成的工程:
- 目录: `ops/basic_matmul/`
- Kernel 文件: `kernel_basic_matmul.cpp`
- Golden 计算: 需要阅读需求文档实现

### 示例 2: Softmax 算子
```yaml
---
requirement_name: softmax operator
project_name: softmax_op
ops_name: softmax
description: 实现标准的 softmax 激活函数
---
```

生成的工程:
- 目录: `ops/softmax_op/`
- Kernel 文件: `kernel_softmax.cpp`
- Golden 计算: 需要阅读需求文档实现

### 示例 3: 自定义算子
```yaml
---
requirement_name: custom op development
project_name: my_custom_op
ops_name: my_custom_op
description: 实现自定义的特殊算子
---
```

生成的工程:
- 目录: `ops/my_custom_op/`
- Kernel 文件: `kernel_my_custom_op.cpp`
- Golden 计算: 需要阅读需求文档实现

## 6. 元数据提取

使用脚本提取元数据：
```bash
python3 skills/ascendc-kernel-project/scripts/extract_metadata.py DevelopmentRequirement/basic_matmul.md
```

输出示例:
```json
{
  "requirement_name": "basic_matmul development",
  "project_name": "basic_matmul",
  "ops_name": "basic_matmul",
  "description": "基于昇腾 tensor api 开发支持不同数据类型的matmul算子"
}
```

## 7. 重要提示

1. **元数据用于快速识别**: 只包含核心信息,详细内容在文档正文
2. **ops_name 影响**:
   - 生成的文件名和函数名
   - 需要根据需求文档实现 golden 计算逻辑
3. **project_name 规范**: 必须符合目录命名规范
4. **description 简洁**: 1-2 句话即可
5. **详细需求**: 算子公式、接口、约束、实现方案等需要阅读需求文档正文
6. **Golden 实现**: 必须阅读需求文档,理解算子的计算公式和逻辑后手动实现
