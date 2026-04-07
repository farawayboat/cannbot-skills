# Verified API Whitelist — ascend910b membase

> **验证方式**: 每个 API 已通过 SDK 头文件 grep 验证（verify_whitelist.py）
> **验证日期**: 2026-04-07
> **SDK 路径**: $ASCEND_HOME_PATH/ascend-toolkit/latest/asc/include/
> **统计**: 179 confirmed / 91 not_found / 270 total

---

## §A+ 高阶计算 API

### Ceil
- **SDK 来源**: `$INCLUDE_DIR/simt_api/cpp/kernel_simt_cast_intf.h:30`
- **验证状态**: confirmed (2026-04-07)

### Floor
- **SDK 来源**: `$INCLUDE_DIR/simt_api/cpp/kernel_simt_cast_intf.h:27`
- **验证状态**: confirmed (2026-04-07)

### Round
- **SDK 来源**: `$INCLUDE_DIR/simt_api/cpp/kernel_simt_cast_intf.h:21`
- **验证状态**: confirmed (2026-04-07)

### Trunc
- **SDK 来源**: `$INCLUDE_DIR/simt_api/cpp/kernel_simt_cast_intf.h:33`
- **验证状态**: confirmed (2026-04-07)

### Sign
- **SDK 来源**: `$INCLUDE_DIR/adv_api/math/sign.h:50`
- **验证状态**: confirmed (2026-04-07)

### Sin
- **SDK 来源**: `$INCLUDE_DIR/simt_api/cpp/kernel_simt_transcendental_intf.h:79`
- **验证状态**: confirmed (2026-04-07)

### Cos
- **SDK 来源**: `$INCLUDE_DIR/simt_api/cpp/kernel_simt_transcendental_intf.h:51`
- **验证状态**: confirmed (2026-04-07)

### Tan
- **SDK 来源**: `$INCLUDE_DIR/simt_api/cpp/kernel_simt_transcendental_intf.h:23`
- **验证状态**: confirmed (2026-04-07)

### Asin
- **SDK 来源**: `$INCLUDE_DIR/simt_api/cpp/kernel_simt_transcendental_intf.h:65`
- **验证状态**: confirmed (2026-04-07)

### Acos
- **SDK 来源**: `$INCLUDE_DIR/simt_api/cpp/kernel_simt_transcendental_intf.h:68`
- **验证状态**: confirmed (2026-04-07)

### Atan
- **SDK 来源**: `$INCLUDE_DIR/simt_api/cpp/kernel_simt_transcendental_intf.h:37`
- **验证状态**: confirmed (2026-04-07)

### Sinh
- **SDK 来源**: `$INCLUDE_DIR/simt_api/cpp/kernel_simt_transcendental_intf.h:82`
- **验证状态**: confirmed (2026-04-07)

### Cosh
- **SDK 来源**: `$INCLUDE_DIR/simt_api/cpp/kernel_simt_transcendental_intf.h:54`
- **验证状态**: confirmed (2026-04-07)

### Fmod
- **SDK 来源**: `$INCLUDE_DIR/adv_api/math/fmod_tiling.h:36`
- **验证状态**: confirmed (2026-04-07)

### Frac
- **SDK 来源**: `$INCLUDE_DIR/adv_api/math/frac_tiling.h:35`
- **验证状态**: confirmed (2026-04-07)

### CumSum
- **SDK 来源**: `$INCLUDE_DIR/adv_api/math/cumsum.h:58`
- **验证状态**: confirmed (2026-04-07)

### Sigmoid
- **SDK 来源**: `$INCLUDE_DIR/adv_api/activation/sigmoid.h:13`
- **验证状态**: confirmed (2026-04-07)

### Tanh
- **SDK 来源**: `$INCLUDE_DIR/simt_api/cpp/kernel_simt_transcendental_intf.h:26`
- **验证状态**: confirmed (2026-04-07)

### Gelu
- **SDK 来源**: `$INCLUDE_DIR/adv_api/activation/gelu.h:43`
- **验证状态**: confirmed (2026-04-07)

### FasterGelu
- **SDK 来源**: `$INCLUDE_DIR/adv_api/activation/gelu.h:79`
- **验证状态**: confirmed (2026-04-07)

