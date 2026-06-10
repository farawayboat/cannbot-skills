# QuantMatmulGeluExample

## 基于blaze的mamtul算子脚手架

本工程是一个 **基于blaze的matmul算子的registry-invoke 脚手架模板**，
基于 Blaze/tensor_api 实现 matmul 的 AIC 侧流水，通过自定义 Epilogue 实现 AIV 侧 eltwise 后处理，
通过 MatmulKernelFused 模板桥接 AIC/AIV 双侧，形成完整融合流水。

本脚手架可供 ops-registry-invoke 工作流在开发 CV 融合算子时参考复用。

## 产品支持情况

| 产品 | 是否支持 |
| ---- | :----:|
 |Atlas A3 推理系列产品/Ascend950|√|

## 功能说明

- 算子功能：量化矩阵乘 + 激活函数融合计算。

- 计算公式：

$$
y = \text{gelu\_tanh}(\text{matmul\_int32}(x1, x2^T) \times \text{scale}[n] \times \text{pertoken\_scale}[m] + \text{bias}[n])
$$

- 融合结构：
  - **AIC 侧**: BlockMmad 做 int8×int8 → int32 matmul，结果经 CopyL0C2UB 落到 UB
  - **AIV 侧**: ScaleGeluEpilogueRegBase 读取 UB int32，做 scale/pertoken/gelu，写回 GM bf16
  - **CV 同步**: MatmulKernelFused 内部 CrossCoreSetFlag/WaitFlag 同步 AIC/AIV

## 目录结构

```
quant_matmul_gelu_example/
├── op_host/                             # Host 侧代码
│   ├── quant_matmul_gelu_example_def.cpp     # 算子定义
│   ├── quant_matmul_gelu_example_infershape.cpp  # 形状推导
│   └── arch35/                          # arch35 架构 Tiling
│       ├── quant_matmul_gelu_example_tiling.h
│       └── quant_matmul_gelu_example_tiling.cpp
├── op_kernel/                           # Kernel 侧代码
│   ├── quant_matmul_gelu_example_arch35.cpp   # MIX Kernel 入口（AIC+AIV）
│   ├── custom_compile_options.ini       # opbuild 编译选项注入
│   └── arch35/                          # arch35 架构实现
│       ├── quant_matmul_gelu_example.h          # Kernel 空占位头文件
│       ├── quant_matmul_gelu_example_tiling_data.h  # TilingData 结构体
│       ├── quant_matmul_gelu_example_tiling_key.h   # TilingKey 定义
│       ├── common/                       # 共享工具代码
│       │   ├── host_utils/              # Host 辅助（ACL RAII、IO）
│       │   └── kernel_utils/            # Kernel 辅助（常量、layout、tuple）
│       └── include/                      # Blaze 基础设施 + Epilogue
│           ├── block/                    # BlockMmad + BlockScheduler
│           ├── epilogue/                 # [MODIFY] 核心定制点 — AIV 后处理
│           │   ├── cv_sync_constants.h  # CV 同步常量
│           │   ├── identity_eltwise_epilogue.h  # Identity Epilogue（仅 Cast+输出）
│           │   ├── relu_epilogue.h      # ReLU Epilogue（Cast→ReLU→输出）
│           │   ├── sigmoid_epilogue.h   # Sigmoid Epilogue（Cast→Sigmoid→输出）
│           │   └── scale_gelu_epilogue_regbase.h  # ScaleGelu Epilogue（RegBase版）
│           ├── kernel/                   # MatmulKernel / MatmulKernelFused
│           ├── policy/                   # DispatchPolicy
│           ├── tiling/                   # SWAT Tiling 引擎
│           └── utils/                    # 常量定义
├── op_api/                              # ACLNN 接口
│   ├── aclnn_quant_matmul_gelu_example.h     # L2 API 头文件
│   ├── aclnn_quant_matmul_gelu_example.cpp   # L2 API 实现
│   ├── quant_matmul_gelu_example.h           # L0 API 头文件
│   └── quant_matmul_gelu_example.cpp         # L0 API 实现
├── op_graph/                            # Graph mode proto
│   ├── CMakeLists.txt
│   └── quant_matmul_gelu_example_proto.h
├── examples/                            # 算子调用示例
│   ├── CMakeLists.txt
│   ├── run.sh
│   ├── gen_golden.py
│   └── test_aclnn_quant_matmul_gelu_example.cpp
├── third_party/
│   └── tensor_api/                      # Blaze/tensor_api 库（共享依赖）
├── CMakeLists.txt                       # 构建配置
├── build.sh                             # 构建脚本
└── README.md                            # 本文档
```

