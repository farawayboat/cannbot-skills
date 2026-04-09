# Kernel Decomposition 指南

MasterAgent 在编写 design.md 时，根据算子复杂度决定是否启用分段开发模式。

## 触发条件

当以下任一条件满足时，design.md 必须包含 Kernel Decomposition 章节：
1. **计算单元 >= 2**（如 ascend950 多个 VF、ascend910b 多个计算函数）
2. **单个计算单元较复杂，值得独立验证**（如 ascend910b 单个 Compute 包含多步链式计算、ascend950 单个 VF 逻辑较重）
3. **用户显式要求**分段开发

不触发时（如简单 elementwise 仅 1 个 VF 且逻辑简单），不写此章节，走原有 Phase 2 流程。

## Fragment Table 格式

```markdown
## Kernel Decomposition

### 触发判定
- 触发原因: {计算单元>=2 / 单个计算单元复杂度高 / 用户要求}
- 计算单元数量: {N}

### Fragment Table

| # | fragment_name | type | input tensors | output tensors | core APIs | math definition |
|---|--------------|------|---------------|----------------|-----------|-----------------|
| 1 | {name} | {data_move|compute} | {tensor_spec} | {tensor_spec} | {API list} | {formula} |

### 依赖关系
{列出 fragment 间是否可以并行，以及原因}
```

## 字段说明

### fragment_name
- snake_case，描述该 fragment 的核心操作
- 约定前缀：`copy_in`/`copy_out` 用于数据搬运，`vf_` 前缀用于 950 的 VF，`compute_` 前缀用于 910b 的计算函数
- 示例：`copy_in`, `vf_cast`, `vf_mul_add`, `compute_reduce`, `copy_out`

### type
- `data_move`：纯数据搬运（DataCopy、DataCopyPad），验证时使用 bit-exact 比较
- `compute`：包含计算操作（Cast、Mul、Add、Reduce 等），验证时使用精度容差

### input/output tensors
- 格式：`name[shape](dtype)`，如 `x_local[tile_len](half)`
- 标明数据所在空间：GM 空间写 `x[M,K]`，UB 空间写 `x_local[tile_len]`
- 这定义了 fragment 的**验证边界**：gen_data.py 按此生成数据

### core APIs
- 列出该 fragment 使用的主要 AscendC API
- 用于知识注入时筛选相关 pitfalls 和 API 文档

### math definition
- 该 fragment 的数学定义，verify_result.py 的 golden 脚本实现此公式
- data_move 类型固定写 `memcpy`
- compute 类型写具体公式，如 `float(x)`、`y * scale`、`sum(x) / N`

## 依赖关系判定

**默认规则**：所有 fragment 可并行开发验证。
- 原因：每个 fragment 的直调验证使用独立构造的输入数据，不依赖其他 fragment 的输出
- 数据流上的先后关系不影响并行性（CopyIn 的输出是 VF 的输入，但 VF 的验证用独立构造的 UB 数据）

**例外**：如果某个 fragment 的正确性依赖另一个 fragment 的特定输出格式（如特殊对齐、padding 模式），需标注依赖。

## 组装契约（Assembly Contract）

Fragment 代码必须遵循以下约定，确保 assembly 阶段可稳定组装：

### 方法签名固定
- 骨架中的 stub 方法签名即为最终签名，fragment 实现必须匹配
- `data_move` 类型：`void CopyIn(int32_t idx)` 或 `void CopyOut(int32_t idx)`
- `compute` 类型：`void Compute_{FragmentName}(int32_t idx)`
- fragment .asc 中的同名方法签名必须一致（参数类型、返回值）

### 变量命名规范
- Fragment .asc 中的局部变量使用 `frag_` 前缀：`frag_inLocal`, `frag_outLocal`, `frag_tmpBuf`
- assembly 时将 `frag_` 前缀替换为骨架中的实际成员变量名（纯文本替换，不做语义分析）
- 骨架 skeleton 的成员变量命名在 design.md 的 Kernel Decomposition 章节中预定义

### TilingData 字段由骨架定义
- 每个 fragment 在 design.md 中声明自己需要的 TilingData 字段
- skeleton 阶段已将所有字段合并到完整 TilingData struct 中并生成代码
- fragment .asc 的最小 TilingData 字段名必须与骨架一致（不需要前缀化——字段名在 design 阶段已统一）
- **assembly agent 不修改 TilingData struct**（skeleton 阶段已定义完整）

### assembly 只做 stub 填充
- assembly agent 只替换 `// FRAGMENT_STUB: {fragment_name}` 标记的方法体
- 不修改 Init()、Process()、成员变量声明、TilingData struct
- 不修改 tiling 文件或 host 侧代码

## 示例

### ascend950 regbase — rms_norm 算子

```markdown
## Kernel Decomposition

### 触发判定
- VF 数量: 4（>= 2，启用分段模式）

### Fragment Table

| # | fragment_name | type | input tensors | output tensors | core APIs | math definition |
|---|--------------|------|---------------|----------------|-----------|-----------------|
| 1 | copy_in | data_move | x[tile_len](bf16 GM) | x_local[tile_len](bf16 UB) | DataCopyPad | memcpy |
| 2 | vf_square_reduce | compute | x_local[tile_len](bf16) | mean_sq(fp32 scalar) | Cast(B16_TO_B32), Mul, WholeReduceSum, Muls | mean(x^2) = sum(x*x)/N |
| 3 | vf_normalize | compute | x_local[tile_len](bf16), rsqrt_val(fp32), gamma[tile_len](bf16) | y_local[tile_len](bf16) | Mul, Cast | x * rsqrt(mean_sq + eps) * gamma |
| 4 | copy_out | data_move | y_local[tile_len](bf16 UB) | y[tile_len](bf16 GM) | DataCopy | memcpy |

### 依赖关系
无。所有 fragment 可并行开发验证。
```

### ascend910b membase — fused_add_layernorm 算子

```markdown
## Kernel Decomposition

### 触发判定
- 计算函数数量: 3（>= 2，启用分段模式）

### Fragment Table

| # | fragment_name | type | input tensors | output tensors | core APIs | math definition |
|---|--------------|------|---------------|----------------|-----------|-----------------|
| 1 | compute_add | compute | x[tile_len](half), residual[tile_len](half) | sum_local[tile_len](half) | Add | x + residual |
| 2 | compute_mean_var | compute | sum_local[tile_len](half) | mean(fp32), var(fp32) | ReduceSum, Muls, Mul, Sub | mean=sum/N, var=sum(x-mean)^2/N |
| 3 | compute_norm | compute | sum_local[tile_len](half), mean(fp32), var(fp32), gamma[K](half), beta[K](half) | y[tile_len](half) | Sub, Muls, Mul, Add | (x-mean)/sqrt(var+eps)*gamma+beta |

### 依赖关系
无。所有 fragment 可并行开发验证。
```
