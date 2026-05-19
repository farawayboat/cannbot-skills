# 精度问题现象-根因映射表

> 基于28个真实精度问题案例总结，提供从现象到根因的快速诊断指南。

---

## 快速诊断入口

根据**表象特征**快速定位问题类别：

```
┌─────────────────────────────────────────────────────────────────────┐
│                    精度问题现象快速诊断入口                           │
├─────────────────────────────────────────────────────────────────────┤
│ 现象特征                          │ 问题类别      │ 参考            │
├───────────────────────────────────┼───────────────┼─────────────────┤
│ 偶现失败 / 批跑失败单跑通过        │ 流水线与同步  │ [1]             │
│ 控核通过，非控核失败               │ 流水线与同步  │ [1]             │
│ UB Size Exceeded                  │ 内存与对齐    │ [2]             │
│ 输出末尾随机值/脏数据              │ 内存与对齐    │ [2]             │
│ 输出全0                           │ Tiling与边界  │ [3]             │
│ 特定Shape失败(Token=0/三维合轴)    │ Tiling与边界  │ [3]             │
│ 微小误差(1e-3~1e-2)               │ 量化与数值    │ [4]             │
│ Scale计算错误                     │ 量化与数值    │ [4]             │
│ Nan/Inf溢出                       │ 量化与数值    │ [4]             │
│ 图外执行失败                      │ 框架与图编译  │ [5]             │
│ 空Tensor报错                      │ 框架与图编译  │ [5]             │
│ 多卡/8卡失败                      │ 集合通信与API │ [6]             │
│ 多路径结果不一致 ⭐NEW            │ 实现一致性    │ [7]             │
│ 参数语义变化 ⭐NEW                │ 实现一致性    │ [7]             │
│ 状态管理错误 ⭐NEW                │ 实现一致性    │ [7]             │
│ 量化维度变化 ⭐NEW                │ 实现一致性    │ [7]             │
└───────────────────────────────────┴───────────────┴─────────────────┘
```

---

## [1] 流水线与同步问题

### 核心特征

| 现象 | 说明 |
|-----|------|
| **偶现失败** | 同一用例有时通过，有时失败 |
| **批跑失败单跑通过** | 单个执行正常，批量执行失败 |
| **控核通过，非控核失败** | 限制核数后正常，全核失败 |

### 根因分析

NPU架构中Copy/Compute异步执行，缺乏同步会导致：
- 数据未就绪即开始计算 → 读到脏数据
- 数据被后续操作覆盖 → 结果错误
- 多核场景Flag位丢失 → 专家路由异常

### 典型案例映射

| 案例ID | 算子 | 现象 | 根因 |
|-------|------|------|------|
| #2 | MOEDistributeDispatchV2 | 控核场景精度报错 | 缺少 `SyncFuncAscendC::HardEvent::V_S()` |
| #11 | dispatch_combine | 批跑偶现失败，大shape失败 | statusTensor_ Duplicate与Scalar操作间同步缺失 |
| #18 | Dispatch V2 MTE | 静态图偶现精度问题 | duplicate长度多刷踩踏；缺少 V_MTE3 |
| #19 | Moe dispatch API | 8卡场景失败 | FFNSched地址写入对齐问题；SendToRouting流水同步不合理 |
| #26 | QuantMatmulAllreduceV3 | 部分shape失败 | vec计算间缺乏全核同步，数据覆盖 |

### 排查要点

```cpp
// 1. 检查 Copy 与 Compute 间是否有 PipeBarrier
DataCopy(x, gm, size);
// 是否有同步？ → 若无，添加 EnQue/DeQue 或 PipeBarrier

// 2. 检查多核分核前后是否有全核同步
Recore();  // 分核操作
// 分核前后是否有 CrossCoreSync？

// 3. 检查 Duplicate 与 Scalar 操作间依赖
Duplicate(statusTensor_, ...);
// 是否等待完成后再 Scalar 操作？

// 4. 关注特定硬事件同步
SyncFuncAscendC::HardEvent::V_S();   // Vector → Scalar
SyncFuncAscendC::HardEvent::V_MTE3(); // Vector → MTE3
```

### 诊断流程

