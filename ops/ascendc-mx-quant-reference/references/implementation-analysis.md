# DynamicMxQuant 实现分析

## 源码目录结构

```
ops-nn/quant/dynamic_mx_quant/
├── CMakeLists.txt
├── README.md
├── docs/
│   ├── aclnnDynamicMxQuant.md          # V1 API 文档
│   └── aclnnDynamicMxQuantV2.md        # V2 API 文档（新增 dstTypeMax 参数）
├── op_host/
│   ├── dynamic_mx_quant_def.cpp        # 算子注册定义
│   ├── dynamic_mx_quant_infershape.cpp # Shape/DataType 推导
│   ├── arch35/
│   │   ├── dynamic_mx_quant_tiling_arch35.h    # Tiling 头文件（数据结构 + 类声明）
│   │   ├── dynamic_mx_quant_tiling_arch35.cpp  # 主 Tiling 逻辑
│   │   ├── dynamic_mx_quant_optimize_tiling_arch35.cpp  # 非尾轴优化 Tiling
│   │   └── dynamic_mx_quant_tail_axis_tiling_arch35.cpp # 尾轴 BlockSize=32 Tiling
│   └── config/ascend950/
│       └── dynamic_mx_quant_binary.json  # Binary 编译配置
├── op_kernel/
│   ├── dynamic_mx_quant.cpp              # Kernel 入口（tilingKey 分发）
│   └── arch35/
│       ├── dynamic_mx_quant_tilingdata.h              # TilingData 结构定义
│       ├── dynamic_mx_quant_common.h                  # 公共常量和工具函数
│       ├── dynamic_mx_quant_post.h                    # Scale 后处理
│       ├── dynamic_mx_quant_not_tail_axis_base.h      # 非尾轴基础实现（FP4）
│       ├── dynamic_mx_quant_not_tail_axis_base_fp8.h  # 非尾轴基础实现（FP8）
│       ├── dynamic_mx_quant_not_tail_axis.h           # 非尾轴主模板（FP4）
│       ├── dynamic_mx_quant_not_tail_axis_fp8.h       # 非尾轴主模板（FP8）
│       ├── dynamic_mx_quant_not_tail_axis_optimize.h      # 非尾轴小尾优化（FP4）
│       ├── dynamic_mx_quant_not_tail_axis_optimize_fp8.h  # 非尾轴小尾优化（FP8）
│       ├── dynamic_mx_quant_not_tail_axis_optimize_high_perf_small_tail.h  # 高性能小尾
│       ├── dynamic_mx_quant_not_tail_axis_optimize_high_perf_large_tail.h  # 高性能大尾
│       ├── dynamic_mx_quant_tail_axis.h           # 尾轴主模板（FP4）
│       └── dynamic_mx_quant_tail_axis_fp8.h       # 尾轴主模板（FP8）
├── op_graph/
│   └── dynamic_mx_quant_proto.h           # Graph 模式 proto 定义
├── examples/arch35/
│   └── test_aclnn_dynamic_mx_quant.cpp    # aclnn 调用示例
└── tests/ut/op_host/
    ├── test_dynamic_mx_quant_infershape.cpp
    └── arch35/test_dynamic_mx_quant_tiling.cpp
```

## 一、算子定义 (op_host/dynamic_mx_quant_def.cpp)

### 关键设计点

1. **输入输出 dtype 组合**：8 组对应关系，通过 `DataType` 列表对齐实现：
   - 位置 0-1: FP16/BF16 → FLOAT4_E2M1
   - 位置 2-3: FP16/BF16 → FLOAT4_E1M2
   - 位置 4-5: FP16/BF16 → FLOAT8_E4M3FN
   - 位置 6-7: FP16/BF16 → FLOAT8_E5M2

2. **属性定义**：
   - `axis`: 可选，默认 -1（尾轴）
   - `round_mode`: 可选，默认 "rint"
   - `dst_type`: 可选，默认 40（FLOAT4_E2M1）
   - `blocksize`: 可选，默认 32
   - `scale_alg`: 可选，默认 0
   - `dst_type_max`: 可选，Version(2)，默认 0.0 — 仅在 V2 接口中可用

