# 算子类别判断指南

## 判断顺序

**正确流程**：
1. **先判断算子类别**：从 MD 文档功能描述判断类别
2. **后提取输出 dtype**：根据类别从 MD 文档参数说明提取 dtype

## 四大类定义

| 类别 | 定义 | 特征 | dtype 配置 |
|------|------|------|-----------|
| **非计算类** | 数据搬移/Cast，无数值计算 | 二进制一致验收 | `all_dtype` |
| **计算类** | 数值计算操作 | 根据输出dtype区分子类 | 从 MD 文档提取 |
| **量化类** | 量化/反量化操作 | dtype转换 | 从 MD 文档提取 |
| **随机类** | 随机数生成 | 分布检验 | `all_dtype` |

## 判断流程

### 第一步：判断算子类别（从功能描述）

```
从 aclnn 接口 MD 文档功能描述判断
├─ 功能描述包含"随机"、"分布生成"？
│   └─ 是 → 随机类（使用 all_dtype）
├─ 功能描述包含"搬运"、"拷贝"、"转置"、"Shape"？
│   └─ 是 → 非计算类（使用 all_dtype）
├─ 功能描述包含"量化"、"反量化"、"Q/DQ"？
│   └─ 是 → 量化类（需提取输出 dtype）
└─ 功能描述包含数值计算？
    └─ 是 → 计算类（需提取输出 dtype）
```

### 第二步：提取输出 dtype（根据类别）

**非计算类/随机类**：
- 使用 `all_dtype` 统一配置
- 无需从 MD 文档提取具体 dtype

**计算类/量化类**：
- 从 MD 文档参数说明提取输出 dtype 全集
- 根据输出 dtype 进一步划分子类

```
计算类子类划分（根据输出 dtype）
├─ 输出dtype为int型 → 整数计算类（BinaryCompareStandard）
└─ 输出dtype为float型 → 浮点计算类

量化类子类划分（根据输出 dtype）
├─ 输出dtype为int型 → 整数型量化（atol=1）
└─ 输出dtype为float型 → 浮点型量化
```

## 各类别详细判断

### 非计算类

**判断关键词**：
- 复制、拷贝、搬运
- 调换、转置、Permute
- 扁平化、切片
- Shape 操作

**典型算子**：
| 算子 | 功能 |
|------|------|
| Copy | 数据复制 |
| Transpose | 维度交换 |
| Reshape | 形状变换 |
| Slice | 数据切片 |
| Concat | 数据拼接 |
| Cast | 类型转换（无计算） |

**精度标准**：BinaryCompareStandard（二进制一致）

### 计算类

**判断关键词**：
- 加减乘除、数学运算
- 矩阵运算、向量运算
- 归一化、激活函数
- 统计计算

**子类划分**：

| 子类 | 输出dtype | 精度标准 |
|------|-----------|---------|
| 整数计算类 | int8/int16/int32/int64 | BinaryCompareStandard |
| 浮点计算类 | float16/bfloat16/float32 | BenchmarkCompareStandard |

**典型算子**：
| 算子 | 子类 |
|------|------|
| Add/Sub/Mul/Div | 浮点计算类 |
| MatMul | 浮点计算类 |
| Softmax | 浮点计算类 |
| LayerNorm | 浮点计算类 |
| Relu/Sigmoid | 浮点计算类 |
| 整数加法 | 整数计算类 |

### 量化类

**判断关键词**：
- Quantize、Dequantize
- Q、DQ
- 量化、反量化
- Scale、Zero-point

**子类划分**：

| 子类 | 输出dtype | 精度标准 |
|------|-----------|---------|
| 整数型量化 | int4/int8/int16 | atol=1 |
| 浮点型量化 | float16/bfloat16/float32 | BenchmarkCompareStandard |

**典型算子**：
| 算子 | 子类 |
|------|------|
| Quantize | 整数型量化（输出int） |
| Dequantize | 浮点型量化（输出float） |
| FakeQuant | 浮点型量化 |

### 随机类

**判断关键词**：
- Rand、Randn
- Uniform、Normal
- 随机数、分布生成

**典型算子**：
| 算子 | 分布类型 |
|------|---------|
| Rand | 均匀分布 |
| Randn | 正态分布 |
| Uniform | 均匀分布 |
| Normal | 正态分布 |

**精度标准**：p_value=0.01（KS检验）

## 文档分析要点

### 从 aclnn MD 文档分析（按顺序）

**第一步：判断算子类别**

关键章节：
- 算子功能描述
- 算子数学公式

分析要点：
- 功能描述关键词匹配（随机/搬运/量化/计算）
- 数学公式确认计算类型

**第二步：提取输出 dtype**

关键章节：
- 输入输出参数说明

分析要点：
- 对于计算类/量化类：提取输出参数的 dtype 列表
- 对于非计算类/随机类：无需提取，使用 `all_dtype`

### 示例分析

**示例：aclnnAdd.md**

```
第一步（判断类别）：
功能描述：对两个张量执行逐元素加法运算
关键词：加法 → 计算类

第二步（提取 dtype）：
输出参数：y（dtype: float16/float32/bfloat16/int64）
dtype 全集：float16、float32、bfloat16、int64

子类划分：
- float16/float32/bfloat16 → 浮点计算类
- int64 → 整数计算类（BinaryCompareStandard）
```

**示例：aclnnQuantize.md**

```
第一步（判断类别）：
功能描述：将浮点张量量化为整数
关键词：量化 → 量化类

第二步（提取 dtype）：
输出参数：output（dtype: int8/int16）
dtype 全集：int8、int16

子类划分：整数型量化（atol=1）
```

**示例：aclnnTranspose.md**

```
第一步（判断类别）：
功能描述：交换张量的两个维度
关键词：维度交换 → 非计算类

第二步（dtype 配置）：
非计算类使用 all_dtype，无需提取具体 dtype
```

## 特殊情况处理

### 融合算子

融合算子按主导功能判断：
- 计算主导 → 计算类
- 搬运主导 → 非计算类

### 多输出算子

多输出dtype不同时：
- 主输出决定类别
- 或拆分为多个精度标准

### 条件分支算子

存在条件分支时：
- 各分支分别判断
- 记录所有可能的类别