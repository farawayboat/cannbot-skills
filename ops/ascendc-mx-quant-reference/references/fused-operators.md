# 融合量化算子参考

## 一、融合量化算子全景

融合算子将常见计算（激活函数、归一化等）与 MX 量化合并为单个算子，减少 HBM 读写次数，提升端到端性能。

### 算子列表

| 算子 | 位置 | 前置计算 | 量化轴 | blocksize | 编程模型 |
|------|------|---------|--------|-----------|---------|
| SwigluMxQuant | `ops-nn/quant/swiglu_mx_quant/` | SwiGLU 激活 | -1/-2 | 32 | RegBase (_apt) |
| SwigluMxQuantWithDualAxis | `ops-nn/quant/swiglu_mx_quant_with_dual_axis/` | SwiGLU + 双轴量化 | -1 和 -2 | 32 | RegBase (_apt) |
| RmsNormDynamicMxQuant | `ops-nn/norm/rms_norm_dynamic_mx_quant/` | RmsNorm | 尾轴 | 32 | RegBase (_apt) |
| AddRmsNormDynamicMxQuant | `ops-nn/norm/add_rms_norm_dynamic_mx_quant/` | Add + RmsNorm | 尾轴 | 32 | RegBase (_apt) |

### 共同特征

- **blocksize 固定为 32**：融合后数据在 UB 中，只做最简路径量化
- **量化轴固定为尾轴或 -1/-2**：融合算子不需要支持任意轴
- **使用 RegBase 编程模型**：通过 `ExtendCfgInfo("opFile.value", "xxx_apt")` 指定
- **scale 输出固定为 FLOAT8_E8M0**，2-interleave 格式
- **仅支持 Ascend 950**

---

## 二、SwigluMxQuant

### 计算流程

```
输入 x [M, 2N]
    │
    ├── split(dim=activate_dim) ──→ gate [M, N], hidden [M, N]
    │
    ├── swish = sigmoid(gate) * gate
    │
    ├── act = swish * hidden          ← SwiGLU 激活
    │
    └── MxQuant(act, axis, blocksize=32)  ← 块量化
         │
         ├── y [M, N]          (FP4/FP8)
         └── mxscale [M, ?, 2] (FLOAT8_E8M0)
```

### 关键约束

- `activate_dim` 和 `axis` 取值范围 [-1, -2]
- 当前实现限制：仅支持 `activate_dim = -1` 且 `axis = -1`
- 输入 x 在 activate_dim 上的尺寸必须是 2 的倍数
- 当 dst_type 为 FP4 时，最后一维必须能被 4 整除

### 特有属性

| 属性 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| activate_dim | INT64 | -1 | SwiGLU 的分割维度 |
| activate_left | BOOL | false | 激活左半部还是右半部 |
| swiglu_mode | INT64 | 0 | 变体计算方式（预留） |
| clamp_limit | FLOAT | 7.0 | 变体参数（预留） |
| glu_alpha | FLOAT | 1.702 | 变体参数（预留） |
| glu_bias | FLOAT | 1.0 | 变体参数（预留） |
| group_mode | INT64 | 0 | group_index 模式（count/cumsum） |

### def.cpp 特点

- 输入 group_index 为 OPTIONAL，支持 INT32/INT64
- dtype 组合数 = 2(输入) × 2(group) × 4(输出) = 16 组
- AICore 配置使用 `ExtendCfgInfo("opFile.value", "swiglu_mx_quant_apt")`

### 文件结构

```
swiglu_mx_quant/
├── op_host/
│   ├── swiglu_mx_quant_def.cpp
│   ├── swiglu_mx_quant_infershape.cpp
│   └── arch35/
│       ├── swiglu_mx_quant_tiling_arch35.h
│       └── swiglu_mx_quant_tiling_arch35.cpp
├── op_kernel/
│   ├── swiglu_mx_quant_apt.cpp           ← RegBase 入口
│   └── arch35/
│       ├── swiglu_mx_quant_common.h
│       ├── swiglu_mx_quant_last_last.h   ← 尾轴量化实现
│       └── swiglu_mx_quant_tiling_data.h
└── tests/ut/
    ├── op_host/...
    └── op_kernel/...
```

---

## 三、RmsNormDynamicMxQuant

### 计算流程

```
输入 x [B, S, H], gamma [H], beta [H] (可选)
    │
    ├── rms = sqrt(mean(x²) + epsilon)
    │
    ├── norm_out = (x / rms) * gamma + beta    ← RmsNorm
    │
    └── MxQuant(norm_out, axis=-1, blocksize=32)  ← 块量化
         │
         ├── y [B, S, H]           (FP4/FP8)
         ├── mxscale [B, S, ?, 2]  (FLOAT8_E8M0)
         └── rstd [B, S]           (FP32, 可选)
```

