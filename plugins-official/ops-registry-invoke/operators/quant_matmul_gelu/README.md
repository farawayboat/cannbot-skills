# QuantMatmulGelu 自定义算子（registry-invoke）

int8 量化 Matmul + perchannel/pertoken 反量化 + GELU 融合算子，基于 Blaze/tensor_api，
MIX 架构（AIC 做 matmul，AIV 做反量化与 GELU），仅支持 **Ascend950 (DAV_3510)**。

## 数学定义

```
out = gelu_tanh( (x1 @ x2^T) * scale[n] * pertoken_scale[m] + bias[n] )

gelu_tanh(v) = 0.5 * v * (1 + tanh( sqrt(2/pi) * (v + 0.044715 * v^3) ))
```

其中 `x1 @ x2^T` 为 int8×int8 的 int32 累加结果；bias 为 perchannel（按 N）偏置，在 gelu 之前相加。

## 输入/输出规格

| 张量            | 形状      | dtype     | 说明                          |
|-----------------|-----------|-----------|-------------------------------|
| x1              | (M, K)    | int8      | 左矩阵，不转置                |
| x2              | (N, K)    | int8      | 右矩阵，转置语义 (x1 @ x2^T)  |
| scale           | (N,)      | float32   | perchannel 反量化因子（按 N） |
| pertoken_scale  | (M,)      | float32   | pertoken 反量化因子（按 M）   |
| bias            | (N,)      | bfloat16  | perchannel 偏置（按 N）       |
| y (out)         | (M, N)    | bfloat16  | 输出                          |

约束：2D GEMM（无 batch）；`x1.K == x2.K`；`M, N, K >= 16`。

> bias 的 aclnn 外部接口为 bfloat16；registry 框架会把自定义 AiCore 算子的 bf16 输入自动 cast 为 float，
> 故 kernel/op 侧按 float 注册，aclnn L2 层显式 `l0op::Cast(bias, float)` 后下发，epilogue 以 float 读取。

## 目录结构

```
quant_matmul_gelu/
├── op_api/                         # ACLNN L2/L0 接口
│   ├── aclnn_quant_matmul_gelu.{h,cpp}   # L2: 参数检查、Contiguous、ViewCopy
│   └── quant_matmul_gelu.{h,cpp}         # L0: InferShape、Kernel 调度
├── op_graph/quant_matmul_gelu_proto.h    # IR 原型
├── op_host/
│   ├── quant_matmul_gelu_def.cpp         # OpDef（输入输出/dtype/SOC）
│   ├── quant_matmul_gelu_infershape.cpp  # InferShape + InferDataType
│   └── arch35/quant_matmul_gelu_tiling.{cpp,h}  # SWAT Tiling（int8 预算）
├── op_kernel/
│   ├── quant_matmul_gelu_arch35.cpp      # MIX Kernel 入口
│   ├── custom_compile_options.ini
│   └── arch35/
│       ├── quant_matmul_gelu_tiling_data.h / _tiling_key.h / .h
│       └── include/                      # Blaze block/kernel/tiling 模板
│           └── epilogue/scale_gelu_epilogue_regbase.h  # AIV: scale/pertoken/gelu (RegBase)
├── examples/                       # 随机输入 aclnn 调用 + CPU golden 比对
│   ├── test_aclnn_quant_matmul_gelu.cpp
│   ├── CMakeLists.txt
│   └── run.sh
├── third_party/tensor_api/         # Blaze tensor_api 头文件
├── build.sh
└── CMakeLists.txt
```

## 关键设计

- **MIX 算子**：`MatmulKernelFused<ProblemShape, BlockMmad, BlockScheduler, ScaleGeluEpilogueRegBase>`。
  AIC 通过 `BlockMmad` 完成 int8×int8→int32 matmul，结果经 `CopyL0C2UB` 落到 UB；
  AIV 上 `ScaleGeluEpilogueRegBase`（RegBase VF）读取 int32，乘 scale/pertoken 后做 GELU，
  cast 为 bf16 写回 GM。AIC/AIV 通过 `CrossCoreSetFlag/WaitFlag` 同步。
- **LayoutB = DNExtLayoutPtn**：x2 以 (N,K) 行主序传入，恰为 (K,N) 列主序，直接匹配 DNExt，
  MMAD 天然得到 `C = x1 @ x2^T`，aclnn 层**无需**对 x2 做转置。
- **int8 预算**：`matmul_tiling_constant.h` 中 `DATA_SIZE_FP16 = 1`，L1/L0 切分按 int8 计算。
- registry-invoke (opbuild) 不使用 `__mix__/__cube__` 属性；MIX 由 kernel 内部
  `if ASCEND_IS_AIC / ASCEND_IS_AIV` 分支天然形成（不做 AIV early-return）。
- `cust_opapi.so` 显式链接 `libopapi.so`（`l0op::Contiguous/ViewCopy` 所在库），
  否则安装校验阶段 dlopen 会报 undefined symbol。
- **大 shape（每核多 tile）CV 同步修复**：AIV epilogue 在向 AIC 发送“UB 已消费完”
  的 `CrossCoreSetFlag<PIPE_MTE3>` 之前，必须先 `PipeBarrier<PIPE_ALL>()` 排空所有 AIV 流水。
  否则当一个核处理多个 tile 时（输出 tile 数 ≫ 核数），AIV 对 `cLocal_`(int32 matmul 结果)
  的 PIPE_V 读取尚未完成，AIC 下一个 tile 的 `CopyL0C2UB` 就会覆盖该单缓冲 UB → WAR 竞争 →
  非确定性错乱（单轮/每核单 tile 不触发）。见 `epilogue/scale_gelu_epilogue_regbase.h`。

## 构建与安装

```bash
source /home/y00949561/Ascend/cann/set_env.sh
bash build.sh --soc=ascend950 -j8
./build/custom_opp_ubuntu_x86_64.run        # 安装到 $ASCEND_HOME_PATH/opp/vendors/quant_matmul_gelu_custom
```

## 验证（随机输入 aclnn 调用）

需要 NPU（Ascend950）。脚本随机生成 int8/float32 输入，CPU 计算 golden 并与 aclnn 输出比对
（rtol=atol=3e-2）。

```bash
cd examples
bash run.sh [M K N]      # 默认 256 256 256
```

已验证形状（均 PASS，failCount=0，结果确定性 diff=0）：
`256³`、`512³`、`1024³`、`1280³`、`1536³`、`2048³`、`2048×256×2048`、`1536×1536×256`、
`3072×512×1024`、`512×256×128`、`80×96×64` 等（含“每核多 tile”的大 shape）。

> 已知独立问题（与精度无关）：`1792³` 触发 device 端 `L0B exceeds maximum range` 异常崩溃，
> 属于该特定 shape 的 tiling/L0 缓冲边界问题，非 CV 同步精度问题，待单独修复。

## ACLNN 接口

```c
aclnnStatus aclnnQuantMatmulGeluGetWorkspaceSize(
    const aclTensor *x1, const aclTensor *x2,
    const aclTensor *scale, const aclTensor *pertokenScale, const aclTensor *bias,
    const aclTensor *out, uint64_t *workspaceSize, aclOpExecutor **executor);

aclnnStatus aclnnQuantMatmulGelu(
    void *workspace, uint64_t workspaceSize, aclOpExecutor *executor, aclrtStream stream);
```