## 快速验证

```bash
# 1. 设置环境变量
source /home/y00949561/Ascend/cann/set_env.sh

# 2. 编译算子
bash build.sh --soc=ascend950 -j8

# 3. 安装算子包
./build/custom_opp_ubuntu_*.run

# 4. 运行示例
cd examples && bash run.sh
```

## 参数说明

<table style="undefined;table-layout: fixed; width: 980px"><colgroup>
  <col style="width: 100px">
  <col style="width: 150px">
  <col style="width: 280px">
  <col style="width: 330px">
  <col style="width: 120px">
  </colgroup>
  <thead>
    <tr>
      <th>参数名</th>
      <th>输入/输出/属性</th>
      <th>描述</th>
      <th>数据类型</th>
      <th>数据格式</th>
    </tr></thead>
  <tbody>
    <tr>
      <td>x1</td>
      <td>输入</td>
      <td>左矩阵，shape=(M,K)，不转置。</td>
      <td>INT8</td>
      <td>ND</td>
    </tr>
    <tr>
      <td>x2</td>
      <td>输入</td>
      <td>右矩阵，shape=(N,K)，转置语义（物理行主序=列主序）。</td>
      <td>INT8</td>
      <td>ND</td>
    </tr>
    <tr>
      <td>scale</td>
      <td>输入</td>
      <td>perchannel 反量化因子，shape=(N)。</td>
      <td>FLOAT</td>
      <td>ND</td>
    </tr>
    <tr>
      <td>pertoken_scale</td>
      <td>输入</td>
      <td>pertoken 反量化因子，shape=(M)。</td>
      <td>FLOAT</td>
      <td>ND</td>
    </tr>
    <tr>
      <td>bias</td>
      <td>输入</td>
      <td>perchannel bias，shape=(N)。aclnn 外部接口为 BF16，L2 层 cast 为 float 后下发。</td>
      <td>BF16</td>
      <td>ND</td>
    </tr>
    <tr>
      <td>y</td>
      <td>输出</td>
      <td>融合输出，shape=(M,N)。</td>
      <td>BF16</td>
      <td>ND</td>
    </tr>
  </tbody></table>

## 约束说明

- 仅支持 2D GEMM（无 batch 维度）
- M、N、K 必须 >= 16（BLOCK_CUBE 对齐约束）
- 仅支持 Ascend950 (DAV_3510) 架构
- x2 为 (N,K) 转置语义，物理行主序即列主序（DNExtLayoutPtn）
- bias 外部接口 dtype 为 BF16，框架自动 cast 为 float

## 融合算子定制指南（[MODIFY] 标记说明）

本脚手架使用 `[MODIFY]` 标记标注所有需要根据新算子需求修改的位置。
开发新 AIC+AIV 融合算子时，核心定制点如下：

### 1. Epilogue（op_kernel/arch35/include/epilogue/）

**这是最核心的定制点**。Epilogue 类定义了 AIV 侧的所有计算逻辑：
- 输入类型 (L0CDataType)、输出类型 (OutputType)、计算类型 (ComputeType)
- UB 布局（Init 函数中的 buffer 分配）
- 计算流水（operator() 函数中的 eltwise 逻辑）
- CV 同步（PipeBarrier + CrossCoreSetFlag）

**可用 Epilogue 模板**（见 `op_kernel/arch35/include/epilogue/` 目录）：

| Epilogue | 计算流水 | 适用场景 | Params |
|----------|----------|----------|--------|
| `IdentityEltwiseEpilogue<L0C,Out,Comp>` | Cast→Cast→DataCopyPad | 纯 matmul 输出 | `{output}` |
| `ReluEpilogue<L0C,Out,Comp>` | Cast→ReLU(max(0,x))→Cast→DataCopyPad | matmul+ReLU 融合 | `{output}` |
| `SigmoidEpilogue<L0C,Out,Comp>` | Cast→1/(1+Exp(-x))→Cast→DataCopyPad | matmul+Sigmoid 融合 | `{output}` |
| `ScaleGeluEpilogueRegBase` | int32→scale*pertoken+bias→gelu→bf16 (RegBase) | 量化matmul+Gelu 融合 | `{scale,pertoken,bias,output}` |

