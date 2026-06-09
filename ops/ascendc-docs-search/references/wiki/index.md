# Wiki Index — CANN 生态知识库

> 按知识类别分类的 Wiki 页面目录。每页一行摘要。由 wiki-ingest 自动维护。

## ascendc

### index/ — 导航索引页
<!-- entries added by wiki-ingest -->

### guide/ — AscendC 开发者指南

#### practice/ — 实操教程
- [[wiki/static/ascendc/guide/practice/quick_start_overview.md]] — AscendC 快速入门：环境搭建、编译安装与项目结构概述 _(摄入于 2026-06-02)_
- [[wiki/static/ascendc/guide/practice/hello_world_kernel_call.md]] — AscendC HelloWorld核函数直调入门：<<<>>>调用符、NPU端编译运行、npu-arch选项 _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/practice/vector_add_end_to_end.md]] — AscendC Add算子端到端实战：7种实现方式对比(SIMD/RegBase/SIMT/C_API同步/异步/精细异步/RegBase+mask) _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/practice/matmul_programming.md]] — AscendC Matmul算子编程实战：入门核函数直调、TCubeTiling配置、40+变体概览 _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/practice/fusion_operator_practice.md]] — AscendC 融合算子实战：MatmulLeakyReLU/SIMT Gather+SIMD Adds/QuantGroupMatmul _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/practice/double_buffer_tiling_practice.md]] — AscendC 双缓冲流水线与Tiling策略实战：DoubleBuffer/L2CacheBypass/17参数Tiling/模板编程 _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/practice/simt_programming_practice.md]] — AscendC SIMT编程实战：Add/Gather(简化+泛化)/线程模型/CPU调试/msProf _(摄入于 2026-06-03)_

#### concepts/ — 核心概念
- [[wiki/static/ascendc/guide/concepts/basic_data_structures.md]] — AscendC 基础数据结构：LocalTensor、GlobalTensor、TPosition、Coordinate、Layout、TensorTrait _(摄入于 2026-06-02)_
- [[wiki/static/ascendc/guide/concepts/hardware_and_programming_model.md]] — AscendC 硬件架构与编程模型：指令体系、流水线、LocalTensor vs 指针式两种编程模型 _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/concepts/tiling_and_dataflow.md]] — AscendC Tiling策略与数据流模式：双层接口、三种数据流模式、mask/stride规则、临时空间推导 _(摄入于 2026-06-03)_