```
偶现失败？
│
├─ [1] 检查是否批跑失败单跑通过
│   └─ 是 → 检查流水同步、buffer冲突
│
├─ [2] 检查是否控核通过非控核失败
│   └─ 是 → 检查多核同步、核间通信
│
├─ [3] 检查 Duplicate/Scalar 间同步
│   └─ 缺失 → 添加 SyncFunc
│
└─ [4] 检查特定硬事件
    └─ V_S/V_MTE3 缺失 → 添加对应同步
```

---

## [2] 内存与地址对齐问题

### 核心特征

| 现象 | 说明 |
|-----|------|
| **UB Size Exceeded** | 超出UB内存限制 |
| **Address Error** | 地址访问异常 |
| **末尾随机值/脏数据** | 输出末尾部分数据错误 |
| **数据踩踏** | 后面的数据被前面的操作覆盖 |

### 根因分析

NPU对齐要求：
| 对齐类型 | 要求 | 影响 |
|---------|------|------|
| 32B对齐 | DataCopy基本要求 | 非对齐会导致脏数据 |
| 64B对齐 | MX量化Scale计算 | 填充不足导致脏数据 |
| 128B对齐 | MX量化Scale搬入 | 填充不足导致Scale错误 |
| 512B对齐 | 高阶API输出地址 | 对齐不足导致概率性失败 |

Double Buffer计算错误：
```cpp
// Double Buffer 需申请 2*size
// 错误示例：只申请 size
AllocTensor(size);  // ❌ 应为 2*size

// 量化压缩后数据量减小，地址偏移需重新计算
// 错误示例：偏移按原数据计算
offset = size * sizeof(T);  // ❌ 量化后应考虑压缩比
```

### 典型案例映射

| 案例ID | 算子 | 现象 | 根因 |
|-------|------|------|------|
| #4 | MOEDistributeDispatchV2 | 非控核，二维mask失败 | subExpBuf_ 申请小了，清0踩踏 |
| #5 | combine | 特定shape精度异常 | rsw通信偏移地址计算有误 |
| #6 | Allgather | 精度失败 | UB申请超出限制（32位对齐+double buffer） |
| #9 | aclnnAlltoallQuantMatmul | 泛化shape失败 | 非连续量化后地址偏移未考虑压缩 |
| #16 | dispatchv2 | 精度99.96%偶现失败 | H轴非对齐，DataCopy向下32对齐导致脏数据 |
| #17 | dispatchv2 | mxfp scale单卡失败 | MX量化仅64对齐，需128对齐 |
| #19 | Moe dispatch API | 8卡失败 | FFNSched输出需512对齐 |
| #20 | QuantAllreduce | 泛化失败 | x搬运尾块覆写scale，对齐不足 |
| #24 | FFNToAttention | 精度错误 | H非对齐，DataCopy改为DataCopyPad |

### 排查要点

```cpp
// 1. 检查 AllocTensor 是否包含 align_size
AllocTensor<T, align_size>();  // 是否正确对齐？

// 2. 检查 Double Buffer 是否乘 2
AllocTensor(2 * size);  // Double Buffer 场景

// 3. 检查量化场景地址偏移（考虑压缩比）
// MXFP8: 1 byte per element (压缩比 1:2 或 1:4)
offset = quant_size * compressed_ratio;

// 4. 检查 H轴非对齐场景
if (H % align_unit != 0) {
    // 改用 DataCopyPad
    DataCopyPad(dst, src, params);
}

// 5. 检查 Scale 等小 tensor 是否被大数据搬运覆盖
// Scale 数据存储位置？是否在数据搬运路径上？
```

### UB Size 计算示例

```cpp
// UB 大小计算（考虑对齐）
// 示例：切块大小 (5391, 1)，bfloat16，double buffer

// 正确计算：
size_t row = 5391;
size_t col_aligned = ((1 + 15) / 16) * 16;  // 32位对齐后列数=16
size_t element_size = 2;  // bfloat16 = 2 bytes
size_t buffer_factor = 2;  // double buffer

size_t ub_needed = row * col_aligned * element_size * buffer_factor;
// = 5391 * 16 * 2 * 2 = 345152 bytes

// 检查是否超出 UB 限制（通常 ~128KB）
```

### 诊断流程