**L0CDataType 选择规则**：

| x1/x2 dtype | L0CDataType | DATA_SIZE_FP16 |
|-------------|-------------|----------------|
| INT8        | `int32_t`   | 1              |
| BF16        | `float`     | 2              |
| FP16        | `float`     | 2              |
| FP8_E5M2    | `float`     | 1              |

**创建自定义 Epilogue 的步骤**：
1. 复制 IdentityEltwiseEpilogue 或 ReluEpilogue 作为起点
2. 在 Cast(L0C→Compute) 之后插入您的 eltwise 计算
3. 在 Cast(Compute→Output) 之前完成所有 eltwise 操作
4. 保持 PipeBarrier<PIPE_ALL>() + CrossCoreSetFlag 序列不变
5. 如需额外 GM 输入（bias/scale），在 Params 中添加 GM 地址，在 Init 中初始化 GlobalTensor

### 2. Kernel 入口（op_kernel/quant_matmul_gelu_example_arch35.cpp）

连接 AIC BlockMmad 和 AIV EpilogueOp 的组装点：
- 类型别名 (AType/BType/CType) — 与 L0CDataType 和 DATA_SIZE_FP16 联动
- Layout 配置 (layoutA/layoutB/layoutC) — NDExt/DNExt/NZ 三种选择
- DispatchPolicy 和 BlockScheduler
- Params 构造（tiling 字段映射 + Epilogue 参数）

**Layout 选择规则**：

| layout 模板 | 语义 | 适用场景 |
|-------------|------|----------|
| `NDExtLayoutPtn` | 行主序（不转置） | A=(M,K) 不转置，B=(K,N) 不转置 |
| `DNExtLayoutPtn` | 列主序（转置语义） | A=(K,M) 转置，B=(N,K) 转置语义 |
| `NZLayoutPtn` | fractal/NZ 格式 | B 预排为 (K/16,N/16,16,16) fractal 块 |

**多 Kernel Entry 配置**（注释形式示例已包含在本文件中）：
- 由于 AType/BType/Layout/EpilogueOp 都是编译时模板参数，无法运行时切换
- 如需支持多种组合，每种组合定义一个独立 `__global__ __aicore__` 函数
- Host 侧根据属性/输入 dtype 选择对应 TilingKey
- 注释形式提供了三种示例配置：
  - bf16 matmul + ReLU 融合
  - bf16 matmul + Identity（纯 matmul 输出）
  - int8 matmul + Sigmoid + NZLayoutPtn 的 B 矩阵

### 3. 数据类型与 Tiling 常量

- `matmul_tiling_constant.h` 中的 `DATA_SIZE_FP16`：输入 dtype 的字节数
  切换 dtype 时必须修改此常量，否则 L1/L0 内存预算计算错误，导致 Tiling 过切或欠切：
  - int8 → DATA_SIZE_FP16=1
  - bf16/fp16 → DATA_SIZE_FP16=2
  - fp8_e5m2 → DATA_SIZE_FP16=1
  - fp32 → DATA_SIZE_FP16=4
- `common_utils.h` 中的 `UB_SIZE`：AIV 侧 UB 容量（DAV_3510=248KB）

### 4. Host 侧（op_host/）

- `_def.cpp`: Input/Output 定义、DataType、AICoreConfig
  - 泛化场景：多 dtype 组合需配合多 TilingKey + 多 kernel entry
  - 单一 TilingKey 场景：仅声明最常见的 dtype 组合
- `_infershape.cpp`: 形状推导逻辑、InferDataType
  - 动态 transpose 场景：K 维度位置取决于 transpose 属性
- `_tiling.cpp`: hasBias/isATrans/isBTrans 参数、形状提取逻辑
  - isATrans/isBTrans 与 kernel entry 的 layoutA/layoutB 必须一致：
    - isATrans=false → layoutA=NDExtLayoutPtn
    - isATrans=true → layoutA=DNExtLayoutPtn
    - isBTrans=false → layoutB=NDExtLayoutPtn
    - isBTrans=true → layoutB=DNExtLayoutPtn
  - 自定义 Tiling 字段赋值在 Blaze memcpy 之后追加

### 5. ACLNN API（op_api/）