#### api/ — API 参考
- [[wiki/static/ascendc/guide/api/data_copy.md]] — AscendC 数据搬运API：DataCopy（8种搬运功能）与Copy（Local内部搬运） _(摄入于 2026-06-02)_
- [[wiki/static/ascendc/guide/api/scalar_compute.md]] — AscendC 标量计算API：位操作、前导零、类型转换等标量运算 _(摄入于 2026-06-02)_
- [[wiki/static/ascendc/guide/api/vector_arithmetic_binary.md]] — AscendC 矢量二元算术运算API：Add/Sub/Mul/Div逐元素运算 _(摄入于 2026-06-02)_
- [[wiki/static/ascendc/guide/api/vector_arithmetic_scalar.md]] — AscendC 矢量标量算术运算API：Adds/Muls/Subs/Divs/Axpy _(摄入于 2026-06-02)_
- [[wiki/static/ascendc/guide/api/vector_arithmetic_unary.md]] — AscendC 矢量一元算术运算API：Exp/Ln/Abs/Reciprocal/Sqrt/Rsqrt/Relu/LeakyRelu _(摄入于 2026-06-02)_
- [[wiki/static/ascendc/guide/api/vector_compare_select.md]] — AscendC 矢量比较与选择API：Compare/Compares/Max/Min/Maxs/Mins/Select/GatherMask _(摄入于 2026-06-02)_
- [[wiki/static/ascendc/guide/api/vector_logic_bitwise.md]] — AscendC 矢量逻辑与位运算API：Not/And/Or/ShiftLeft/ShiftRight/Ands/Ors _(摄入于 2026-06-02)_
- [[wiki/static/ascendc/guide/api/vector_cast.md]] — AscendC 矢量精度转换API：Cast（8种RoundMode）与ReinterpretCast _(摄入于 2026-06-02)_
- [[wiki/static/ascendc/guide/api/vector_fusion.md]] — AscendC 矢量融合运算API：AddRelu/SubRelu/MulCast/FusedMulAdd/MulAddDst/AddDeqRelu/CastDequant _(摄入于 2026-06-02)_
- [[wiki/static/ascendc/guide/api/vector_reduce.md]] — AscendC 基础API归约运算：ReduceMax/Min/Sum + WholeReduce + BlockReduce + PairReduce + RepeatReduce _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/api/vector_data_transform.md]] — AscendC 基础API数据变换与收集：Transpose/TransDataTo5HD/Gather _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/api/vector_data_fill.md]] — AscendC 基础API数据填充：Duplicate/Brcb/CreateVecIndex _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/api/vector_mask_control.md]] — AscendC 基础API掩码控制与量化设置：SetMaskCount/Norm/SetVectorMask/ResetMask/SetDeqScale _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/api/basic_api_supplement.md]] — AscendC 基础API补充：同步流水/CPU调试/GM内存/UB查询 _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/api/resource_memory.md]] — AscendC 资源管理API（内存与缓冲区）：TPipe/TBuf/SpmBuffer/Workspace/AllocTensor _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/api/resource_queue.md]] — AscendC 资源管理API（队列与管道）：TQue/TQueBind/TQueSync _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/api/sync_control.md]] — AscendC 同步控制API：IBSet/IBWait/SyncAll/PipeBarrier/TQueSync _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/api/cache_sysvar.md]] — AscendC 缓存处理与系统变量API：DataCache/SpmBuffer/GetBlockIdx/GetBlockNum _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/api/atomic_debug.md]] — AscendC 原子操作与调试接口：SetAtomicAdd/AtomicAdd/DumpTensor/printf/assert _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/api/util_tiling.md]] — AscendC 工具函数与Tiling接口：Async/NumericLimits/GetTaskRatio/GET_TILING_DATA _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/api/isasi_cube.md]] — AscendC ISASI底层指令与Cube分组管理：Mmad/Fixpipe/CubeResGroupHandle _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/api/high_math_trig_exp.md]] — AscendC 高阶数学API：三角函数+指数对数 _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/api/high_math_round.md]] — AscendC 高阶数学API：取整判断+辅助 _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/api/high_logic_bitwise.md]] — AscendC 高阶逻辑位运算API：LogicalXxx/BitwiseXxx/Where _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/api/high_misc.md]] — AscendC 高阶累积融合API：CumSum/Fma/Erf/Xor等 _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/api/high_quantize.md]] — AscendC 量化运算API：Quantize/Dequantize/AntiQuantize _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/api/high_norm.md]] — AscendC 归一化API：BatchNorm/LayerNorm/RmsNorm/Welford _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/api/high_softmax.md]] — AscendC Softmax系列API：SoftMax/Flash/Grad _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/api/high_activation.md]] — AscendC 激活函数API：Gelu/Sigmoid/Silu/GLU变体 _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/api/high_reduce.md]] — AscendC 归约运算API：ReduceSum/Max/Min/Mean/Prod _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/api/high_sort_filter.md]] — AscendC 排序与过滤API：TopK/Sort/Select/DropOut/Clamp _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/api/high_transform.md]] — AscendC 张量变换API：Transpose/Broadcast/Pad/Arange _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/api/high_compute.md]] — AscendC 矩阵/通信/卷积/随机API：Matmul/HCCL/Conv3D/PhiloxRandom _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/api/simt_core.md]] — AscendC SIMT核函数定义与同步 _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/api/simt_math.md]] — AscendC SIMT数学函数：三角/指数/对数/平方根/幂 _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/api/simt_special.md]] — AscendC SIMT特殊函数+精度+比较 _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/api/simt_atomic_warp.md]] — AscendC SIMT原子操作+Warp函数 _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/api/simt_type_cache.md]] — AscendC SIMT类型转换+向量构造+Cache _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/api/utils_traits.md]] — AscendC Utils类型traits _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/api/utils_util.md]] — AscendC Utils实用工具+平台信息 _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/api/utils_tiling.md]] — AscendC Utils Tiling调测+模板 _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/api/utils_rtc_log_debug.md]] — AscendC Utils RTC+Log+调测 _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/api/c_api_overview.md]] — AscendC C API概览与数据类型 _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/api/c_api_reg_load_store.md]] — AscendC C API寄存器加载/存储 _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/api/c_api_reg_vector_arith_cmp_logic.md]] — AscendC C API reg_vector算术/比较/逻辑 _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/api/c_api_reg_vector_cast_reduce_special.md]] — AscendC C API reg_vector转换/归约/特殊 _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/api/c_api_scalar_cube_datamove.md]] — AscendC C API标量/Cube/数据搬运 _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/api/c_api_infra.md]] — AscendC C API基础设施 _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/api/c_api_vector_compute_arith_fused_cmp_logic.md]] — AscendC C API UB层矢量算术/融合/比较/逻辑 _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/api/c_api_vector_compute_cast_reduce_manip.md]] — AscendC C API UB层类型转换/规约/数据操作 _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/api/c_api_vector_compute_mask_sort_dequant_format.md]] — AscendC C API UB层Mask控制/排序/反量化/格式转换 _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/api/tensor_api.md]] — AscendC Tensor API _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/api/supplements.md]] — AscendC 补充：贡献指南+归约掩码+总结 _(摄入于 2026-06-03)_