```
内存/对齐问题？
│
├─ [1] 检查 UB Size 是否超限
│   └─ 超限 → 检查 Double Buffer、对齐开销
│
├─ [2] 检查 DataCopy 对齐
│   └─ 非对齐 → 改用 DataCopyPad
│
├─ [3] 检查量化场景地址偏移
│   └─ 未考虑压缩比 → 重新计算偏移
│
├─ [4] 检查小 tensor 是否被踩踏
│   └─ 被踩踏 → 调整存储位置或搬运顺序
│
└─ [5] 检查高阶 API 对齐要求
    └─ 512B对齐未满足 → 调整输出shape申请
```

---

## [3] Tiling 与边界逻辑问题

### 核心特征

| 现象 | 说明 |
|-----|------|
| **输出全0** | 整个输出为零 |
| **特定Shape失败** | Token=0、三维合轴等特殊shape |
| **专家路由异常** | MoE场景专家分配错误 |

### 根因分析

Tiling参数下发错误场景：
| 场景 | 问题 | 影响 |
|-----|------|------|
| Token=0 | 专家0分配Token为0 → M=0 | Kernel跳过计算 |
| 三维Shape | 未支持三维Tiling → 强行合轴 | 计算逻辑与MatMul未对齐 |
| 特殊专家 | moeExpertNum更新时机错误 | 逻辑判断失效 |

### 典型案例映射

| 案例ID | 算子 | 现象 | 根因 |
|-------|------|------|------|
| #8 | alltoallv_quant_gmm | 共享专家输出全0 | 共享专家未计算，token为空判断仅对路由专家生效 |
| #10 | quantgmmalltoallv | 路由/共享专家输出问题 | 专家0 tokens=0 → gmm M=0 → kernel未进入计算 |
| #14 | alltoallvquantgmm | 泛化失败 | permuteXScaleSize计算公式错误 |
| #25 | QuantMatmuAllReduceV4 | mx量化失败 | 三维(b,s,k)强行合轴为(bs,k)，未对齐 |
| #27 | DispatchV2/Combine/V2 | 20+用例失败 | 特殊专家 moeExpertNum 更新机制错误 |

### 排查要点

```cpp
// 1. Dump Tiling 输出参数，检查 M/K/N
// 在 Tiling 函数中添加：
printf("tiling: M=%d, K=%d, N=%d\n", tiling_M, tiling_K, tiling_N);

// 若 M=0 → 检查 Token 分配逻辑

// 2. 检查 Token=0 时的逻辑分支
// MoE 场景：
if (tokens_for_expert[expert_id] == 0) {
    // 共享专家 vs 路由专家 是否都有正确处理？
}

// 3. 检查三维 Shape 切分逻辑
// 原始 shape: (batch, seq, hidden)
// 合轴: (batch*seq, hidden)
// 是否与后续 MatMul 计算对齐？

// 4. 检查特殊专家数的更新时机
// moeExpertNum 是否在正确时机更新？
// 是否使用初始 moe 专家数判断？
```

### 诊断流程

```
Tiling/边界问题？
│
├─ [1] Dump Tiling 参数
│   └─ M/K/N=0 → 检查 Token 分配、shape计算
│
├─ [2] 检查 Token=0 场景
│   └─ 共享专家未计算 → 分离判断逻辑
│
├─ [3] 检查三维 Shape
│   └─ 合轴未对齐 → 调整切分策略
│
└─ [4] 检查特殊专家逻辑
    └─ moeExpertNum 错误 → 使用初始专家数判断
```

---

## [4] 量化与数值精度问题

### 核心特征

| 现象 | 说明 |
|-----|------|
| **微小误差** | 误差范围 1e-3 ~ 1e-2 |
| **Golden值异常** | 参考值计算错误 |
| **Scale计算错误** | 量化Scale值错误 |
| **边界值溢出** | 输出 Nan/Inf |

### 根因分析

| 问题类型 | 原因 | 影响 |
|---------|------|------|
| Golden版本差异 | PyTorch版本不同，exp等函数结果不同 | Golden与算子结果不匹配 |
| 量化模式混淆 | MXFP8/PerTile/Tiling切分未区分模式 | 走错量化路径 |
| Scale填充不足 | MX量化需偶数个Scale，填充不足 | Scale计算脏数据 |
| 边界值溢出 | 边界值输入导致溢出 | 小算子Nan，融合算子Inf |