- `aclnn_{op}.cpp`: CheckDtypeValid、CheckShape、Contiguous + Cast 序列
  - CheckDtypeValid 需与 kernel entry 的 dtype 组合一致
  - bf16 组合下无需 scale/pertoken 参数，可简化函数签名
  - bias bf16→float cast 仅适用于 int8 量化场景
- `{op}.cpp`: OP_TYPE_REGISTER、IsAiCoreSupport、ADD_TO_LAUNCHER_LIST_AICORE 的 OP_INPUT 列表
  - OP_INPUT 列表必须与 kernel 入口 GM 参数顺序一致

### 6. 构建配置

- `CMakeLists.txt`: package_name、ARCH_COMPUTE_UNITS
- `op_host/CMakeLists.txt`: -I 路径（op_kernel/arch35/include 和 common）
- `op_kernel/CMakeLists.txt`: OP_TYPE、KERNEL_FILE、-I 路径
- `custom_compile_options.ini`: opbuild -I 注入
- `build.sh`: SUPPORT_COMPUTE_UNITS、CANN 环境路径

---

## 泛化四大维度详细指南

本脚手架的泛化设计覆盖四个核心维度，每个维度都有清晰的自定义路径：

### 维度 1：Matmul 输入 dtype 泛化

**目标**：支持 int8/bf16/fp16/fp8 等多种 matmul 输入组合。

**修改清单**（以 int8→bf16 切换为例）：

| 文件 | 修改点 | 新值 |
|------|--------|------|
| `op_kernel/arch35.cpp` | AType/BType | `bfloat16_t` |
| `op_kernel/arch35.cpp` | CType | `bfloat16_t` (无变化) |
| `op_kernel/arch35.cpp` | EpilogueOp | `ReluEpilogue<float, bfloat16_t, float>` (L0C=float for bf16) |
| `op_kernel/arch35.cpp` | EpilogueParams | `{y}` (无 scale/pertoken) |
| `matmul_tiling_constant.h` | DATA_SIZE_FP16 | `2UL` |
| `_def.cpp` | x1/x2 DataType | `{ge::DT_BF16}` |
| `_def.cpp` | scale/pertoken | 去除或保留 |
| `_tiling.cpp` | hasBias | 根据需要 |
| `aclnn_{op}.cpp` | CheckDtypeValid | x1/x2 DT_BF16 |
| `quant_matmul_gelu_example.cpp` | IsAiCoreSupport | DT_BF16 |
| `quant_matmul_gelu_example.cpp` | AllocTensor | DT_BF16 (无变化) |

**注意**：bf16/fp16 matmul 的 L0CDataType=float，不需要 scale/pertoken 反量化步骤。

### 维度 2：Transpose 泛化

**目标**：支持 transA/transB 的灵活组合。

**Layout 与 isATrans/isBTrans 的映射关系**：

| isATrans | layoutA | 物理含义 |
|----------|---------|----------|
| false    | NDExtLayoutPtn | A=(M,K) 行主序 |
| true     | DNExtLayoutPtn | A=(K,M) 列主序（转置语义） |

| isBTrans | layoutB | 物理含义 |
|----------|---------|----------|
| false    | NDExtLayoutPtn | B=(K,N) 行主序 |
| true     | DNExtLayoutPtn | B=(N,K) 列主序（转置语义） |

**修改清单**（以 B 不转置为例）：

| 文件 | 修改点 | 新值 |
|------|--------|------|
| `op_kernel/arch35.cpp` | layoutB | `NDExtLayoutPtn` |
| `_tiling.cpp` | isBTrans | `false` |
| `_infershape.cpp` | x2 K 位置 | 无变化（仍为 x2[-1]） |
| `aclnn_{op}.cpp` | x2 描述 | B=(K,N) 不转置 |

**动态 transpose（属性驱动）**：
- 在 `_def.cpp` 添加 `.Attr("transpose_x1", ge::AttrValue::BOOL, false)` 等属性声明
- 在 `_tiling.cpp` 从 `context->GetAttr<bool>("transpose_x1")` 读取
- 需配合多 TilingKey + 多 kernel entry 使用

### 维度 3：NZ Layout 泛化

**目标**：支持 B 矩阵的 NZ（fractal）格式，避免运行时转换开销。

**NZ 格式说明**：
- B 矩阵预排为 `(K/16, N/16, 16, 16)` 的 fractal 块格式
- `NZLayoutPtn` 直接读取这种格式，无需运行时 layout 转换
- NZ 格式对 matmul 性能有显著提升（减少 L1 重排开销）