3. **AICore 配置**：
   ```cpp
   aicoreConfig.DynamicCompileStaticFlag(true)  // 动态编译静态化
       .DynamicFormatFlag(false)                 // 不需要动态格式
       .DynamicRankSupportFlag(true)             // 支持动态 rank
       .DynamicShapeSupportFlag(true)            // 支持动态 shape
       .NeedCheckSupportFlag(false)
       .PrecisionReduceFlag(true);               // 允许精度降低
   this->AICore().AddConfig("ascend950", aicoreConfig);
   ```

4. **输入 AutoContiguous**：Input("x") 设置了 `.AutoContiguous()`，框架会自动将非连续 tensor 转为连续。

## 二、Shape 推导 (op_host/dynamic_mx_quant_infershape.cpp)

### InferShape 逻辑

```
y.shape = x.shape  （完全一致）
mxscale.shape:
  - rank = rank(x) + 1
  - shape[axis] = ceil(ceil(x.shape[axis] / blocksize) / 2)  // 偶数对齐
  - shape[-1] = 2  // interleave 维度
  - 其他维度与 x 一致
```

### InferDataType 逻辑

- y 的 dtype 由属性 `dst_type` 决定：35→E5M2, 36→E4M3FN, 40→E2M1, 41→E1M2
- mxscale 的 dtype 固定为 FLOAT8_E8M0

### 关键注意点

- 支持 UnknownRank 场景（动态 rank），此时输出也设为 UnknownRank
- axis 支持负数索引，需要转换：`dim = axis >= 0 ? axis : axis + rank`

## 三、Tiling 主流程 (op_host/arch35/dynamic_mx_quant_tiling_arch35.cpp)

### 入口函数 Tiling4DynamicMxQuant

```
Tiling4DynamicMxQuant
  ├── CheckDtype()          // 校验输入输出数据类型
  ├── GetAttr()             // 获取并校验属性
  ├── CheckShape()          // 校验 shape 约束
  ├── 获取平台信息（核数、UB 大小、VReg 大小）
  ├── BaseCalc()            // 合轴、基础参数计算
  ├── 路径选择
  │   ├── IsOptForNotLastQuantAxis → DynamicMxQuantOptimzieTiling
  │   ├── IsTailAxisAndBlockSize32 → DynamicMxQuantTailAxisTiling
  │   └── 通用路径 → DoTiling + SetTilingData
  └── 设置 workspace、blockDim、tilingKey
```

### 合轴策略 (BaseCalc)

将多维 shape 按量化轴分为三段：
```
[dim0, dim1, ..., axis-1] × [axis] × [axis+1, ..., dimN-1]
       preAxisSize         quantAxisSize    postAxisSize
```

合轴后等价于三维处理：`[preAxisSize, quantAxisSize, postAxisSize]`

### 路径选择条件

1. **非尾轴优化路径** (`IsOptForNotLastQuantAxis`):
   - 非尾轴场景
   - 小尾：postAxisSize <= 128 时需要 blockSize=32 且 postAxisSize >= 64
   - UB 能放下至少 1 个 Group（2 个 block）

2. **尾轴 BlockSize=32 路径** (`IsTailAxisAndBlockSize32`):
   - isTailAxis == true
   - blockSize == 32（原始或因 dimSize < blockSize 退化为 32）

3. **通用路径**:
   - 不满足上述两个条件的所有场景

### UB 切分策略 (SpliteUB)

```
maxUbAvailable = (ubSize - 2KB) / 2(DB) / 2(inputBytes) / 3(buffers) / blockSize

非尾轴先切 postAxisSize:
  if postAxisSize > maxUbAvailable:
    ubFactor = 偶数对齐(maxUbAvailable)
    ubDim = 2 (切后轴)
  else:
    ubFactor = postAxisSize
    ubDim = 0 (切前轴)
    继续切 preAxisSize

尾轴只切 preAxisSize
```

### 多核切分

切分目标是 `spliteCoreData`（总循环数），当数据量不足以利用所有核时，会减小 UB 切分粒度以增加并行度。

## 四、Kernel 入口 (op_kernel/dynamic_mx_quant.cpp)

### 分发架构

kernel 入口函数 `dynamic_mx_quant` 通过 `TILING_KEY_IS` 宏选择执行路径，共三大类：

1. **通用路径** (tilingKey 100-121):
   - `RunMainQuantPath<TX, TY, isTailAxis, needPost>`: 尾轴/非尾轴大尾
   - `RunSmallTailQuantPath<TX, TY, needPost>`: 非尾轴小尾