### 典型案例映射

| 案例ID | 算子 | 现象 | 根因 |
|-------|------|------|------|
| #1 | MOEDistributeDispatchV2 | fullmesh_v2使能报错 | PyTorch版本差异，torch.exp结果不同 |
| #5 | combine | 精度异常 | tiling侧量化模式默认mxfp8，走错路径 |
| #7 | QuantMatmulAllreduceV4 | 三方比对失败 | pertile量化无法100%一致，应与dynamic block quant对比 |
| #12 | allgathermatmulv2 | pertensor/mxfp精度问题 | 未区分perblock/mxfp/pertensor切分差异 |
| #17 | dispatchv2 | mxfp scale失败 | MX量化需128对齐而非64对齐 |
| #22 | matmuAllReduceV2 | 边界值失败 | 小算子级联Nan，融合算子Inf |

### 排查要点

```cpp
// 1. 确认 Golden 脚本 PyTorch 版本
// 检查版本一致性
import torch
print(torch.__version__)  // 与算子开发时版本是否一致？

// 2. 检查 MX 量化场景填充逻辑
// MX量化：每32值算1个scale，输出scale数需偶数
// 填充要求：
alignment = 128;  // 需128对齐，而非64

// 3. 检查 Tiling 是否区分量化模式
// perblock vs mxfp vs pertensor
// 是否有独立切分策略？

// 4. 对比 Nan/Inf 位置，检查溢出
// 小算子 Nan vs 融合算子 Inf
// 是否边界值处理不同？
```

### Golden 版本问题诊断

```python
# 确认 PyTorch 版本
import torch
print(f"PyTorch version: {torch.__version__}")

# 不同版本 exp 计算差异
import numpy as np

# 测试版本差异
x = np.array([1.0, 2.0, 10.0])
result_v1 = torch.exp(torch.tensor(x))  # 版本1
result_v2 = torch.exp(torch.tensor(x))  # 版本2（可能不同）

# 建议固定版本
# pip install torch==1.12.1  # 或其他固定版本
```

### 诊断流程

```
量化/数值问题？
│
├─ [1] 检查 Golden 版本
│   └─ 版本不一致 → 固定版本重新生成
│
├─ [2] 检查量化模式
│   └─ 模式混淆 → 区分 perblock/mxfp/pertensor
│
├─ [3] 检查 Scale 填充对齐
│   └─ 64对齐而非128 → 改为128对齐
│
└─ [4] 检查 Nan/Inf
    └─ 边界值溢出 → 添加数值保护
```

---

## [5] 框架与图编译问题

### 核心特征

| 现象 | 说明 |
|-----|------|
| **图外执行失败** | 算子在图外执行时失败 |
| **空Tensor报错** | m=0或n=0空tensor处理不一致 |
| **组网失败** | Fusion Pass未正确执行 |

### 根因分析

| 问题类型 | 原因 | 影响 |
|---------|------|------|
| Fusion Pass未识别 | 算子在图外，Fusion无法修改属性 | Transpose标志位未设置 |
| 空Tensor拦截不统一 | m=0与n=0处理逻辑不同 | 精度比对失败 |
| 融合策略未执行 | Transpose节点不存在 | 所有相关操作未执行 |

### 典型案例映射

| 案例ID | 算子 | 现象 | 根因 |
|-------|------|------|------|
| #13 | aclnnAlltoAllQuantMatmul | transpose图外失败 | mx量化需.t()在forward内，fusion pass无法识别 |
| #15 | allgatherv2 | n=0空tensor失败 | m=0拦截返回成功，n=0报错，不统一 |
| #25 | QuantMatmuAllReduceV4 | mx量化失败 | 三维公式化tiling未支持 |

### 排查要点

```cpp
// 1. 检查算子是否在 Fusion Pass 中被识别
// .t() 必须在 forward 内才能被 fusion 识别

// 2. 检查 ACLNN 层对空 Tensor 拦截逻辑
if (m == 0) {
    return success;  // 一种处理
}
if (n == 0) {
    return error;    // 另一种处理 → 不统一！
}

// 3. 检查 Transpose 是否被正确融合
// Fusion Pass 会将 transpose_x2 从 false 改为 true
// 若 transpose 在图外 → 无法执行
```