#### engineering/ — 工程化
- [[wiki/static/ascendc/guide/engineering/project_structure.md]] — AscendC 自定义算子工程结构：三类API目录规划、三层架构、文件命名规范 _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/engineering/api_development_workflow.md]] — AscendC API开发流程与Axpy实战：三类API开发对比、Axpy端到端开发过程 _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/engineering/testing_and_code_style.md]] — AscendC 测试验证与代码规范：gTest/MockCPP、UT编码、命名规范、错误处理 _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/engineering/operator_compilation_invocation.md]] — AscendC 算子编译打包与调用实战：custom_op/aclnn/aclop三种调用方式 _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/engineering/framework_integration.md]] — AscendC 框架适配实操：PyTorch(pybind/torch.library)/TensorFlow/ONNX _(摄入于 2026-06-03)_

#### toolchain/ — 工具链
- [[wiki/static/ascendc/guide/toolchain/debug_and_profiling.md]] — AscendC 调试与性能分析工具参考：msProf/msSanitizer/孪生调试、外部技术文章索引 _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/guide/toolchain/debug_tools_practice.md]] — AscendC 调测工具实操：printf/assert/DumpTensor/clock/msProf/msSanitizer/UB查询 _(摄入于 2026-06-03)_

### operators/ — 算子百科全书
- [[wiki/static/ascendc/operators/nn/operator_catalog.md]] — AscendC 算子分类总览：13类功能域分类、Transformer/CV组合算子 _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/operators/nn/nn_core_operators.md]] — AscendC 神经网络核心算子详解：激活/归一化/Matmul/量化的算法原理与应用场景 _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/operators/math/math_operator_examples.md]] — AscendC 数学运算算子示例集：Abs/Ceil/Cast/Compare/Exp/Floor/Log/Pow/Sqrt/Truncate/Reduce _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/operators/transformer/attention_and_grouped_matmul.md]] — AscendC Transformer核心算子：SoftMax Flash V2/V3与QuantGroupMatmul _(摄入于 2026-06-03)_

### patterns/ — 计算模式
- [[wiki/static/ascendc/patterns/computing_patterns.md]] — AscendC 计算模式：双层接口/数据流/临时空间/算子组合/三层架构/流水线优化 _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/patterns/optimization_patterns.md]] — AscendC 性能优化模式：DoubleBuffer/L2CacheBypass/BankConflict/DataCopy优化 _(摄入于 2026-06-03)_
- [[wiki/static/ascendc/patterns/compatibility_migration.md]] — AscendC 架构兼容迁移910B→950：L1→GM/L0初始化/int4b_t/Scatter替代 _(摄入于 2026-06-03)_