2. **非尾轴优化路径** (tilingKey 1xxxx/2xxxx):
   - 小尾：`DynamicMxQuantNotTailAxisOptimizeHighPerf` — 按 roundMode + calcMode 编译期实例化
   - 大尾：`DynamicMxQuantHP2000` — 同样按 roundMode + calcMode 实例化

3. **尾轴 BlockSize=32 路径** (tilingKey 10/11/12):
   - `RunTailAxisBlock32Path<TX, TY, scaleAlg>`: 按 scaleAlg 选择 0/1/2

### dtype 决策在编译期

输入输出 dtype 不再编码进 tilingKey，而是由 binary 编译配置中的 `DTYPE_X` / `DTYPE_Y` 宏在编译期决定。host 只负责选择算法路径。

### Overflow 控制

在 DAV_3510 架构上，kernel 入口保存并恢复浮点溢出模式控制寄存器：
```cpp
int64_t oriOverflowMode = AscendC::GetCtrlSpr<60, 60>();
// ... kernel 执行 ...
AscendC::SetCtrlSpr<60, 60>(oriOverflowMode);
```

## 五、TilingData 结构 (op_kernel/arch35/dynamic_mx_quant_tilingdata.h)

### DynamicMxQuantTilingData（通用路径）

核心字段：
- `usedCoreNum` / `blockFactor` / `tailBlockFactor`: 多核切分
- `ubDim` / `uo` / `ubFactor` / `tailUbFactor`: UB 切分
- `blockSize` / `blockSizeNumInAxis` / `tailBlockSize` / `isPad`: 量化分组
- `preAxisSize` / `postAxisSize`: 合轴后的前后维度
- `roundMode` / `dstType` / `scaleAlg` / `calcMode`: 算法参数
- `dstTypeMax` / `invDstTypeMax`: V2 新增的量化范围控制

### DynamicMxQuant4OptimizeTilingData（非尾轴优化路径）

以 Group（2 个 block）为调度单位：
- `groupPerUb`: 每个 UB 能放下的 Group 数
- `totalGroupNum` / `totalTaskNum`: 总 Group 和 Task 数
- `nAlignSize` / `nAlignBlockCount`: 融合尾轴对齐参数

### DynamicMxQuantTailAxisTilingData（尾轴 BlockSize=32）

二维切分（行 × 列）：
- `rowTileNum` / `colTileNum`: 行列方向切核数
- `rowNum` / `colNum`: 合轴后行列大小
- `maxUbBlockNum`: UB 最大能放的 block 数

## 六、公共工具 (op_kernel/arch35/dynamic_mx_quant_common.h)

### 关键常量

- `NAN_CUSTOMIZATION = 0x7f81`: 自定义 NaN 值（BF16）
- `NEG_ZERO = 0x80000000`: 负零的 FP32 表示
- `FP8_E4M3_INV_MAX / FP8_E5M2_INV_MAX`: FP8 最大值的倒数，用于 scaleAlg=1

### CalcElement 模板函数

RegBase 编程模型实现的逐元素量化：
1. 输入乘以 scale 倒数
2. 对 FP4_E2M1 需要提取指数位做额外处理
3. 按 roundMode 执行截断
4. 处理负零保留
5. Cast 到目标低精度类型

## 七、V1 与 V2 接口差异

| 特性 | V1 (aclnnDynamicMxQuant) | V2 (aclnnDynamicMxQuantV2) |
|------|--------------------------|----------------------------|
| scaleAlg | 0, 1 | 0, 1, 2 |
| dstTypeMax | 无 | 新增，double 类型 |
| FP4_E2M1 + scaleAlg | 仅支持 0 | 支持 0 和 2 |
| 场景 3 | 不支持 | 支持（scaleAlg=2, FP4_E2M1 专用） |

V2 新增的 scaleAlg=2 在 dstTypeMax 不同取值时有两个子路径：
- dstTypeMax=0/6/7: 类似 scaleAlg=0 但 shared_exp 计算有 ceil/floor 条件分支
- 其他 dstTypeMax: 类似 scaleAlg=1 的 cuBLAS 风格，使用自定义 dstTypeMax 替代默认最大值