### Fusion Pass 问题诊断

```python
# KC量化：.t() 可在 forward 外
class ModelKC:
    def forward(self, x):
        return self.op(x.t())  # 或 x.t() 在外部

# MX量化：.t() 必须在 forward 内
class ModelMX:
    def __init__(self):
        self.x2 = None

    def forward(self, x):
        # 错误：self.x2 = x.t() 在 forward 外
        # 正确：在 forward 内
        x2 = x.t()  # 必须在这里
        return self.op(x2)
```

### 诊断流程

```
框架/图编译问题？
│
├─ [1] 检查是否图外执行
│   └─ 算子在图外 → Fusion Pass 无法修改
│
├─ [2] 检查空 Tensor 拦截
│   └─ m=0 vs n=0 不一致 → 统一处理逻辑
│
└─ [3] 检查 Transpose 融合
    └─ 未融合 → 确保 .t() 在 forward 内
```

---

## [6] 集合通信与 API 问题

### 核心特征

| 现象 | 说明 |
|-----|------|
| **多卡/8卡失败** | 8卡场景精度失败 |
| **特定API失败** | 集合通信API（AllReduce, Dispatch等）失败 |
| **批跑失败** | 单跑通过，批跑失败 |

### 根因分析

| 问题类型 | 原因 | 影响 |
|---------|------|------|
| shmem_signal寻址 | SetVecTile影响寻址 | 功能异常 |
| Base对齐 | BaseM/BaseN/BaseK未按分形对齐 | 8卡失败 |
| 流水同步 | 多卡流水同步不合理 | 概率性失败 |

### 典型案例映射

| 案例ID | 算子 | 现象 | 根因 |
|-------|------|------|------|
| #3 | Allreduce | 精度失败 | setvectile影响shmem_signal寻址 |
| #19 | Moe dispatch API | 8卡失败 | FFNSched 512对齐；SendToRouting同步不合理 |
| #21 | AllReduce API | 批跑失败 | 单跑通过批跑失败（流水同步） |
| #28 | allgatherv1 | 8p失败 | BaseM/BaseN/BaseK需分形对齐 |

### 排查要点

```cpp
// 1. 检查集合通信 API Base 对齐（分形对齐）
// 高阶 API 要求：
// BaseM, BaseN, BaseK 需按分形对齐

// 2. 检查 shmem_signal 寻址
// SetVecTile 是否影响寻址？
// 切块方式改变后，信号地址是否正确？

// 3. 检查多卡流水同步
// SendToRouting 二重循环同步
// Token 拷贝与三元组拷贝同步
```

### 分形对齐计算

```cpp
// 分形对齐要求
// 典型分形大小：16, 32, 64 等

// 检查 BaseM/BaseN/BaseK
int fractal_size = 16;  // 根据具体硬件

// 对齐检查
bool is_aligned_M = (BaseM % fractal_size == 0);
bool is_aligned_N = (BaseN % fractal_size == 0);
bool is_aligned_K = (BaseK % fractal_size == 0);

// 若不对齐，调整
BaseM = ((BaseM + fractal_size - 1) / fractal_size) * fractal_size;
```

### 诊断流程

```
集合通信/API问题？
│
├─ [1] 检查多卡场景
│   └─ 8卡失败 → 检查 Base 分形对齐
│
├─ [2] 检查 SetVecTile 影响
│   └─ 寻址异常 → 检查 shmem_signal 地址
│
└─ [3] 检查流水同步
    └─ 批跑失败 → 检查多卡同步机制
```

---

## [7] 实现一致性问题 ⭐NEW

> 基于 alltoallvgroupedmatmul 算子精度调试案例总结，补充多路径实现一致性检查

### 核心特征

| 现象 | 说明 |
|-----|------|
| **多路径结果不一致** | CPU/HCCL/NPU/GPU多路径间结果不一致 |
| **参数语义变化** | 同一参数在不同路径中含义不同（如 trans_* 标志）|
| **状态管理错误** | before_trans/after_trans 状态在路径间使用不一致 |
| **量化维度变化** | 权重转置后 scale 维度不匹配 |

### 根因分析