### Silu
- **SDK 来源**: `$INCLUDE_DIR/adv_api/activation/silu.h:43`
- **验证状态**: confirmed (2026-04-07)

### Swish
- **SDK 来源**: `$INCLUDE_DIR/adv_api/activation/swish.h:44`
- **验证状态**: confirmed (2026-04-07)

### SoftMax
- **SDK 来源**: `$INCLUDE_DIR/adv_api/activation/softmax.h:51`
- **验证状态**: confirmed (2026-04-07)

### SimpleSoftMax
- **SDK 来源**: `$INCLUDE_DIR/adv_api/activation/simplesoftmax.h:51`
- **验证状态**: confirmed (2026-04-07)

### LogSoftMax
- **SDK 来源**: `$INCLUDE_DIR/adv_api/activation/logsoftmax.h:47`
- **验证状态**: confirmed (2026-04-07)

### SoftmaxGrad
- **SDK 来源**: `$INCLUDE_DIR/adv_api/activation/softmaxgrad.h:51`
- **验证状态**: confirmed (2026-04-07)

### GeGLU
- **SDK 来源**: `$INCLUDE_DIR/adv_api/activation/geglu.h:44`
- **验证状态**: confirmed (2026-04-07)

### SwiGLU
- **SDK 来源**: `$INCLUDE_DIR/adv_api/activation/swiglu.h:46`
- **验证状态**: confirmed (2026-04-07)

### ReGlu
- **SDK 来源**: `$INCLUDE_DIR/adv_api/activation/reglu_tiling.h:25`
- **验证状态**: confirmed (2026-04-07)

### LayerNorm
- **SDK 来源**: `$INCLUDE_DIR/adv_api/normalization/deepnorm.h:13`
- **验证状态**: confirmed (2026-04-07)

### RmsNorm
- **SDK 来源**: `$INCLUDE_DIR/adv_api/normalization/rmsnorm.h:46`
- **验证状态**: confirmed (2026-04-07)

### BatchNorm
- **SDK 来源**: `$INCLUDE_DIR/adv_api/normalization/batchnorm_tiling.h:17`
- **验证状态**: confirmed (2026-04-07)

### GroupNorm
- **SDK 来源**: `$INCLUDE_DIR/adv_api/normalization/groupnorm_tiling.h:23`
- **验证状态**: confirmed (2026-04-07)

### Normalize
- **SDK 来源**: `$INCLUDE_DIR/adv_api/normalization/normalize.h:52`
- **验证状态**: confirmed (2026-04-07)

### Sum
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_reduce_intf.h:37`
- **验证状态**: confirmed (2026-04-07)

### Mean
- **SDK 来源**: `$INCLUDE_DIR/adv_api/reduce/mean.h:54`
- **验证状态**: confirmed (2026-04-07)

### ReduceMean
- **SDK 来源**: `$INCLUDE_DIR/adv_api/reduce/reduce.h:62`
- **验证状态**: confirmed (2026-04-07)

### ReduceAny
- **SDK 来源**: `$INCLUDE_DIR/adv_api/reduce/reduce.h:318`
- **验证状态**: confirmed (2026-04-07)

### ReduceAll
- **SDK 来源**: `$INCLUDE_DIR/adv_api/reduce/reduce.h:369`
- **验证状态**: confirmed (2026-04-07)

### ReduceProd
- **SDK 来源**: `$INCLUDE_DIR/adv_api/reduce/reduce.h:267`
- **验证状态**: confirmed (2026-04-07)

### Broadcast
- **SDK 来源**: `$INCLUDE_DIR/adv_api/pad/broadcast.h:43`
- **验证状态**: confirmed (2026-04-07)

### Pad
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_mm_intf.h:141`
- **验证状态**: confirmed (2026-04-07)

### UnPad
- **SDK 来源**: `$INCLUDE_DIR/adv_api/pad/pad.h:90`
- **验证状态**: confirmed (2026-04-07)

### Fill
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_common_intf.h:54`
- **验证状态**: confirmed (2026-04-07)

### TransData
- **SDK 来源**: `$INCLUDE_DIR/adv_api/transpose/transdata.h:32`
- **验证状态**: confirmed (2026-04-07)

### DropOut
- **SDK 来源**: `$INCLUDE_DIR/adv_api/filter/dropout.h:40`
- **验证状态**: confirmed (2026-04-07)

### TopK
- **SDK 来源**: `$INCLUDE_DIR/adv_api/sort/topk.h:83`
- **验证状态**: confirmed (2026-04-07)

### Sort
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_proposal_intf.h:53`
- **验证状态**: confirmed (2026-04-07)