### 关键约束

- gamma shape 必须与 x 最后一维一致
- beta（可选）shape 必须与 gamma 一致
- gamma/beta dtype 可以是与 x 相同或 FLOAT32
- 量化固定在尾轴，blocksize=32
- FP4 输出时 x 尾轴必须为偶数

### 特有属性

| 属性 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| epsilon | FLOAT32 | 1e-6 | 数值稳定性参数 |
| output_rstd | BOOL | false | 是否输出 rstd |

### 多路径 Tiling 策略

RmsNormDynamicMxQuant 的 Tiling 比 SwigluMxQuant 更复杂，有 4 种策略：

| 策略 | 文件 | 使用场景 |
|------|------|---------|
| base | `rms_norm_dynamic_mx_quant_base_tiling.cpp` | 通用基线 |
| full_load | `rms_norm_dynamic_mx_quant_full_load_tiling.cpp` | 尾轴能一次装入 UB |
| reduce_empty | `rms_norm_dynamic_mx_quant_reduce_empty_tiling.cpp` | 归约为空（特殊 shape） |
| recompute | `rms_norm_dynamic_mx_quant_recompute_tiling.cpp` | 尾轴太大需重算 |

选择逻辑：
```
if 尾轴 <= UB容量:
    → full_load（一次加载，最快）
elif 特殊shape条件:
    → reduce_empty
else:
    → recompute 或 base
```

### 文件结构

```
rms_norm_dynamic_mx_quant/
├── op_host/
│   ├── rms_norm_dynamic_mx_quant_def.cpp
│   ├── rms_norm_dynamic_mx_quant_infershape.cpp
│   ├── op_api/                        ← 含 aclnn 接口实现
│   └── arch35/
│       ├── rms_norm_dynamic_mx_quant_tiling.h
│       ├── rms_norm_dynamic_mx_quant_base_tiling.cpp
│       ├── rms_norm_dynamic_mx_quant_full_load_tiling.cpp
│       ├── rms_norm_dynamic_mx_quant_reduce_empty_tiling.cpp
│       └── rms_norm_dynamic_mx_quant_recompute_tiling.cpp
├── op_kernel/
│   ├── rms_norm_dynamic_mx_quant_apt.cpp
│   └── arch35/
│       ├── rms_norm_dynamic_mx_quant_tiling_data.h
│       ├── rms_norm_dynamic_mx_quant_tiling_key.h
│       └── rms_norm_dynamic_mx_quant_reduce_empty.h
└── op_graph/
    └── rms_norm_dynamic_mx_quant_proto.h
```

---

## 四、AddRmsNormDynamicMxQuant

### 计算流程

```
输入 x1 [B, S, H], x2 [B, S, H], gamma [H], beta [H] (可选)
    │
    ├── x = x1 + x2                           ← 逐元素加
    │
    ├── rms = sqrt(mean(x²) + epsilon)
    │
    ├── norm_out = (x / rms) * gamma + beta    ← RmsNorm
    │
    └── MxQuant(norm_out, axis=-1, blocksize=32)
         │
         ├── y [B, S, H]           (FP4/FP8)
         ├── x [B, S, H]           (FP16/BF16, 加法结果)
         ├── mxscale [B, S, ?, 2]  (FLOAT8_E8M0)
         └── rstd [B, S]           (FP32, 可选)
```

### 与 RmsNormDynamicMxQuant 的差异

| 差异项 | RmsNormDynamicMxQuant | AddRmsNormDynamicMxQuant |
|--------|----------------------|--------------------------|
| 输入数量 | 1 个 (x) | 2 个 (x1, x2) |
| 额外输出 | rstd (可选) | x (加法结果) + rstd |
| 前置计算 | 无 | 逐元素加 |
| UB 需求 | 较小 | 需容纳 x1+x2 的中间结果 |
| Tiling 策略 | 4 种 | 3 种 (base, r_full_load, split_r) |

### 文件结构