复杂算子通常有多路径实现：
| 路径类型 | 典型实现 | 陷阱 |
|---------|---------|------|
| **CPU路径** | 手动实现、升精度计算 | 作为 Golden 基准 |
| **HCCL路径** | 小算子级联（all_to_all + gmm）| 参数处理方式可能不同 |
| **NPU路径** | 融合算子API（torch_npu.xxx）| API内部逻辑可能与手动实现不一致 |
| **Graph路径** | torch.compile 图编译 | Fusion Pass可能改变参数 |

典型不一致场景：
```python
# 场景1：权重转置不一致
# CPU/HCCL路径：手动转置后传入
gmm_weight_transposed = torch.transpose(gmm_weight, 1, 2)
gmm.npu_gmm(gmm_weight_transposed)  # 直接用已转置

# NPU路径：传入未转置 + API内部转置
torch_npu.npu_alltoallv_gmm(
    gmm_weight_before_trans,  # 未转置
    trans_gmm_weight=True      # API内部转置
)

# ❌ 问题：手动torch.transpose ≠ API内部转置逻辑
```

```python
# 场景2：参数语义差异
# 文档说明：trans_weight=True 表示"需要转置"
# 实际API：trans_weight=True 表示"已经转置，不需要再转置"

# 结果：双重转置或未转置 → 精度失败
```

```python
# 场景3：量化scale维度变化
# 原始：权重 [E, K, N]，scale [E, N]
# 转置后：权重 [E, N, K]
# ❌ 问题：scale [E, N] 不再匹配新的K维度
```

### 典型案例映射

| 案例ID | 算子 | 现象 | 根因 |
|-------|------|------|------|
| #29 | alltoallvgroupedmatmul | HCCL正确，NPU失败 | gmm_weight转置：手动vs API内部不一致 |
| #30 | alltoallvquantgroupedmatmul | 量化场景失败 | weight_scale维度未跟随权重转置调整 |
| #31 | groupedmatmulallreduce | 某路径精度失败 | trans_mm_weight标志语义在不同路径含义不同 |

### 排查要点 ⭐⭐⭐

```python
# 1. 检查多路径权重传递一致性
# 关键检查点：before_trans vs after_trans

def diagnose_transpose_consistency(self):
    """诊断权重转置一致性"""
    
    # Step 1: 检查转置标志
    print(f"trans_gmm_weight_flag: {self.trans_gmm_weight_flag}")
    print(f"trans_mm_weight_flag: {self.trans_mm_weight_flag}")
    
    # Step 2: 检查各路径使用的权重状态
    print("\n[路径检查]")
    print(f"CPU路径：用的是 self.gmm_weight（已转置）")
    print(f"HCCL路径：用的是 self.gmm_weight（已转置）")
    print(f"NPU路径：用的是 self.gmm_weight_before_trans（未转置）")
    
    # Step 3: 发现不一致
    if self.trans_gmm_weight_flag:
        print("⚠️  [根因确认] NPU路径传入未转置权重 + API内部转置 ≠ 手动转置")
        print("修复建议：NPU路径也传入已转置权重，trans_gmm_weight=False")
```

```python
# 2. 检查参数语义一致性
# 关键检查点：trans_* 标志在各路径的含义

def check_parameter_semantic():
    """检查参数语义"""
    
    # 查阅API文档 vs 实际行为
    # 示例：trans_weight 的含义
    
    # 文档说明：trans_weight=True → "需要转置"
    # 实际测试：trans_weight=True → API内部如何处理？
    
    # 建议：验证API实际行为，不要假设语义
```

```python
# 3. 检查量化scale维度匹配
# 关键检查点：权重转置后scale维度是否匹配

def diagnose_quant_scale():
    """诊断量化scale维度"""
    
    if hasattr(self, 'gmm_weight_scale'):
        print(f"权重shape: {self.gmm_weight.shape}")
        print(f"Scale shape: {self.gmm_weight_scale.shape}")
        
        # 转置前：权重 [E, K, N]，scale [E, N] → 匹配
        # 转置后：权重 [E, N, K]，scale [E, N] → ❌ 不匹配
        
        if self.trans_gmm_weight_flag:
            print("⚠️  [根因确认] 权重转置后scale维度不匹配")
            print("修复建议：scale也需要维度调整")
```