### sources/ — 原始材料摄入摘要
- [[wiki/static/ascendc/sources/ascendc_ingestion_summary.md]] — AscendC 源资料摄入摘要：2097文件源资料全貌、57页面Wiki覆盖、未覆盖内容说明 _(摄入于 2026-06-03)_

## model

### models/ — 模型架构档案
- [[wiki/static/model/models/r1_decode_optimization.md]] — DeepSeek-R1 Decode 优化：MLA低秩压缩/mla_prolog_v2/FIA/MoE EP _(摄入于 2026-06-03)_
- [[wiki/static/model/models/v32_exp_inference.md]] — DeepSeek-V3.2-Exp 推理：DSA/LI/SFA/CP+EP/W8A8C16 _(摄入于 2026-06-03)_
- [[wiki/static/model/models/v4_inference.md]] — DeepSeek-V4 推理：PD分离/EP/SAS/Compressor/FP8-MXFP4 _(摄入于 2026-06-03)_
- [[wiki/static/model/models/qwen_dense_optimization.md]] — Qwen Dense 优化：merged_qkv/gate_up_proj/add_rms_norm/TP _(摄入于 2026-06-03)_
- [[wiki/static/model/models/qwen3_moe_optimization.md]] — Qwen3-MoE 优化：swiglu/GMM/gating_top_k/DeepEP _(摄入于 2026-06-03)_
- [[wiki/static/model/models/qwen3_next_optimization.md]] — Qwen3-Next 优化：GatedDeltaNet/CP+TP/W8A8C8/MTP _(摄入于 2026-06-03)_
- [[wiki/static/model/models/kimi_k2_inference.md]] — Kimi-K2-Thinking 推理：W4A16/Flash Decode MLA/大EP/Thinking _(摄入于 2026-06-03)_
- [[wiki/static/model/models/longcat_flash_optimization.md]] — LongCat-Flash 优化：图模式/多流并行/Ulysses/Ring Attention _(摄入于 2026-06-03)_
- [[wiki/static/model/models/gpt_oss_optimization.md]] — GPT-OSS 优化：scatter_update/固定KV/rms_norm _(摄入于 2026-06-03)_
- [[wiki/static/model/models/hunyuan_video_optimization.md]] — Hunyuan-Video 优化：FIA/Ulysses/FBCache/TeaCache _(摄入于 2026-06-03)_
- [[wiki/static/model/models/hunyuan_image_optimization.md]] — Hunyuan-Image-3.0 优化：TP/EP/swiglu/mla_prolog/图编译 _(摄入于 2026-06-03)_
- [[wiki/static/model/models/wan22_i2v_optimization.md]] — Wan2.2-I2V 优化：FIA/rotary_mul/FBCache/T5 _(摄入于 2026-06-03)_
- [[wiki/static/model/models/sana_video_optimization.md]] — SANA-Video 优化：conv2d→matmul/rms_norm/FIA _(摄入于 2026-06-03)_
- [[wiki/static/model/models/hstu_optimization.md]] — HSTU 优化：hstu_paged/reshape_and_cache/KV Cache/推荐 _(摄入于 2026-06-03)_
- [[wiki/static/model/models/infer_optimization_overview.md]] — NPU 推理优化总览：cann-recipes-infer仓库全貌/模型-框架-算子体系/Skill路由 _(摄入于 2026-06-03)_
- [[wiki/static/model/models/r1_deployment_guide.md]] — DeepSeek-R1 部署：离线推理/在线PD分离/W8A8C8/W8A8C16/BF16 _(摄入于 2026-06-03)_
- [[wiki/static/model/models/v32_exp_deployment_guide.md]] — DeepSeek-V3.2-Exp 部署：BF16/W8A8C16/W8A8C8/W4A8C8多量化/8-128卡 _(摄入于 2026-06-03)_
- [[wiki/static/model/models/v4_deployment_guide.md]] — DeepSeek-V4 部署：128卡Pod/950PR/Flash+Pro/多流EPLB _(摄入于 2026-06-03)_
- [[wiki/static/model/models/v4_flash_tilelang_autofuse.md]] — DeepSeek-V4-Flash TileLang+AutoFuse：算子替换+融合编译/BF16/MoE+Attn混合切分 _(摄入于 2026-06-03)_
- [[wiki/static/model/models/qwen_dense_deployment_guide.md]] — Qwen Dense 部署：Qwen2/Qwen3 Dense统一适配/TP并行 _(摄入于 2026-06-03)_
- [[wiki/static/model/models/qwen3_moe_deployment_guide.md]] — Qwen3-MoE 部署：235B-A22B/离线+在线PD分离/EP/TP _(摄入于 2026-06-03)_
- [[wiki/static/model/models/qwen3_moe_sglang_inference.md]] — Qwen3-MoE sglang推理：PD分离/SuperKernel/EPLB/图模式 _(摄入于 2026-06-03)_
- [[wiki/static/model/models/qwen3_next_deployment_guide.md]] — Qwen3-Next 部署：SGLang/MTP1/GDN融合/W8A8C8/CP+TP _(摄入于 2026-06-03)_
- [[wiki/static/model/models/kimi_k2_deployment_guide.md]] — Kimi-K2-Thinking 部署：8-192卡大EP/W4A16/Flash Decode MLA _(摄入于 2026-06-03)_
- [[wiki/static/model/models/longcat_flash_deployment_guide.md]] — LongCat-Flash 部署：BF16/W8A8/图模式/MTP2/KVP分片 _(摄入于 2026-06-03)_
- [[wiki/static/model/models/longcat_flash_lite_inference.md]] — LongCat-Flash-Lite推理：MLA+Sparse MoE+N-gram/Paged Attention/GE图模式/EP _(摄入于 2026-06-03)_
- [[wiki/static/model/models/gpt_oss_deployment_guide.md]] — GPT-OSS 部署：120B 8卡TP/20B单卡/fixed-KV _(摄入于 2026-06-03)_
- [[wiki/static/model/models/hunyuan_video_deployment_guide.md]] — HunyuanVideo 部署：文生视频/序列并行/DiT-Cache/量化 _(摄入于 2026-06-03)_
- [[wiki/static/model/models/hunyuan_image_deployment_guide.md]] — HunyuanImage-3.0 部署：Attn TP+MoE EP+CFG并行/4卡起步 _(摄入于 2026-06-03)_
- [[wiki/static/model/models/wan22_i2v_deployment_guide.md]] — Wan2.2-I2V 部署：图生视频/Ring Attention/CFG并行/DiT-Cache _(摄入于 2026-06-03)_
- [[wiki/static/model/models/sana_video_deployment_guide.md]] — SANA-Video 部署：文生视频/单卡+DP多卡 _(摄入于 2026-06-03)_
- [[wiki/static/model/models/hstu_deployment_guide.md]] — HSTU 部署：Meta生成式推荐/单卡+多卡/Paged KV _(摄入于 2026-06-03)_
- [[wiki/static/model/models/hy3_preview_inference.md]] — Hy3-preview推理：腾讯MoE 295B/GE图模式/10.3x加速 _(摄入于 2026-06-03)_
- [[wiki/static/model/models/gemma4_a4b_inference.md]] — Gemma-4-26B-A4B推理：Google多模态MoE/EP=8/NPUGraph-Ex _(摄入于 2026-06-03)_
- [[wiki/static/model/models/glm_5_inference.md]] — GLM-5推理：智谱MoE/W8A8C16/EP/MTP/EPLB _(摄入于 2026-06-03)_
- [[wiki/static/model/models/llada2_sglang_inference.md]] — LLaDA2.x sglang推理：Diffusion LLM/joint-threshold/低置信度 _(摄入于 2026-06-03)_
- [[wiki/static/model/models/pangu_7b_inference.md]] — PanGu-7B推理：华为Dense 7B/MXFP8/A3+A5 _(摄入于 2026-06-03)_

