# API 文档索引

基于 `asc-devkit/docs/api/` 的完整 API 文档索引，共 2132 个文档。

---

## 文档位置

```
asc-devkit/docs/api/
├── context/           # 核心 API 文档（2132 个，包含数据结构和全部 API）
├── README.md          # API 列表总览
```

---

## 搜索策略

### 按 API 名称搜索

```bash
# 直接按名称查找
ls asc-devkit/docs/api/context/ | grep -i "DataCopy"
ls asc-devkit/docs/api/context/ | grep -i "Gather"
ls asc-devkit/docs/api/context/ | grep -i "Matmul"
```

### 按功能关键词搜索（不知道 API 名字时）

```bash
# 搜索数据搬运
grep -rl "数据搬运\|数据拷贝\|搬运" asc-devkit/docs/api/context/ | head -10

# 搜索矢量计算
grep -rl "矢量计算\|向量" asc-devkit/docs/api/context/ | head -10

# 搜索类型转换
grep -rl "类型转换\|Cast" asc-devkit/docs/api/context/ | head -10

# 搜索内存管理
grep -rl "内存分配\|MemAlloc\|TBuf" asc-devkit/docs/api/context/ | head -10

# 搜索同步控制
grep -rl "同步\|Barrier\|SetFlag\|WaitFlag" asc-devkit/docs/api/context/ | head -10
```

### 按硬件平台过滤

```bash
# 查找 A3（950PR）支持的 API
grep -l "Ascend 950PR" asc-devkit/docs/api/context/Add*.md

# 查找 A2 支持的 API
grep -l "Atlas A2" asc-devkit/docs/api/context/Gather*.md
```

### 按数据类型过滤

```bash
# 查找支持 bfloat16 的 API
grep -rl "bfloat16_t\|bfloat16" asc-devkit/docs/api/context/ | head -20

# 查找支持 int8 的 API
grep -rl "int8_t" asc-devkit/docs/api/context/ | head -20
```

---

## 按需求找 API（反向索引）

| 我想要... | 搜索关键词 | 典型 API |
|-----------|-----------|---------|
| 两个 tensor 逐元素加法 | `Add` | Add, Add-25 等 |
| 两个 tensor 逐元素乘法 | `Mul` | Mul |
| 从 GM 搬数据到 UB | `DataCopy` | DataCopy |
| 矩阵乘法 | `Matmul\|MatMul` | Matmul（高阶 API） |
| 类型转换（如 fp32→fp16） | `Cast` | Cast |
| 归约求和 | `ReduceSum\|WholeReduceSum` | ReduceSum |
| 取最大/最小值 | `ReduceMax\|ReduceMin` | ReduceMax, ReduceMin |
| 排序 | `Sort` | Sort |
| 激活函数（ReLU/Sigmoid） | `Relu\|Sigmoid` | Relu, Sigmoid |
| Softmax | `Softmax` | SoftmaxFlash, SoftmaxFlashV3 |
| 三角函数 | `Sin\|Cos\|Tan` | Sin, Cos, Tan |
| 指数/对数 | `Exp\|Log` | Exp, Log |
| 比较操作 | `Compare\|Greater\|Less` | Compare |
| 逻辑运算 | `And\|Or\|Not` | And, Or, Not |
| 原子操作 | `Atomic` | AtomicAdd |
| 广播 | `Broadcast\|BroadCast` | BroadCast |
| 转置 | `Transpose` | Transpose |
| 数据填充 | `Duplicate\|Fills` | Duplicate |
| 选择/条件赋值 | `Select\|Sel` | Select |
| 拼接 | `Concat` | Concat |
| Gather/Scatter | `Gather\|Scatter` | Gather, Scatter |
| 同步屏障 | `SetFlag\|WaitFlag\|Barrier` | SetFlag, WaitFlag |
| 内存分配 | `TBuf\|TQue\|AllocTensor` | TBuf, TQue |
| 调试打印 | `printf\|DumpTensor` | printf, DumpTensor |
| Tiling 参数 | `TilingData\|GetTilingKey` | GetTilingKey |
| 流水线队列管理 | `EnQue\|DeQue\|TPipe` | EnQue, DeQue |