### 状态命名识别 ⭐⭐⭐

代码中的状态命名暗示问题：

| 命名模式 | 含义 | 检查点 |
|---------|------|--------|
| `before_trans` | 转置前的状态 | ⭐⭐⭐ 是否有对应的 after_trans |
| `after_trans` | 转置后的状态 | ⭐⭐⭐ 各路径是否用错状态 |
| `*_original` | 原始状态 | ⭐⭐ 是否有修改后的版本 |
| `*_processed` | 处理后的状态 | ⭐⭐ 是否正确使用 |

**诊断方法**：

```bash
# 搜索状态命名
grep -rn "before_trans" *.py
grep -rn "after_trans" *.py
grep -rn "_original" *.py

# 对比使用位置
# before_trans 出现位置 vs after_trans 出现位置
# 是否有路径用错状态？
```

### 诊断流程 ⭐⭐⭐

```
实现一致性问题？
│
├─ [1] 检查是否有多路径实现
│   ├─ 搜索 get_cpu、get_hccl_mm、get_npu、get_graph
│   └─ 存在多路径 → 对比路径间参数传递 ⭐⭐⭐
│
├─ [2] 对比权重传递
│   ├─ 检查 before_trans vs after_trans 命名
│   ├─ 对比各路径使用的权重状态
│   └─ 发现不一致 → 统一转置逻辑 ⭐⭐⭐
│
├─ [3] 检查参数语义
│   ├─ 查阅API文档中参数含义
│   ├─ 测试API实际行为（不要假设）
│   └─ 发现语义差异 → 明确统一语义 ⭐⭐
│
├─ [4] 检查量化维度
│   ├─ 权重shape vs scale shape
│   ├─ 转置后维度是否匹配
│   └─ 不匹配 → 调整scale维度 ⭐⭐
│
└─ [5] 检查API调用差异
    ├─ 不同路径调用不同API
    ├─ 对比API参数传递
    └─ 发现差异 → 统一API使用方式
```

### 修复方案模板 ⭐⭐⭐

```python
# 修复方案1：统一转置逻辑（推荐）

def get_npu(self):
    """NPU路径：统一用手动转置权重"""
    
    # ✅ 根据转置标志选择已转置或未转置权重
    gmm_weight_to_use = self.gmm_weight if self.trans_gmm_weight_flag else self.gmm_weight_before_trans
    mm_weight_to_use = self.mm_weight if (self.trans_mm_weight_flag and self.mm_out_flag) else self.mm_weight_before_trans
    
    gmm_y, mm_y, permute_out = torch_npu.npu_alltoallv_gmm(
        gmm_x=self.gmm_x,
        gmm_weight=gmm_weight_to_use,  # ✅ 统一状态
        trans_gmm_weight=False,  # ✅ 禁用API内部转置
        
        mm_x=self.mm_x if self.mm_out_flag else None,
        mm_weight=mm_weight_to_use if self.mm_out_flag else None,
        trans_mm_weight=False,  # ✅ 禁用API内部转置
    )
```

```python
# 修复方案2：量化scale维度调整

def get_input_weight(self, weight_same=0):
    # 权重和scale一起处理
    if hasattr(self, 'gmm_weight_scale'):
        self.gmm_weight_scale_before_trans = self.gmm_weight_scale
        
        if self.trans_gmm_weight_flag:
            # 权重转置 [E, K, N] → [E, N, K]
            self.gmm_weight = torch.transpose(self.gmm_weight, 1, 2)
            
            # ✅ Scale维度调整：[E, N] → [E, K]
            # 根据量化模式调整
            self.gmm_weight_scale = self.adjust_scale_dimension(self.gmm_weight_scale_before_trans)
```

### 关键经验

| 现象 | 诊断方向 | 根因类型 |
|-----|---------|---------|
| 多路径结果不一致 | 对比参数传递 | 权重状态不一致 ⭐⭐⭐ |
| 参数语义变化 | 查阅文档+测试 | API语义差异 ⭐⭐ |
| 状态命名混乱 | grep状态命名 | before/after用错 ⭐⭐⭐ |
| 量化维度变化 | 权重vs scale shape | 维度不匹配 ⭐⭐ |

---

## 综合诊断决策树（更新版）

