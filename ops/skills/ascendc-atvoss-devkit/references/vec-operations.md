# Vec 操作完整目录

> 头文件：`${ASCEND_HOME_PATH}/opp/built-in/op_proto/inc/ops/atvoss/util/vec.h`

---

## 搬运操作

| 操作 | 基类 | 说明 |
|------|------|------|
| `Vec::CopyIn<T>` | UnaryOP | GM → UB 普通搬入（Elewise / Reduction） |
| `Vec::CopyInBrc<T, group>` | UnaryOP | GM → UB 广播搬入（Broadcast），`group` 默认 0 |
| `Vec::CopyOut<T>` | UnaryOP | UB → GM 搬出 |
| `Vec::Copy<T>` | UnaryOP | UB 内 Tensor 拷贝 |
| `Vec::Brc<T, group, constRank>` | UnaryOP | UB 内广播（调度器内部使用） |

---

## 算术操作

| 操作 | 基类 | 说明 |
|------|------|------|
| `Vec::Add<T>` | BinaryOP | 逐元素加法：dst = src1 + src2 |
| `Vec::Sub<T>` | BinaryOP | 逐元素减法：dst = src1 - src2 |
| `Vec::Mul<T>` | BinaryOP | 逐元素乘法：dst = src1 * src2 |
| `Vec::Div<T>` | BinaryOP | 逐元素除法：dst = src1 / src2 |
| `Vec::DivHighPrecision<T>` | BinaryOP | 高精度除法（DivAlgo::DIFF_COMPENSATION） |
| `Vec::Adds<T>` | BinaryOP | 向量 + 标量（支持 scalar 在任意位置） |
| `Vec::Subs<T>` | BinaryOP | 向量 - 标量（支持 scalar 在任意位置） |
| `Vec::Muls<T>` | BinaryOP | 向量 x 标量（支持 scalar 在任意位置） |
| `Vec::Divs<T>` | BinaryOP | 向量 / 标量（支持 scalar 在任意位置） |
| `Vec::FusedMulAdd<T>` | TernaryOP | 融合乘加：dst = src1 + src2 * alpha |
| `Vec::Axpy<T>` | TernaryOP | dst = src1 + src2 * scalar |

---

## 极值操作

| 操作 | 基类 | 说明 |
|------|------|------|
| `Vec::Max<T>` | BinaryOP | 逐元素取最大值 |
| `Vec::Min<T>` | BinaryOP | 逐元素取最小值 |
| `Vec::Maxs<T>` | BinaryOP | 向量与标量取最大值 |
| `Vec::Mins<T>` | BinaryOP | 向量与标量取最小值 |

---

## 数学操作

| 操作 | 基类 | 说明 | 备注 |
|------|------|------|------|
| `Vec::Abs<T>` | UnaryOP | 绝对值 | |
| `Vec::Exp<T>` | UnaryOP | 指数 e^x | |
| `Vec::Log<T>` | UnaryOP | 自然对数 ln(x) | |
| `Vec::Sqrt<T>` | UnaryOP | 平方根 | |
| `Vec::Sqrt0ULP<U, T>` | UnaryOP | 高精度平方根（0ULP，仅 float） | U=float 时启用 PRECISION_0ULP |
| `Vec::Sin<T>` | UnaryOP | 正弦（SinAlgo::RADIAN_REDUCTION） | Advanced |
| `Vec::Cos<T>` | UnaryOP | 余弦（CosAlgo::RADIAN_REDUCTION） | Advanced |
| `Vec::AtanPolyApprox<T>` | UnaryOP | 反正切（多项式近似） | Advanced |
| `Vec::Erf<T>` | UnaryOP | 误差函数（分段多项式近似） | Advanced |
| `Vec::Reciprocal<T>` | UnaryOP | 倒数 1/x | |
| `Vec::Neg<T>` | — | 取反（通过 `Muls(x, -1)` 实现） | |
| `Vec::Power<T>` | BinaryOP | 幂运算 x^y（PowerAlgo::DOUBLE_FLOAT_TECH） | Advanced |

---

## 类型转换

| 操作 | 模板参数 | 说明 |
|------|---------|------|
| `Vec::Cast<R, T, roundMode>` | `roundMode`: 0=NONE, 1=RINT | 类型转换 |
| `Vec::Truncate<T, roundMode>` | `roundMode`: RoundMode 枚举 | 截断（同类型舍入） |

**roundMode 说明**：
- `0` (NONE)：直接截断转换（浮点 → 浮点）
- `1` (RINT)：舍入模式（浮点 → 整数 或需要精确舍入时）

**Cast 对称性规则**：如果入口 Cast 提升精度，出口必须 Cast 还原。

---

## 归约操作