```
add_rms_norm_dynamic_mx_quant/
├── op_host/
│   ├── add_rms_norm_dynamic_mx_quant_def.cpp
│   ├── add_rms_norm_dynamic_mx_quant_infershape.cpp
│   ├── add_rms_norm_dynamic_mx_quant_tiling.cpp
│   ├── op_api/
│   └── arch35/
│       ├── add_rms_norm_dynamic_mx_quant_tiling.h
│       ├── add_rms_norm_dynamic_mx_quant_tiling_base_arch35.cpp
│       ├── add_rms_norm_dynamic_mx_quant_tiling_r_full_load_arch35.cpp
│       └── add_rms_norm_dynamic_mx_quant_tiling_split_r_arch35.cpp
├── op_kernel/
│   ├── add_rms_norm_dynamic_mx_quant_apt.cpp
│   └── arch35/
│       ├── add_rms_norm_dynamic_mx_quant_tiling_data.h
│       ├── add_rms_norm_dynamic_mx_quant_tiling_key.h
│       └── add_rms_norm_dynamic_mx_quant_reduce_empty.h
└── op_graph/
    └── add_rms_norm_dynamic_mx_quant_proto.h
```

---

## 五、DynamicDualLevelMxQuant（多级量化）

### 计算流程

```
输入 x [B, S, H], smooth_scale [H] (可选)
    │
    ├── (可选) x = x * smooth_scale           ← smooth 预处理
    │
    ├── 第一级: 按 level0_block_size=512 分组
    │   ├── level0_scale = max(|block|) / FP4_MAX
    │   └── temp = cast_to_x_type(x / level0_scale)
    │
    └── 第二级: 按 level1_block_size=32 分组
        ├── shared_exp = floor(log2(max|temp|)) - emax
        ├── level1_scale = 2^shared_exp
        └── y = cast_to_FP4_E2M1(temp / level1_scale)
             │
             ├── y [B, S, H]              (FLOAT4_E2M1 固定)
             ├── level0_scale [B, S, ?]    (FLOAT32)
             └── level1_scale [B, S, ?, 2] (FLOAT8_E8M0)
```

### 关键特点

- **两级 blocksize**: L0=512（粗粒度，FP32 scale）→ L1=32（细粒度，E8M0 scale）
- **输出固定为 FP4_E2M1**
- **可选融合 smooth_scale**：量化前逐元素乘，减少一次 kernel 启动
- **仅量化尾轴**

### 特有属性/输入

| 参数 | 类型 | 说明 |
|------|------|------|
| smooth_scale | 可选输入, FP16/BF16 | 1D，长度=x 尾轴 |
| level0_block_size | INT64, 默认 512 | 第一级 blocksize |
| level1_block_size | INT64, 默认 32 | 第二级 blocksize |

---

## 六、开发新融合量化算子指南

### 步骤 1：确定融合可行性

评估前置计算是否适合与 MX 量化融合：

| 条件 | 要求 |
|------|------|
| 数据流方向 | 前置计算输出直接作为量化输入，无分支 |
| UB 容量 | 前置计算中间结果 + 量化 buffer 能装入 UB |
| 性能收益 | 融合后减少的 HBM 读写 > 增加的 UB 管理开销 |
| 量化轴 | 前置计算不改变量化轴上的数据布局 |

### 步骤 2：选择参考实现

| 前置计算类型 | 最佳参考 | 原因 |
|-------------|---------|------|
| 逐元素激活（SwiGLU/GELU/ReLU 等） | `swiglu_mx_quant/` | 激活函数不改变 shape |
| 归一化（RmsNorm/LayerNorm 等） | `rms_norm_dynamic_mx_quant/` | 需要多种 Tiling 策略处理不同尾轴大小 |
| 加法 + 归一化 | `add_rms_norm_dynamic_mx_quant/` | 多输入融合模式 |
| 逐元素乘 + 量化 | `dynamic_dual_level_mx_quant/` (smooth_scale) | smooth_scale 可选融合模式 |

### 步骤 3：实现要点

1. **def.cpp**:
   - 前置计算属性放前面，量化属性放后面（axis, dst_type, round_mode, scale_alg）
   - 使用 `ExtendCfgInfo("opFile.value", "{op}_apt")` 指定 RegBase 入口
   - dtype 组合数 = 输入类型数 × 可选输入类型数 × 输出类型数

2. **infershape.cpp**:
   - 先计算前置计算对 shape 的影响（如 SwiGLU 在 activate_dim 上减半）
   - 再基于变换后的 shape 计算 mxscale shape

3. **Tiling**:
   - 核心是 UB 内存规划：前置计算需要的 buffer + 量化需要的 buffer
   - 如果前置计算有归约（如 RmsNorm 的 mean），需要多种策略处理不同 shape

4. **Kernel (_apt.cpp)**:
   - 在 RegBase 框架中，先执行前置计算写入 UB
   - 前置计算结果直接在 UB 中供量化使用，不回写 HBM
   - 量化部分可复用 `dynamic_mx_quant_common.h` 中的 CalcElement 等工具函数