```
精度问题诊断决策树
│
├─ 现象：偶现失败 / 批跑失败单跑通过
│   └─ 类别：流水线与同步 [1]
│       ├─ 检查 PipeBarrier
│       ├─ 检查多核同步
│       ├─ 检查 Duplicate/Scalar依赖
│       └─ 检查 V_S/V_MTE3等硬事件
│
├─ 现象：UB超限 / 末尾脏数据 / 数据踩踏
│   └─ 类别：内存与地址对齐 [2]
│       ├─ 检查 AllocTensor align_size
│       ├─ 检查 Double Buffer ×2
│       ├─ 检查量化压缩比
│       ├─ 检查 DataCopyPad使用
│       └─ 检查小tensor位置
│
├─ 现象：输出全0 / 特定Shape失败 / 专家异常
│   └─ 类别：Tiling与边界逻辑 [3]
│       ├─ Dump Tiling M/K/N
│       ├─ 检查 Token=0分支
│       ├─ 检查三维合轴
│       └─ 检查特殊专家更新
│
├─ 现象：微小误差 / Golden异常 / Scale错误 / Nan/Inf
│   └─ 类别：量化与数值精度 [4]
│       ├─ 检查 PyTorch版本
│       ├─ 检查量化模式区分
│       ├─ 检查 Scale对齐(128)
│       └─ 检查边界值溢出
│
├─ 现象：图外失败 / 空Tensor报错
│   └─ 类别：框架与图编译 [5]
│       ├─ 检查 Fusion Pass识别
│       ├─ 检查空Tensor拦截统一性
│       └─ 检查 Transpose融合
│
└─ 现象：多卡失败 / 批跑失败
    └─ 类别：集合通信与API [6]
        ├─ 检查 Base分形对齐
        ├─ 检查 shmem_signal寻址
        └─ 检查多卡流水同步
│
└─ 现象：多路径不一致 / 参数语义变化 / 状态错误 ⭐NEW
    └─ 类别：实现一致性 [7]
        ├─ 检查多路径权重传递 ⭐⭐⭐
        ├─ 检查 before_trans/after_trans状态 ⭐⭐⭐
        ├─ 检查 trans_*参数语义 ⭐⭐
        ├─ 检查量化scale维度匹配 ⭐⭐
        └─ 检查API调用差异
```

---

## 案例索引表

按问题类别索引31个案例：

| 类别 | 案例ID | 算子名称 | 关键根因 |
|-----|-------|---------|---------|
| **流水线与同步** | #2, #11, #18, #19, #26 | MOEDistributeDispatchV2, dispatch_combine, Dispatch V2, Moe dispatch API, QuantMatmulAllreduceV3 | SyncFunc缺失、Duplicate同步、多核同步 |
| **内存与对齐** | #4, #5, #6, #9, #16, #17, #19, #20, #24 | MOEDistributeDispatchV2, combine, Allgather, aclnnAlltoallQuantMatmul, dispatchv2, QuantAllreduce, FFNToAttention | UB超限、H非对齐、Scale踩踏、偏移计算 |
| **Tiling与边界** | #8, #10, #14, #25, #27 | alltoallv_quant_gmm, quantgmmalltoallv, alltoallvquantgmm, QuantMatmuAllReduceV4, DispatchV2/Combine/V2 | M=0、Token=0、三维合轴、专家数更新 |
| **量化与数值** | #1, #5, #7, #12, #17, #22 | MOEDistributeDispatchV2, combine, QuantMatmulAllreduceV4, allgathermatmulv2, dispatchv2, matmuAllReduceV2 | Golden版本、量化模式、Scale对齐、边界值 |
| **框架与图编译** | #13, #15, #25 | aclnnAlltoAllQuantMatmul, allgatherv2, QuantMatmuAllReduceV4 | Fusion Pass、空Tensor、Transpose融合 |
| **集合通信与API** | #3, #19, #21, #28 | Allreduce, Moe dispatch API, AllReduce API, allgatherv1 | shmem_signal、Base对齐、流水同步 |
| **实现一致性** ⭐NEW | #29, #30, #31 | alltoallvgroupedmatmul, alltoallvquantgroupedmatmul, groupedmatmulallreduce | 权重转置不一致、scale维度变化、参数语义差异 |