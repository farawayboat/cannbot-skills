# {OP_NAME} 白盒测试设计

## 概览
- 平台: {platform}
- 覆盖档位: {low|medium|high}
- 代码路径数: {N_code_paths}
- 总分支数（tiling keys）: {N_branches}
- 预估用例数: {M}

---

## 一、算子理解（请人工确认 AI 理解是否正确）

### 1.1 算子功能
{用 1-2 句话描述算子做什么，输入什么，输出什么}

### 1.2 代码路径总览

| code_path | 描述 | tiling 函数 | kernel 函数 | 分支数 | key 范围 |
|-----------|------|-----------|-----------|-------|---------|
| {id_1} | {description} | {tiling.cpp:L10} | {kernel.h:L200} | {40} | {0~4111} |
| {id_2} | {description} | {tiling.cpp:L30} | {kernel.h:L400} | {32} | {1000000~1011111} |
| **合计** | | | | **{N}** | |

### 1.3 Tiling 路由逻辑
描述 tiling 代码如何根据输入条件选择不同的代码路径：

```
输入 (shape, dtype, attrs)
  │
  ├─ 条件 A → code_path: {id_1}
  │   └─ 内部通过 thresholds 区分: fullload vs 分段
  │
  ├─ 条件 B → code_path: {id_2}
  │
  └─ 条件 C → code_path: {id_3}
```

### 1.4 Registered Keys 分布（按源文件）

| 源文件 | TilingData 类 | 数量 | key 范围 | 说明 |
|--------|--------------|------|---------|------|
| {file1} | {TilingData} | {40} | {0~4111} | {code_path: id_1} |
| **合计** | | **{total}** | | |

### 1.5 Tiling Key 编码规则
{描述 key 编码公式，说明每个 code_path 内 key 的变化由什么决定（可选输入组合）}

---

## 二、用例分布全景

### 2.1 代码路径用例分配表

| # | code_path | 描述 | 分支数 | 共享阈值数 | 参数维度 | 展开方式 | 矩阵用例 | 保底用例 | 合计 |
|---|-----------|------|-------|----------|---------|---------|---------|---------|------|
| 1 | {id_1} | {desc} | {40} | {2} | shape(9)×dtype(3)×... | {low} | {10} | {30} | {40} |
| **合计** | | | **{N}** | | | | **{X}** | **{Y}** | **{T}** |

### 2.2 覆盖维度分布

| 维度 | 覆盖情况 |
|------|---------|
| **dtype** | {列出所有 dtype 及覆盖的 code_path} |
| **quant_mode** | {static: N 个 code_path, dynamic: M 个} |
| **shape 边界** | {列出关键阈值} |
| **data_range** | 作为矩阵维度，6 种模式自然覆盖 |

### 2.3 用例预算总计

| 类别 | 数量 | 占比 |
|------|------|------|
| 代码路径矩阵 | {X} | {%} |
| 分支保底 | {Y} | {%} |
| 负向用例 | {W} | {%} |
| **总计** | **{T}** | 100% |

---

## 三、逐代码路径测试策略

### code_path: {id_1} — {description}
**源码位置**: {tiling_ref}, {kernel_ref}
**分支数**: {N} 个 tiling key

#### 共享阈值 ({count})
| # | 值 | 类型 | 层级 | 源码位置 | 展开的边界值 |
|---|-----|------|------|----------|-------------|
| 1 | 5120 | branch_split | tiling | tiling.cpp:L145 | 5119, 5120, 5121 |

#### 参数空间 (param_space)
| 维度 | 取值 | 说明 |
|------|------|------|
| x_dtype | int32, bfloat16, float16 | 输入数据类型 |
| dst_type | 0, 1, 2 | 输出类型编号 |
| data_range | ref:global (6 种) | 数据范围模式 |

#### 分支列表 (branches)
| key | condition | 描述 |
|-----|-----------|------|
| 0 | has_scale=F, has_bias=F | 无可选输入 |
| 100 | has_scale=T, has_bias=F | 仅 scale |

#### 矩阵维度 & 展开
- shape: {N} 个边界值 + {M} 个 random
- 参数维度: {列出}
- data_range: 6 个值
- **展开方式**: {low: one-at-a-time} → {N} 行
- **分支分配**: round-robin {K} 个 unique conditions
- **保底**: {P} 条

---

## 四、负向用例

| # | 触发器 | 变异类型 | 预期结果 |
|---|--------|----------|----------|
| 1 | {trigger_id} | {mutation} | 预期失败：{reason} |