### Matmul
- **SDK 来源**: `$INCLUDE_DIR/adv_api/matmul/bmm_tiling.h:28`
- **验证状态**: confirmed (2026-04-07)

### AscendQuant
- **SDK 来源**: `$INCLUDE_DIR/adv_api/quantization/ascend_quant.h:13`
- **验证状态**: confirmed (2026-04-07)

### AscendDequant
- **SDK 来源**: `$INCLUDE_DIR/adv_api/quantization/ascend_dequant_tiling.h:23`
- **验证状态**: confirmed (2026-04-07)

### AscendAntiQuant
- **SDK 来源**: `$INCLUDE_DIR/adv_api/quantization/ascend_antiquant.h:40`
- **验证状态**: confirmed (2026-04-07)

## §B 内存管理与同步 API

### DataCopy
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_data_copy_intf.h:38`
- **验证状态**: confirmed (2026-04-07)

### DataCopyPad
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_data_copy_intf.h:359`
- **验证状态**: confirmed (2026-04-07)

### PaddingMode
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_data_copy_intf.h:358`
- **验证状态**: confirmed (2026-04-07)

### Transpose
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_transpose_intf.h:44`
- **验证状态**: confirmed (2026-04-07)

### TRANSPOSE_ND2ND_B16
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_struct_transpose.h:54`
- **验证状态**: confirmed (2026-04-07)

### TRANSPOSE_NCHW2NHWC
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_struct_transpose.h:55`
- **验证状态**: confirmed (2026-04-07)

### TRANSPOSE_NHWC2NCHW
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_struct_transpose.h:56`
- **验证状态**: confirmed (2026-04-07)

### Gather
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_gather_intf.h:62`
- **验证状态**: confirmed (2026-04-07)

### Scatter
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_scatter_intf.h:44`
- **验证状态**: confirmed (2026-04-07)

### PipeBarrier
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_tpipe.h:262`
- **验证状态**: confirmed (2026-04-07)

### LocalMemBar
- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_membar_intf.h:30`
- **验证状态**: confirmed (2026-04-07)

### SyncAll
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_block_sync_intf.h:76`
- **验证状态**: confirmed (2026-04-07)

### SetFlag
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_block_sync_intf.h:38`
- **验证状态**: confirmed (2026-04-07)

### WaitFlag
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_block_sync_intf.h:41`
- **验证状态**: confirmed (2026-04-07)

### GetTPipePtr
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_common.h:78`
- **验证状态**: confirmed (2026-04-07)

### CrossCoreSetFlag
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_block_sync_intf.h:88`
- **验证状态**: confirmed (2026-04-07)

### CrossCoreWaitFlag
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_block_sync_intf.h:91`
- **验证状态**: confirmed (2026-04-07)

### DataCacheCleanAndInvalid
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_cache_intf.h:45`
- **验证状态**: confirmed (2026-04-07)

### GetSubBlockIdx
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_sys_var_intf.h:39`
- **验证状态**: confirmed (2026-04-07)

### GetSubBlockNum
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_sys_var_intf.h:50`
- **验证状态**: confirmed (2026-04-07)

## §C Mask 操作

### CreateMask
- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_maskreg_intf.h:34`
- **验证状态**: confirmed (2026-04-07)

### UpdateMask
- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_maskreg_intf.h:31`
- **验证状态**: confirmed (2026-04-07)

### GatherMask
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_gather_mask_intf.h:35`
- **验证状态**: confirmed (2026-04-07)

### SetMaskCount
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_common.h:169`
- **验证状态**: confirmed (2026-04-07)

### SetMaskNorm
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_common.h:174`
- **验证状态**: confirmed (2026-04-07)

### SetVectorMask
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_common.h:98`
- **验证状态**: confirmed (2026-04-07)

### ResetMask
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_common.h:117`
- **验证状态**: confirmed (2026-04-07)

## §D DAG Vec:: 白名单

### Abs
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_unary_intf.h:174`
- **验证状态**: confirmed (2026-04-07)