### modules/ — 可复用模型组件
- [[wiki/static/model/modules/mtp_execution.md]] — MTP 执行机制：MTPInfo/MTPWorker/推测解码流程/模型适配 _(摄入于 2026-06-03)_
- [[wiki/static/model/modules/mm_inference_pipeline.md]] — 多模态推理管线：infer.sh/YAML/dit_cache/blockwise_sparse/torchrun _(摄入于 2026-06-03)_

### kernels/ — 融合算子定义
- [[wiki/static/model/kernels/ascendc_v32_exp_operators.md]] — AscendC 融合算子(V3.2-Exp)：LI/SFA/Tiling/Pipeline _(摄入于 2026-06-03)_
- [[wiki/static/model/kernels/pypto_v32_exp_operators.md]] — PyPTO 融合算子(V3.2-Exp)：Tensor/Tile/MPMD/DSA _(摄入于 2026-06-03)_
- [[wiki/static/model/kernels/tilelang_v32_exp_operators.md]] — TileLang 融合算子(V3.2-Exp)：LI/SFA/Bisheng _(摄入于 2026-06-03)_
- [[wiki/static/model/kernels/ascendc_v4_operators.md]] — AscendC 融合算子(V4)：SAS/Compressor/LI/AICPU _(摄入于 2026-06-03)_
- [[wiki/static/model/kernels/pypto_v4_operators.md]] — PyPTO 融合算子(V4)：hc_pre/SWA/CFA/MlaProlog/PTO-ISA _(摄入于 2026-06-03)_
- [[wiki/static/model/kernels/tilelang_v4_operators.md]] — TileLang 融合算子(V4)：SFA/MHC/流水同步/内存复用 _(摄入于 2026-06-03)_
- [[wiki/static/model/kernels/mhc_fusion_operators.md]] — mHC 融合算子(V4)：HcPre/HcPost/CV流水/A3分离 _(摄入于 2026-06-03)_
- [[wiki/static/model/kernels/qwen3_next_npu_ops_transformer_ext.md]] — Qwen3-Next NPU融合算子扩展：rmsnormgated/GDN/PyTorch Extension _(摄入于 2026-06-03)_