| 操作 | 基类 | 说明 | 类型提升 |
|------|------|------|---------|
| `Vec::ReduceOp<T>` | UnaryOP | 归约基类（FuncType=1） | — |
| `Vec::ReduceSumOp<T>` | ReduceOp | 求和归约 | 支持（如 fp16 → fp32） |
| `Vec::ReduceMaxOp<T>` | ReduceOp | 最大值归约 | 单类型 |
| `Vec::ReduceMinOp<T>` | ReduceOp | 最小值归约 | 单类型 |
| `Vec::ReduceAndOp` | ReduceOp | 逻辑与归约 | 特定类型 |
| `Vec::ReduceOrOp` | ReduceOp | 逻辑或归约 | 特定类型 |

> 注：ReduceSumOp/ReduceMaxOp/ReduceMinOp 等未在 vec.h 中定义，由调度器内部引用。ReduceOp 是基类标记（FuncType=1）。

---

## 比较操作

| 操作 | 模板参数 | cmpMode 值 | 说明 |
|------|---------|-----------|------|
| `Vec::Compare<R, T, cmpMode>` | R=uint8_t, T=数据类型 | 0=LT, 2=EQ, 4=GE, 5=NE | 逐元素比较，输出 uint8_t mask |

支持两种调用形式：
- `Compare(dst, src0, src1, count)` — 向量 vs 向量
- `Compare(dst, src0, scalar, count)` — 向量 vs 标量

---

## 选择操作

| 操作 | 模板参数 | 说明 |
|------|---------|------|
| `Vec::Select<U, T, selMode>` | U=uint8_t, T=数据类型 | 根据 mask 选择元素 |

支持三种调用形式：
- `Select(dst, mask, src0, src1, count)` — tensor vs tensor
- `Select(dst, mask, src0, scalar, count)` — tensor vs scalar
- `Select(dst, mask, scalar, src1, count)` — scalar vs tensor

---

## 位运算操作

| 操作 | 基类 | 说明 |
|------|------|------|
| `Vec::And<T>` | BinaryOP | 逐元素按位与 |
| `Vec::Ands<T>` | BinaryOP | 向量与标量按位与 |
| `Vec::Or<T>` | BinaryOP | 逐元素按位或 |
| `Vec::Ors<T>` | BinaryOP | 向量与标量按位或 |
| `Vec::Not<T>` | UnaryOP | 逐元素按位取反 |

---

## 激活函数

| 操作 | 基类 | 说明 |
|------|------|------|
| `Vec::Relu<T>` | BinaryOP | ReLU 激活：max(0, x) |
| `Vec::LeakyRelu<T>` | BinaryOP | LeakyReLU：x > 0 ? x : x * alpha |

---

## 其他操作

| 操作 | 基类 | 说明 |
|------|------|------|
| `Vec::Duplicate<T>` | UnaryOP | 标量填充到向量 |
| `Vec::Fmod<T>` | BinaryOP | 浮点取模（Advanced） |
| `Vec::FmodHighPrecision<T>` | BinaryOP | 高精度浮点取模（迭代补偿，Advanced） |
| `Vec::Tanh<T>` | — | 双曲正切（通过自定义 VF 实现） |

---

## 基类层次

| 输入数量 | 基类 | 说明 |
|---------|------|------|
| 1 | `Vec::ElemwiseUnaryOP<R, T>` | 一元操作 |
| 2 | `Vec::ElemwiseBinaryOP<R, T1, T2>` | 二元操作 |
| 3 | `Vec::ElemwiseTernaryOP<R, T1, T2, T3>` | 三元操作 |
| 4 | `Vec::ElemwiseQuaternaryOP<R, ...>` | 四元操作 |
| 5 | `Vec::ElemwiseQuinaryOP<R, ...>` | 五元操作 |
| 6-11 | `Vec::Elemwise6OP` ~ `Vec::Elemwise11OP<...>` | 多输入操作 |

所有基类继承自 `Vec::FunBase<outSize, inSize, tempSize, fixedBuf, isAdvanced, DataType_...>`。

---

## 类型参数约定

- `<T>`：数据类型（float, half, bfloat16_t, int8_t 等）
- `<R, T, Mode>`：Cast/Compare 等，输出类型、输入类型、模式
- `<U, T, selMode>`：Select 专用，mask 类型（uint8_t）、数据类型、选择模式
- `isAdvanced = true`：标记为高级操作（Sin, Cos, Atan, Erf, Power, Fmod），使用专用算法实现

---

## 内置操作不满足时

当 Vec:: 内置操作无法满足需求（复杂公式、多项式近似、特殊舍入、高精度除法）时，使用自定义向量函数。详见 [custom-vf-api.md](custom-vf-api.md)。