### Add
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_binary_intf.h:57`
- **验证状态**: confirmed (2026-04-07)

### Adds
- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_vec_binary_scalar_intf.h:30`
- **验证状态**: confirmed (2026-04-07)

### And
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_binary_intf.h:356`
- **验证状态**: confirmed (2026-04-07)

### Ands
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_binary_scalar_intf.h:568`
- **验证状态**: confirmed (2026-04-07)

### Axpy
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_ternary_scalar_intf.h:48`
- **验证状态**: confirmed (2026-04-07)

### Cast
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_scalar_intf.h:59`
- **验证状态**: confirmed (2026-04-07)

### Compare
- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_vec_cmpsel_intf.h:30`
- **验证状态**: confirmed (2026-04-07)

### Copy
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_data_copy_intf.h:172`
- **验证状态**: confirmed (2026-04-07)

### CopyIn
- **SDK 来源**: `$INCLUDE_DIR/basic_api/op_frame/elemwise_frame.h:71`
- **验证状态**: confirmed (2026-04-07)

### CopyOut
- **SDK 来源**: `$INCLUDE_DIR/basic_api/op_frame/elemwise_frame.h:73`
- **验证状态**: confirmed (2026-04-07)

### Div
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_binary_intf.h:178`
- **验证状态**: confirmed (2026-04-07)

### Divs
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_binary_scalar_intf.h:530`
- **验证状态**: confirmed (2026-04-07)

### Duplicate
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_duplicate_intf.h:47`
- **验证状态**: confirmed (2026-04-07)

### Erf
- **SDK 来源**: `$INCLUDE_DIR/simt_api/cpp/kernel_simt_transcendental_intf.h:329`
- **验证状态**: confirmed (2026-04-07)

### Exp
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_unary_intf.h:87`
- **验证状态**: confirmed (2026-04-07)

### FusedMulAdd
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_binary_intf.h:560`
- **验证状态**: confirmed (2026-04-07)

### LeakyRelu
- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_vec_binary_scalar_intf.h:48`
- **验证状态**: confirmed (2026-04-07)

### Log
- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_vec_unary_intf.h:49`
- **验证状态**: confirmed (2026-04-07)

### Max
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_binary_intf.h:276`
- **验证状态**: confirmed (2026-04-07)

### Maxs
- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_vec_binary_scalar_intf.h:36`
- **验证状态**: confirmed (2026-04-07)

### Min
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_binary_intf.h:316`
- **验证状态**: confirmed (2026-04-07)

### Mins
- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_vec_binary_scalar_intf.h:39`
- **验证状态**: confirmed (2026-04-07)

### Mul
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_binary_intf.h:137`
- **验证状态**: confirmed (2026-04-07)

### Muls
- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_vec_binary_scalar_intf.h:33`
- **验证状态**: confirmed (2026-04-07)

### Not
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_unary_intf.h:350`
- **验证状态**: confirmed (2026-04-07)

### Or
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_binary_intf.h:396`
- **验证状态**: confirmed (2026-04-07)

### Ors
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_binary_scalar_intf.h:606`
- **验证状态**: confirmed (2026-04-07)

### Power
- **SDK 来源**: `$INCLUDE_DIR/adv_api/math/power.h:13`
- **验证状态**: confirmed (2026-04-07)

### Reciprocal
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_unary_intf.h:217`
- **验证状态**: confirmed (2026-04-07)

### Relu
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_binary_intf.h:454`
- **验证状态**: confirmed (2026-04-07)

### Select
- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_maskreg_intf.h:57`
- **验证状态**: confirmed (2026-04-07)

### Sqrt
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_unary_intf.h:307`
- **验证状态**: confirmed (2026-04-07)

### Sub
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_binary_intf.h:97`
- **验证状态**: confirmed (2026-04-07)

### Subs
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_binary_scalar_intf.h:492`
- **验证状态**: confirmed (2026-04-07)

### Truncate
- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_vec_vconv_intf.h:36`
- **验证状态**: confirmed (2026-04-07)

## §E 枚举与类型常量

### CMPMODE
- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_vec_cmpsel_intf.h:29`
- **验证状态**: confirmed (2026-04-07)