**修改清单**：

| 文件 | 修改点 | 新值 |
|------|--------|------|
| `op_kernel/arch35.cpp` | layoutB | `AscendC::Te::NZLayoutPtn` |
| `_def.cpp` | x2 Format | `{ge::FORMAT_FRACTAL_NZ}` 或保留 ND |
| `_tiling.cpp` | isBTrans | 需与 NZLayoutPtn 的物理语义一致 |

### 维度 4：AIV Epilogue 泛化

**目标**：支持任意 eltwise 后处理（不只是 gelu）。

**可用 Epilogue 模板及使用方法**：

| Epilogue | 使用方法 | L0CDataType 模板参数 |
|----------|----------|---------------------|
| IdentityEltwiseEpilogue | `IdentityEltwiseEpilogue<L0CDataType, OutputType, ComputeType>` | int8→int32_t, bf16→float |
| ReluEpilogue | `ReluEpilogue<L0CDataType, OutputType, ComputeType>` | int8→int32_t, bf16→float |
| SigmoidEpilogue | `SigmoidEpilogue<L0CDataType, OutputType, ComputeType>` | int8→int32_t, bf16→float |
| ScaleGeluEpilogueRegBase | `ScaleGeluEpilogueRegBase` (非模板，固定 L0C=int32) | 固定 int32_t |

**修改清单**（以 int8 matmul + Sigmoid 融合为例）：

| 文件 | 修改点 | 新值 |
|------|--------|------|
| `op_kernel/arch35.cpp` | EpilogueOp | `SigmoidEpilogue<int32_t, bfloat16_t, float>` |
| `op_kernel/arch35.cpp` | EpilogueParams | `{y}` (只需 output 地址) |
| `op_kernel/arch35.cpp` | #include | `sigmoid_epilogue.h` |
| `_def.cpp` | 描述 | sigmoid 后处理 |

**创建全新自定义 Epilogue 的步骤**：
1. 复制 `identity_eltwise_epilogue.h` 作为起点
2. 重命名类（如 `MyCustomEpilogue`）
3. 修改 `Params` 结构体（添加额外 GM 地址如 bias/scale）
4. 在 `Init` 中初始化额外 GlobalTensor
5. 在 `operator()` 的 Cast 之后插入 eltwise 计算
6. 保持 `PipeBarrier<PIPE_ALL>()` + `CrossCoreSetFlag` 序列不变

---

## 多 dtype+layout+epilogue 组合的实现策略

由于 AType/BType/Layout/EpilogueOp 都是编译时模板参数，**无法在运行时通过 TilingData 切换**。
支持多组合有两种策略：

### 策略 A：单一 TilingKey + 固定组合（推荐，最简单）

- 一个 kernel entry，一种 dtype+layout+epilogue 组合
- 适合大多数场景：大多数融合算子只有一种典型配置
- 当前脚手架使用此策略

### 策略 B：多 TilingKey + 多 kernel entry

- 每种组合定义一个独立 `__global__ __aicore__` 函数（见 kernel 入口注释示例）
- Host 侧根据属性/输入 dtype 选择对应 TilingKey
- opbuild 为每条 SEL 编译独立 kernel binary
- 注意：DAV_3510 Bisheng 编译器对 dual SEL 支持有限
- 参考 `add_example_tiling_key.h` 的 `ASCENDC_TPL_ARGS_DECL` 写法

## 关键架构特性

| 特性 | 说明 |
|------|------|
| MIX 编译 | registry-invoke opbuild 默认对 AIC+AIV 双侧编译，无需 `__mix__` 属性 |
| CV 同步 | MatmulKernelFused 内 `if ASCEND_IS_AIC / if ASCEND_IS_AIV` 分支天然形成 |
| PipeBarrier | Epilogue 在 CrossCoreSetFlag 之前必须调用 PipeBarrier<PIPE_ALL>()，避免多 tile UB 冲突 |
| 单一 TilingKey | DAV_3510 Bisheng 编译器不支持 dual SEL，单一 TilingKey 是稳妥选择 |
| bias bf16→float | 框架自动将自定义 AiCore 算子的 bf16 输入 cast 为 float，L2 层需显式 Cast |
| 编译时模板 | AType/BType/Layout/EpilogueOp 不可运行时切换，多组合需多 kernel entry |