---

## API 分类总览

### 基础数据结构

| API | 说明 |
|-----|------|
| `LocalTensor` | AI Core 中 Local Memory 的数据容器 |
| `GlobalTensor` | Global Memory 的全局数据容器 |
| `Coordinate` | 张量在不同维度的位置信息 |
| `Layout` | 多维张量内存布局描述 |
| `TensorTrait` | Tensor 相关信息的基础模板类 |

### 矢量计算 API

| 类别 | API |
|-----|-----|
| 算术运算 | `Add`、`Sub`、`Mul`、`Div`、`Abs` |
| 三角函数 | `Sin`、`Cos`、`Tan`、`Asin`、`Acos`、`Atan` |
| 指数对数 | `Exp`、`Log`、`Sqrt`、`Rsqrt` |
| 比较运算 | `Greater`、`Less`、`Equal`、`NotEqual` |
| 逻辑运算 | `And`、`Or`、`Not`、`Xor` |

### 数据搬运 API

| API | 说明 | 对齐要求 |
|-----|------|---------|
| `DataCopy` | 数据拷贝（GM↔UB） | count*sizeof(T) 须 32 字节对齐 |
| `DataCopyPad` | 非对齐数据搬运 | 无严格对齐要求（blockLen 单位为字节） |

### 资源管理 API

| API | 说明 |
|-----|------|
| `MemAlloc` | 内存分配 |
| `MemFree` | 内存释放 |

### 同步控制 API

| API | 说明 |
|-----|------|
| `SetFlag` / `WaitFlag` | 流水线同步 |
| `Barrier` | 屏障同步 |

### 高阶 API

| 类别 | API |
|-----|-----|
| 三角函数 | `Acos`、`Acosh`、`Asin`、`Asinh`、`Atan`、`Atanh`、`Cos`、`Cosh`、`Sin`、`Sinh`、`Tan`、`Tanh` |
| 位运算 | `BitwiseAnd`、`BitwiseNot`、`BitwiseOr`、`BitwiseXor` |
| 类型转换 | `Cast` |
| 复合运算 | `Addcdiv`、`Addsub` 等 |
| 矩阵运算 | `Matmul` |
| 归约运算 | `ReduceSum`、`ReduceMax`、`ReduceMin` |
| 激活函数 | `Relu`、`Sigmoid`、`SoftmaxFlash` |

---

## 单个 API 文档结构

每个 `asc-devkit/docs/api/context/*.md` 遵循固定格式：

```
1. 产品支持情况     ← 哪些硬件支持此 API（表格）
2. 功能说明        ← API 做什么（一段话）
3. 函数原型        ← C++ 模板函数签名（可能多个重载）
4. 模板参数说明     ← 支持的数据类型
5. 函数参数说明     ← 参数含义和取值范围
6. 返回值          ← 如有
7. 约束说明        ← 对齐要求、数据类型限制、使用注意
8. 调用示例        ← 代码片段
```

**快速定位策略**：
- 确认是否可用 → 看"产品支持情况"
- 确认功能 → 看"功能说明"
- 查参数 → 看"参数说明"表格
- 查对齐要求 → 看"约束说明"

---

## 常见对齐要求速查

| 操作类型 | 对齐要求 |
|---------|---------|
| 大多数矢量操作 | 32 字节 |
| DataCopy（GM↔UB） | 512 字节 |
| 部分特殊 API | 64 / 128 字节 |

具体要求查看对应 API 文档的"约束说明"章节。

---

## 相关资源

- [示例代码目录](example-catalog.md)
- [环境兼容性表](compatibility.md)