### CAST_NONE
- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_vec_vconv_intf.h:34`
- **验证状态**: confirmed (2026-04-07)

### CAST_RINT
- **SDK 来源**: `$INCLUDE_DIR/adv_api/quantization/ascend_quant_utils.h:50`
- **验证状态**: confirmed (2026-04-07)

### NO_SAT
- **SDK 来源**: `$INCLUDE_DIR/simt_api/cpp/kernel_simt_cast_intf.h:17`
- **验证状态**: confirmed (2026-04-07)

### SAT
- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_utils.h:145`
- **验证状态**: confirmed (2026-04-07)

### UNKNOWN
- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_utils.h:135`
- **验证状态**: confirmed (2026-04-07)

### MTE2_V
- **SDK 来源**: `$INCLUDE_DIR/adv_api/matmul/matmul_client.h:1504`
- **验证状态**: confirmed (2026-04-07)

### V_MTE3
- **SDK 来源**: `$INCLUDE_DIR/adv_api/matmul/matmul_client.h:1726`
- **验证状态**: confirmed (2026-04-07)

### MTE2_MTE3
- **SDK 来源**: `$INCLUDE_DIR/adv_api/matmul/matmul_client.h:2113`
- **验证状态**: confirmed (2026-04-07)

### VECCALC
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_tpipe.h:287`
- **验证状态**: confirmed (2026-04-07)

### GM
- **SDK 来源**: `$INCLUDE_DIR/basic_api/core_mng/roc/kernel_operator_cube_group_intf.h:135`
- **验证状态**: confirmed (2026-04-07)

### A1
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_tpipe.h:158`
- **验证状态**: confirmed (2026-04-07)

### A2
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_struct_transpose.h:34`
- **验证状态**: confirmed (2026-04-07)

### B1
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_tpipe.h:287`
- **验证状态**: confirmed (2026-04-07)

### B2
- **SDK 来源**: `$INCLUDE_DIR/adv_api/matmul/matmul_config.h:186`
- **验证状态**: confirmed (2026-04-07)

### CO1
- **SDK 来源**: `$INCLUDE_DIR/adv_api/conv_backprop/conv3d_bp_input_tiling_base.h:34`
- **验证状态**: confirmed (2026-04-07)

### CO2
- **SDK 来源**: `$INCLUDE_DIR/adv_api/matmul/matmul_tiling_base.h:108`
- **验证状态**: confirmed (2026-04-07)

### UB
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_tpipe.h:261`
- **验证状态**: confirmed (2026-04-07)

### L1
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_tpipe.h:286`
- **验证状态**: confirmed (2026-04-07)

### VEC_STORE
- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_utils.h:256`
- **验证状态**: confirmed (2026-04-07)

### VEC_LOAD
- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_utils.h:257`
- **验证状态**: confirmed (2026-04-07)

### COUNTER
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_common.h:101`
- **验证状态**: confirmed (2026-04-07)

### NORMAL
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_common.h:97`
- **验证状态**: confirmed (2026-04-07)

### Normal
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_data_copy_intf.h:358`
- **验证状态**: confirmed (2026-04-07)

## §F Tiling 与 Kernel 基础设施

### BEGIN_TILING_DATA_DEF
- **SDK 来源**: `$INCLUDE_DIR/adv_api/conv_backprop/conv3d_bp_input_tilingdata.h:22`
- **验证状态**: confirmed (2026-04-07)

### END_TILING_DATA_DEF
- **SDK 来源**: `$INCLUDE_DIR/adv_api/conv_backprop/conv3d_bp_input_tilingdata.h:89`
- **验证状态**: confirmed (2026-04-07)

### TILING_DATA_FIELD_DEF
- **SDK 来源**: `$INCLUDE_DIR/adv_api/conv_backprop/conv3d_bp_input_tilingdata.h:23`
- **验证状态**: confirmed (2026-04-07)

### TILING_DATA_FIELD_DEF_ARR
- **SDK 来源**: `$INCLUDE_DIR/adv_api/hccl/hccl_tilingdata.h:30`
- **验证状态**: confirmed (2026-04-07)

### TILING_DATA_FIELD_DEF_STRUCT
- **SDK 来源**: `$INCLUDE_DIR/adv_api/conv_backprop/conv3d_bp_input_tilingdata.h:94`
- **验证状态**: confirmed (2026-04-07)