### parallelism/ — 并行策略
- [[wiki/static/model/parallelism/online_split_weight.md]] — 权重在线切分：ColumnParallel/RowParallel/VocabParallel/MoeGMM _(摄入于 2026-06-03)_
- [[wiki/static/model/parallelism/cann_shmem.md]] — CANN SHMEM 编程：KVoffload/DeepEP/HIXL/通算融合 _(摄入于 2026-06-03)_
- [[wiki/static/model/parallelism/r1_prefill_parallel.md]] — DeepSeek-R1 Prefill 并行：MLA DP/SP-TP-SP/Double-Routing/EPLB _(摄入于 2026-06-03)_

### framework/ — 推理框架与DSL
- [[wiki/static/model/framework/executor_framework.md]] — Executor 框架架构：offline/online 推理、调度器、ModelWorker、ExecutionEngine _(摄入于 2026-06-03)_
- [[wiki/static/model/framework/paged_kv_cache.md]] — Paged KV Cache 管理：KVCacheManager/SingleTypeKVCacheManager/BlockPool 三层架构 _(摄入于 2026-06-03)_
- [[wiki/static/model/framework/pd_disagg_inference.md]] — PD 分离推理架构：Router/Bootstrap/KVTransferManager/RDMA _(摄入于 2026-06-03)_
- [[wiki/static/model/framework/inference_config.md]] — InferenceConfig 配置体系：DataConfig/ModelConfig/ParallelConfig/SchedulerConfig _(摄入于 2026-06-03)_
- [[wiki/static/model/framework/npu_graph_mode.md]] — NPU 图模式优化：GE/npugraph_ex/torch.compile/编译缓存 _(摄入于 2026-06-03)_
- [[wiki/static/model/framework/model_yaml_config_params.md]] — 模型YAML配置参数集：Basic/Model/ExeMode/Parallel/Scheduler/Custom _(摄入于 2026-06-03)_