### REGISTER_TILING_DATA_CLASS
- **SDK 来源**: `$INCLUDE_DIR/adv_api/conv_backprop/conv3d_bp_input_tilingdata.h:91`
- **验证状态**: confirmed (2026-04-07)

### GetBlockIdx
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_sys_var_intf.h:37`
- **验证状态**: confirmed (2026-04-07)

### GetBlockNum
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_sys_var_intf.h:35`
- **验证状态**: confirmed (2026-04-07)

### CeilAlign
- **SDK 来源**: `$INCLUDE_DIR/adv_api/matmul/matmul_client.h:1530`
- **验证状态**: confirmed (2026-04-07)

### UintDiv
- **SDK 来源**: `$INCLUDE_DIR/simt_api/cpp/kernel_simt_math_intf.h:19`
- **验证状态**: confirmed (2026-04-07)

### GetThreadNum
- **SDK 来源**: `$INCLUDE_DIR/simt_api/cpp/kernel_simt_common_intf.h:31`
- **验证状态**: confirmed (2026-04-07)

### GetThreadIdx
- **SDK 来源**: `$INCLUDE_DIR/simt_api/cpp/kernel_simt_common_intf.h:34`
- **验证状态**: confirmed (2026-04-07)

### ReinterpretCast
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_tensor.h:148`
- **验证状态**: confirmed (2026-04-07)

### GetPhyAddr
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_common.h:203`
- **验证状态**: confirmed (2026-04-07)

### AllocTensor
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_tpipe.h:53`
- **验证状态**: confirmed (2026-04-07)

### FreeTensor
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_tpipe.h:59`
- **验证状态**: confirmed (2026-04-07)

### InitBuffer
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_tpipe.h:229`
- **验证状态**: confirmed (2026-04-07)

### SetGlobalBuffer
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_tensor.h:241`
- **验证状态**: confirmed (2026-04-07)

### GetValue
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_tensor.h:159`
- **验证状态**: confirmed (2026-04-07)

### SetValue
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_tensor.h:149`
- **验证状态**: confirmed (2026-04-07)

### KERNEL_LOG
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_common.h:134`
- **验证状态**: confirmed (2026-04-07)

## §G Host 侧 gert API 白名单

### StorageShape
- **SDK 来源**: `$INCLUDE_DIR/utils/context/context_builder_impl.h:84`
- **验证状态**: confirmed (2026-04-07)

### Shape
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_conv2d_intf.h:45`
- **验证状态**: confirmed (2026-04-07)

### GetDim
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_list_tensor_intf.h:47`
- **验证状态**: confirmed (2026-04-07)

### GetShapeSize
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_tensor.h:116`
- **验证状态**: confirmed (2026-04-07)

## §H 不存在 API 与常见幻觉

### SELMODE
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_cmpsel_intf.h:187`
- **验证状态**: confirmed (2026-04-07)

### RegTensor
- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_struct_intf.h:50`
- **验证状态**: confirmed (2026-04-07)

### MaskReg
- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_datacopy_intf.h:51`
- **验证状态**: confirmed (2026-04-07)

### CastTrait
- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_vec_vconv_intf.h:29`
- **验证状态**: confirmed (2026-04-07)

### SetCtrlSpr
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_common_intf.h:73`
- **验证状态**: confirmed (2026-04-07)

### GetCtrlSpr
- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_common_intf.h:76`
- **验证状态**: confirmed (2026-04-07)

### LoadDist
- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_datacopy_intf.h:30`
- **验证状态**: confirmed (2026-04-07)

### StoreDist
- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_datacopy_intf.h:50`
- **验证状态**: confirmed (2026-04-07)

### MaskPattern
- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_maskreg_intf.h:33`
- **验证状态**: confirmed (2026-04-07)

### ALL
- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_maskreg_intf.h:33`
- **验证状态**: confirmed (2026-04-07)

### VL1
- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_utils.h:187`
- **验证状态**: confirmed (2026-04-07)

### ALLF
- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_utils.h:200`
- **验证状态**: confirmed (2026-04-07)

### HighLowPart
- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_vec_duplicate_intf.h:35`
- **验证状态**: confirmed (2026-04-07)

### LOWEST
- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_vec_duplicate_intf.h:35`
- **验证状态**: confirmed (2026-04-07)

### HIGHEST
- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_utils.h:177`
- **验证状态**: confirmed (2026-04-07)