### modules/ — 可复用模型组件
- [[wiki/static/model/modules/mtp_execution.md]] — MTP 执行机制：MTPInfo/MTPWorker/推测解码流程/模型适配 _(摄入于 2026-06-03)_
- [[wiki/static/model/modules/mm_inference_pipeline.md]] — 多模态推理管线：infer.sh/YAML/dit_cache/blockwise_sparse/torchrun _(摄入于 2026-06-03)_

### kernels/ — 融合算子定义
- [[wiki/static/model/kernels/ascendc_v32_exp_operators.md]] — AscendC 融合算子(V3.2-Exp)：LI/SFA/Tiling/Pipeline _(摄入于 2026-06-03)_
- [[wiki/static/model/kernels/pypto_v32_exp_operators.md]] — PyPTO 融合算子(V3.2-Exp)：Tensor/Tile/MPMD/DSA _(摄入于 2026-06-03)_
- [[wiki/static/model/kernels/tilelang_v32_exp_operators.md]] — TileLang 融合算子(V3.2-Exp)：LI/SFA/Bisheng _(摄入于 2026-06-03)_
- [[wiki/static/model/kernels/ascendc_v4_operators.md]] — AscendC 融合算子(V4)：SAS/Compressor/LI/AICPU _(摄入于 2026-06-03)_
- [[wiki/static/model/kernels/pypto_v4_operators.md]] — PyPTO 融合算子(V4)：hc_pre/SWA/CFA/MlaProlog/PTO-ISA _(摄入于 2026-06-03)_
- [[wiki/static/model/kernels/tilelang_v4_operators.md]] — TileLang 融合算子(V4)：SFA/MHC/流水同步/内存复用 _(摄入于 2026-06-03)_
- [[wiki/static/model/kernels/mhc_fusion_operators.md]] — mHC 融合算子(V4)：HcPre/HcPost/CV流水/A3分离 _(摄入于 2026-06-03)_

### parallelism/ — 并行策略
- [[wiki/static/model/parallelism/online_split_weight.md]] — 权重在线切分：ColumnParallel/RowParallel/VocabParallel/MoeGMM _(摄入于 2026-06-03)_
- [[wiki/static/model/parallelism/cann_shmem.md]] — CANN SHMEM 编程：KVoffload/DeepEP/HIXL/通算融合 _(摄入于 2026-06-03)_
- [[wiki/static/model/parallelism/r1_prefill_parallel.md]] — DeepSeek-R1 Prefill 并行：MLA DP/SP-TP-SP/Double-Routing/EPLB _(摄入于 2026-06-03)_

### platform/ — 硬件平台
<!-- entries added by wiki-ingest -->

### quantization/ — 量化方法
<!-- entries added by wiki-ingest -->

### technique/ — 优化技术
- [[wiki/static/model/technique/autofuse.md]] — AutoFuse 算子自动融合：Inductor/AscendLoopIR/schedule/tiling/codegen _(摄入于 2026-06-03)_
- [[wiki/static/model/technique/agent_skill_design.md]] — NPU Agent Skills 设计：Skill调度/Team模式/阶段编排 _(摄入于 2026-06-03)_
- [[wiki/static/model/technique/hy3_preview_optimization_report.md]] — Hy3-preview 优化过程报告：4阶段10.3x Decode加速/Skill反馈 _(摄入于 2026-06-03)_
- [[wiki/static/model/technique/longcat_flash_lite_tp_optimization_report.md]] — LongCat-Flash-Lite TP优化报告：MLA-Prolog-V3/GE图模式/38.2x加速 _(摄入于 2026-06-03)_
- [[wiki/static/model/technique/longcat_flash_lite_ep_optimization_report.md]] — LongCat-Flash-Lite EP优化报告：MC2/MoE EP/33.7x加速 _(摄入于 2026-06-03)_
- [[wiki/static/model/technique/gemma4_a4b_optimization_report.md]] — Gemma-4-26B-A4B 优化报告：GE图模式/NPUGraph-Ex/9.66x加速 _(摄入于 2026-06-03)_

### assets/ — 图表资源
<!-- entries added by wiki-ingest -->