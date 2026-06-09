---
title: Overview
tags: [overview, synthesis]
sources: []
created: 2026-06-02
updated: 2026-06-03
---

# CANN 生态知识库 — Overview

> 跨所有源知识的不断演进的综合概述。当新摄入的源知识改变了整体理解时，由 wiki-ingest 更新。

## Current Understanding

Wiki 的主要源资料为 AscendC 开发套件（asc-devkit）的文档，涵盖 AscendC 编程语言的所有 API 参考、快速入门指南和贡献指南。AscendC 是 CANN 针对算子开发场景推出的编程语言，原生支持 C 和 C++ 标准规范，提供基础数据结构、基础 API（标量计算、矢量计算、数据搬运、资源管理、同步控制）、高阶 API（Softmax、Matmul、归一化、激活函数等）、C API（纯 C 风格接口）、Tensor API、SIMT API 和 Utils API 等完整的编程类库。

经过 B117-B121 补充摄入后，Wiki 已从单一 API 参考层扩展为完整知识体系，覆盖 SCHEMA.md 定义的所有 ascendc 领域知识类别：guide(concepts/api/practice/engineering/toolchain)、operators(nn/math/cv/transformer)、patterns 和 sources。

经过 B122-B155 model 领域摄入后，Wiki 已扩展覆盖 model 领域所有知识类别：framework（推理框架与DSL）、modules（可复用模型组件）、kernels（融合算子定义）、parallelism（并行策略）、technique（优化技术）、models（模型架构档案）。

源资料共包含 2097 个 Markdown 文件 + cann-recipes-infer 35 个文档，分布在以下路径：
- **api/README.md（4248 行）**：完整 API 列表，包含 44 个表格分类
- **api/context/（1708 文件）**：所有 API 的详细参考文档（基础 API + 高阶 API + SIMT + Utils）
- **api/context/c_api/（356 文件）**：C API 文档，涵盖 cache_ctrl(4)、cube_compute(10)、cube_datamove(26)、misc(1)、reg(148: reg_load=13/reg_store=10/reg_vector=124)、scalar_compute(10)、simd_atomic(7)、struct(5)、sync(10)、sys_var(14)、vector_compute(100)、vector_datamove(18)
- **api/context/tensor_api/（21 文件）**：Tensor API 文档，涵盖 algorithm(1)、arch(5)、struct(14)、utils(1)
- **根级文档（4 文件）**：README.md、quick_start.md、3 个贡献指南
- **高阶API分类索引**：api/context/高阶API.md（28行）

## 技术模块清单（共 100 批次，按知识类别细化）

### 一、快速入门（B1-B3）

| 批次 | 模块 | 说明 | 链接 |
|------|------|----------|------|
| B1 ✅ | 快速入门与项目概述 | AscendC编程语言与asc-devkit开发套件介绍，项目结构、环境搭建与算子开发流程 | [[wiki/static/ascendc/guide/practice/quick_start_overview.md]] |
| B2 ✅ | 基础数据结构 | LocalTensor/GlobalTensor/Coordinate/Layout/TensorTrait等核心数据类型 | [[wiki/static/ascendc/guide/concepts/basic_data_structures.md]] |
| B3 ✅ | 数据搬运API | GM与UB之间的CopyIn/CopyOut及同位置DataCopy接口 | [[wiki/static/ascendc/guide/api/data_copy.md]] |

### 二、基础API（B4-B19，表1-13）

| 批次 | 模块 | 说明 | 链接 |
|------|------|----------|------|
| B4 ✅ | 标量计算API | GetBitCount/Cast(scalar)等标量位运算与类型转换 | [[wiki/static/ascendc/guide/api/scalar_compute.md]] |
| B5 ✅ | 矢量计算-算术运算 | Add/Sub/Mul/Div二元+Adds/Muls标量+Abs/Neg/Sqrt一元 | [[wiki/static/ascendc/guide/api/vector_arithmetic_binary.md]] [[wiki/static/ascendc/guide/api/vector_arithmetic_scalar.md]] [[wiki/static/ascendc/guide/api/vector_arithmetic_unary.md]] |
| B6 ✅ | 矢量计算-比较与极值 | Compare/Max/Min/ClampMax/ClampMin等 | [[wiki/static/ascendc/guide/api/vector_compare_select.md]] |
| B7 ✅ | 矢量计算-逻辑与位运算 | And/Or/Not/Xor/Ands/Ors/Bitwise*等 | [[wiki/static/ascendc/guide/api/vector_logic_bitwise.md]] |
| B8 ✅ | 矢量计算-类型转换 | Cast/ReinterpretCast矢量类型转换 | [[wiki/static/ascendc/guide/api/vector_cast.md]] |
| B9 ✅ | 矢量计算-融合运算 | AddRelu/AddReluCast/AbsSub/AddDeqRelu等融合指令 | [[wiki/static/ascendc/guide/api/vector_fusion.md]] |
| B10 ✅ | 资源管理-内存缓冲区 | AllocTensor/FreeTensor/AllocLocal等内存分配与释放 | [[wiki/static/ascendc/guide/api/resource_memory.md]] |
| B11 ✅ | 资源管理-队列管道 | TQue/TQueBind/TQueSync队列容器与流水线同步 | [[wiki/static/ascendc/guide/api/resource_queue.md]] |
| B12 ✅ | 同步控制API | TQueSync/IBSet/IBWait/SyncAll/PipeBarrier等核间核内同步 | [[wiki/static/ascendc/guide/api/sync_control.md]] |
| B13+B14 ✅ | 缓存处理+系统变量 | DataCachePreload/DataCacheCleanAndInvalid + GetBlockIdx/GetBlockNum等 | [[wiki/static/ascendc/guide/api/cache_sysvar.md]] |
| B15+B16 ✅ | 原子操作+调试 | AtomicAdd/AtomicMax/AtomicExch + Assert/Dump/Print | [[wiki/static/ascendc/guide/api/atomic_debug.md]] |
| B17+B18 ✅ | 工具函数+Tiling | sizeof/GetTmpBuffer + GetTilingData等Tiling接口 | [[wiki/static/ascendc/guide/api/util_tiling.md]] |
| B19 ✅ | ISASI与Cube分组管理 | Event管理+硬软同步+CubeResGroupHandle | [[wiki/static/ascendc/guide/api/isasi_cube.md]] |

### 三、高阶API（B20-B42，表14-26）

| 批次 | 模块 | 说明 | 链接 |
|------|------|----------|------|
| B20+B21 ✅ | 数学计算-三角+指数对数 | Acos/Asin/Atan/Cos/Sin + Exp/Log/Power等 | [[wiki/static/ascendc/guide/api/high_math_trig_exp.md]] |
| B22 ✅ | 数学计算-取整与判断 | Ceil/Floor/Round/Sign/IsFinite/IsNan/IsInf等 | [[wiki/static/ascendc/guide/api/high_math_round.md]] |
| B23 ✅ | 数学计算-逻辑位运算 | LogicalNot/And/Or/Xor + BitwiseNot + Where | [[wiki/static/ascendc/guide/api/high_logic_bitwise.md]] |
| B24 ✅ | 数学计算-累积与融合 | CumSum/Fma/SinCos/Digamma/Erf/Erfc/Lgamma等 | [[wiki/static/ascendc/guide/api/high_misc.md]] |
| B25 ✅ | 量化运算API | AntiQuantize/Dequantize/Quantize + AscendQuant/Dequant | [[wiki/static/ascendc/guide/api/high_quantize.md]] |
| B26+B27+B28 ✅ | 归一化系列 | BatchNorm/DeepNorm/GroupNorm/LayerNorm/RmsNorm/Welford | [[wiki/static/ascendc/guide/api/high_norm.md]] |
| B29+B30 ✅ | Softmax系列 | SoftMax/LogSoftMax + SoftmaxFlash/V2/V3及Grad | [[wiki/static/ascendc/guide/api/high_softmax.md]] |
| B31+B32+B33 ✅ | 激活函数 | Gelu/FasterGelu + GeGLU/ReGlu/SwiGLU + Sigmoid/Silu/Swish | [[wiki/static/ascendc/guide/api/high_activation.md]] |
| B34 ✅ | 归约运算API | Sum/Mean/ReduceSum/ReduceMax/ReduceMin/XorSum/Prod | [[wiki/static/ascendc/guide/api/high_reduce.md]] |
| B35+B36 ✅ | 排序+过滤 | TopK/Concat/Extract/Sort/MrgSort + Select/DropOut | [[wiki/static/ascendc/guide/api/high_sort_filter.md]] |
| B37+B38 ✅ | 张量变换+索引 | Transpose/Broadcast/Pad + Arange等 | [[wiki/static/ascendc/guide/api/high_transform.md]] |
| B39+B40+B41+B42 ✅ | 矩阵/通信/卷积/随机 | Matmul + HCCL + Conv3D + PhiloxRandom | [[wiki/static/ascendc/guide/api/high_compute.md]] |

### 四、SIMT API（B43-B55，表27-36）

| 批次 | 模块 | 说明 | 链接 |
|------|------|----------|------|
| B43 ✅ | SIMT-核函数定义与同步 | asc_vf_call + asc_syncthreads/asc_threadfence | [[wiki/static/ascendc/guide/api/simt_core.md]] |
| B44-B46 ✅ | SIMT-数学函数(三角+指数+根幂) | sinf/cosf/tanf + expf/logf + sqrtf/rsqrtf/powf等 | [[wiki/static/ascendc/guide/api/simt_math.md]] |
| B47-B50 ✅ | SIMT-特殊+精度+比较 | erff/tgammaf + rintf/roundf + isfinite/isnan/isinf | [[wiki/static/ascendc/guide/api/simt_special.md]] |
| B51-B52 ✅ | SIMT-原子+Warp | asc_atomic_add/sub/exch + asc_all/any/ballot/shfl | [[wiki/static/ascendc/guide/api/simt_atomic_warp.md]] |
| B53-B55 ✅ | SIMT-类型+向量+Cache | __float2half等类型转换 + make_float2/3/4 + asc_ldcg等 | [[wiki/static/ascendc/guide/api/simt_type_cache.md]] |

### 五、Utils API（B56-B64，表37-43）

| 批次 | 模块 | 说明 | 链接 |
|------|------|----------|------|
| B56+B57 ✅ | Utils-类型traits | is_convertible/is_same/is_integral/remove_const/add_pointer等 | [[wiki/static/ascendc/guide/api/utils_traits.md]] |
| B58+B59 ✅ | Utils-实用工具+平台 | max/min/abs/sqrt/tuple + PlatformAscendC/PlatformAscendCManager | [[wiki/static/ascendc/guide/api/utils_util.md]] |
| B60+B61 ✅ | Utils-Tiling调测+模板 | OpTilingRegistry/ContextBuilder + 模板参数定义/TPL_TILING_KEY | [[wiki/static/ascendc/guide/api/utils_tiling.md]] |
| B62+B63+B64 ✅ | Utils-RTC+Log+调测 | aclrtcCompileProg + ASC_CPU_LOG + printf(SIMT)/assert(AI CPU) | [[wiki/static/ascendc/guide/api/utils_rtc_log_debug.md]] |

### 六、C API（B65-B83）

| 批次 | 模块 | 说明 | 链接 |
|------|------|----------|------|
| B65 ✅ | C API概览与数据类型 | C API README + reg数据类型定义 | [[wiki/static/ascendc/guide/api/c_api_overview.md]] |
| B66+B67 ✅ | C API-reg_load+reg_store | 寄存器加载(13文件) + 存储(10文件) | [[wiki/static/ascendc/guide/api/c_api_reg_load_store.md]] |
| B68-B70 ✅ | C API-reg_vector(算术+比较+逻辑) | asc_add/sub/mul + asc_lt/gt/eq + asc_and/or/not/xor | [[wiki/static/ascendc/guide/api/c_api_reg_vector_arith_cmp_logic.md]] |
| B71-B73 ✅ | C API-reg_vector(转换+归约+特殊) | asc_int82half/uint82half + asc_reduce_sum/min + asc_relu/sqrt/ln | [[wiki/static/ascendc/guide/api/c_api_reg_vector_cast_reduce_special.md]] |
| B74-B76 ✅ | C API-标量+Cube+数据搬运 | scalar_compute(10) + cube_compute(10) + cube_datamove(26) | [[wiki/static/ascendc/guide/api/c_api_scalar_cube_datamove.md]] |
| B77-B83 ✅ | C API-基础设施 | vector_datamove/sys_var/sync/simd_atomic/struct/cache_ctrl/misc | [[wiki/static/ascendc/guide/api/c_api_infra.md]] |

### 七、Tensor API（B84-B87）

| 批次 | 模块 | 说明 | 链接 |
|------|------|----------|------|
| B84-B87 ✅ | Tensor API全部 | struct(14)/arch(5)/algorithm(1)/utils(1) | [[wiki/static/ascendc/guide/api/tensor_api.md]] |

### 八、补充（B88-B90）

| 批次 | 模块 | 说明 | 链接 |
|------|------|----------|------|
| B88-B90 ✅ | 贡献指南+归约掩码+总结 | API贡献指南 + ReduceMax/Min/Sum/SetMask + 源码总结 | [[wiki/static/ascendc/guide/api/supplements.md]] |

### 九、核心概念（B91-B92）

| 批次 | 模块 | 说明 | 链接 |
|------|------|----------|------|
| B91 ✅ | 硬件架构与编程模型 | 昇腾AI处理器指令分类(V/S/M/MTE)、流水线类型、LocalTensor编程模型vs指针式编程模型、双层接口设计、API类库6层架构 | [[wiki/static/ascendc/guide/concepts/hardware_and_programming_model.md]] |
| B92 ✅ | Tiling策略与数据流模式 | Tiling双层接口(高维切分vs前n)、C API三种数据流模式、mask/stride计算规则、高阶API临时空间MaxMinTmpSize推导 | [[wiki/static/ascendc/guide/concepts/tiling_and_dataflow.md]] |

### 十、工程化（B93-B95）

| 批次 | 模块 | 说明 | 链接 |
|------|------|----------|------|
| B93 ✅ | 自定义算子工程结构 | 基础API三层架构(接口声明/指令实现/接口封装)、目录规划(include/impl/tests)、文件命名规范、API分类表 | [[wiki/static/ascendc/guide/engineering/project_structure.md]] |
| B94 ✅ | API开发流程与Axpy实战 | 三类API开发流程对比、Axpy完整端到端开发(需求→设计→实现→封装→测试)、sharedTmpBuffer管理、Tiling公式推导(Axpy MaxMinTmpSize) | [[wiki/static/ascendc/guide/engineering/api_development_workflow.md]] |
| B95 ✅ | 测试验证与代码规范 | 测试框架(gTest/MockCPP)、UT编码(TPipe/TQue)、命名规范(基础API大驼峰/C API小写+下划线)、错误处理(ASCENDC_ASSERT/static_assert)、宏保护 | [[wiki/static/ascendc/guide/engineering/testing_and_code_style.md]] |

### 十一、工具链（B96）

| 批次 | 模块 | 说明 | 链接 |
|------|------|----------|------|
| B96 ✅ | 调试与性能分析工具参考 | msProf/msSanitizer引用、孪生调试(CPU+NPU)、外部技术文章索引(流水/内存/搬运/Tiling/API优化/Matmul/FlashAttention最佳实践)、AscendC编程指南+最佳实践官方链接 | [[wiki/static/ascendc/guide/toolchain/debug_and_profiling.md]] |

### 十二、算子百科（B97-B98）

| 批次 | 模块 | 说明 | 链接 |
|------|------|----------|------|
| B97 ✅ | 算子分类总览 | 高阶API按功能域分类(数学计算/矩阵计算/激活/归一化/量化/归约/排序/索引/过滤/变换/HCCL/卷积/随机)、各类别代表性算子列表、与guide/api的交叉引用 | [[wiki/static/ascendc/operators/nn/operator_catalog.md]] |
| B98 ✅ | 神经网络核心算子详解 | 激活函数(Gelu/Sigmoid/Silu/GLU变体)算法原理与应用、归一化(BatchNorm/LayerNorm/RmsNorm)对比、矩阵乘法(Matmul系列)50+变体与FlashAttention组合、量化(W8A8推理流程) | [[wiki/static/ascendc/operators/nn/nn_core_operators.md]] |

### 十三、计算模式（B99）

| 批次 | 模块 | 说明 | 链接 |
|------|------|----------|------|
| B99 ✅ | AscendC计算模式 | 双层接口模式(高维切分/前n计算)、数据流模式(连续/高维切分/同步)、临时空间管理模式(sharedTmpBuffer)、算子组合模式(Cast+Muls+Add)、三层架构模式、流水线优化模式(Double Buffer) | [[wiki/static/ascendc/patterns/computing_patterns.md]] |

### 十四、源资料摘要（B100）

| 批次 | 模块 | 说明 | 链接 |
|------|------|----------|------|
| B100 ✅ | AscendC源资料摄入摘要 | asc-devkit文档仓库全貌(2097个.md文件)、各文档内容与行数统计、B1-B90 Wiki覆盖统计、未覆盖内容(examples/代码仓内容)说明 | [[wiki/static/ascendc/sources/ascendc_ingestion_summary.md]] |

## 批次执行优先级

1. **基础概念优先** (B1-B5 ✅): 快速入门、数据结构、数据搬运、标量计算、矢量算术
2. **基础设施优先** (B4-B19 ✅): 标量→矢量→资源→同步→缓存→系统→原子→调试→工具→Tiling→ISASI
3. **高阶API核心** (B20-B42 ✅): 数学→量化→归一化→激活→归约→排序→过滤→变换→矩阵→通信→卷积→随机
4. **SIMT API** (B43-B55 ✅): 核定义→数学→精度→比较→原子→Warp→类型→向量→Cache
5. **Utils API** (B56-B64 ✅): traits→实用→平台→Tiling→RTC→Log→调测
6. **C API** (B65-B83 ✅): 概览→reg→vector→scalar→cube→datamove→sys_var→sync→atomic→struct→cache→misc
7. **Tensor API** (B84-B87 ✅): struct→arch→algorithm→utils
8. **补充** (B88-B90 ✅): 贡献→归约掩码→总结
9. **核心概念优先** (B91-B92 ✅): 硬件架构与编程模型、Tiling策略与数据流模式
10. **工程化** (B93-B95 ✅): 工程结构、开发流程与Axpy实战、测试与代码规范
11. **工具链** (B96 ✅): 调试与性能分析工具参考
12. **算子百科** (B97-B98 ✅): 分类总览、核心算子详解
13. **计算模式** (B99 ✅): AscendC计算模式
14. **源资料摘要** (B100 ✅): 源资料摄入摘要
15. **实操教程B101-B113** (B101-B113 ✅): examples/样例运行验证摄入
16. **C API vector_compute补充B114-B116** (B114-B116 ✅): vector_compute/100文件UB层API摄入
17. **基础API补充B117-B121** (B117-B121 ✅): docs/api/context/ Table 3未覆盖子类别+补充API
18. **推理框架B122-B126** (B122-B126 ✅): Executor/Paged KV Cache/PD分离/InferenceConfig/NPU图模式
19. **可复用组件B127-B128** (B127-B128 ✅): MTP执行机制/多模态推理管线
20. **融合算子B129-B135** (B129-B135 ✅): AscendC/PyPTO/TileLang(V3.2-Exp+V4)+mHC
21. **并行策略B136-B138** (B136-B138 ✅): 权重在线切分/SHMEM/R1 Prefill
22. **优化技术B139-B140** (B139-B140 ✅): AutoFuse/Agent Skills
23. **LLM模型B141-B148** (B141-B148 ✅): DeepSeek-R1/V3.2/V4/Qwen/Qwen3-MoE/Next/Kimi-K2/LongCat
24. **多模态模型B149-B154** (B149-B154 ✅): GPT-OSS/Hunyuan-Video/Image/Wan2.2/SANA/HSTU
25. **总览B155** (B155 ✅): NPU推理优化总览
18. **推理框架B122-B126** (B122-B126 ✅): Executor/Paged KV Cache/PD分离/InferenceConfig/NPU图模式
19. **模型组件B127-B128** (B127-B128 ✅): MTP执行机制/多模态推理管线
20. **融合算子B129-B135** (B129-B135 ✅): AscendC/PyPTO/TileLang(V3.2-Exp+V4)/mHC
21. **并行策略B136-B138** (B136-B138 ✅): 权重在线切分/CANN SHMEM/R1 Prefill并行
22. **优化技术B139-B140** (B139-B140 ✅): AutoFuse算子自动融合/Agent Skills设计
23. **模型档案B141-B155** (B141-B155 ✅): 15个模型推理优化+总览

### 十五、实操教程（B101-B113）

| 批次 | 模块 | 说明 | 链接 |
|------|------|----------|------|
| B101 ✅ | HelloWorld核函数直调入门 | <<<>>>调用符语法、NPU端编译运行、SIMD/SIMT/C_API三种风格对比 | [[wiki/static/ascendc/guide/practice/hello_world_kernel_call.md]] |
| B102 ✅ | Add算子端到端实战 | 7种Add实现方式对比(SIMD基础/RegBase/SIMT/C_API同步/异步/精细异步/RegBase+mask) | [[wiki/static/ascendc/guide/practice/vector_add_end_to_end.md]] |
| B103 ✅ | Matmul算子编程实战 | 入门核函数直调、TCubeTiling配置、40+变体概览 | [[wiki/static/ascendc/guide/practice/matmul_programming.md]] |
| B104 ✅ | 融合算子实战 | MatmulLeakyReLU/SIMT Gather+SIMD Adds/QuantGroupMatmul三种融合模式 | [[wiki/static/ascendc/guide/practice/fusion_operator_practice.md]] |
| B105 ✅ | 双缓冲+Tiling策略实战 | Double Buffer流水排布、L2 Cache Bypass、17参数多核Tiling、模板编程 | [[wiki/static/ascendc/guide/practice/double_buffer_tiling_practice.md]] |
| B106 ✅ | SIMT编程实战 | SIMT Add/Gather(简化+泛化)/线程模型/CPU调试/msProf | [[wiki/static/ascendc/guide/practice/simt_programming_practice.md]] |
| B107 ✅ | 算子编译打包与调用 | custom_op编译/静态库aclnn/aclop三类调用方式 | [[wiki/static/ascendc/guide/engineering/operator_compilation_invocation.md]] |
| B108 ✅ | 框架适配实操 | PyTorch(pybind/torch.library)/TensorFlow/ONNX集成 | [[wiki/static/ascendc/guide/engineering/framework_integration.md]] |
| B109 ✅ | 调测工具实操 | printf/assert/DumpTensor/clock/msProf/msSanitizer/UB查询 | [[wiki/static/ascendc/guide/toolchain/debug_tools_practice.md]] |
| B110 ✅ | 数学运算算子示例集 | Abs/Ceil/Cast/Compare/Exp/Floor/Log/Pow/Sqrt/Truncate + ReduceMax/Min/Sum | [[wiki/static/ascendc/operators/math/math_operator_examples.md]] |
| B111 ✅ | Transformer核心算子 | SoftMax Flash V2/V3 + QuantGroupMatmul(MoE推理) | [[wiki/static/ascendc/operators/transformer/attention_and_grouped_matmul.md]] |
| B112 ✅ | 性能优化模式 | Double Buffer/L2 Cache Bypass/Bank Conflict/DataCopy优化 | [[wiki/static/ascendc/patterns/optimization_patterns.md]] |
| B113 ✅ | 架构兼容迁移 | 910B→950差异(L1→GM/L0初始化/int4b_t/Scatter替代) | [[wiki/static/ascendc/patterns/compatibility_migration.md]] |

### 十六、C API vector_compute补充（B114-B116）

| 批次 | 模块 | 说明 | 链接 |
|------|------|----------|------|
| B114 ✅ | UB层矢量算术/融合/比较/逻辑运算 | 8种融合(add_relu/fma/axpy等)+12基础算术+12比较+5逻辑，全部__ubuf__地址PIPE_V | [[wiki/static/ascendc/guide/api/c_api_vector_compute_arith_fused_cmp_logic.md]] |
| B115 ✅ | UB层类型转换/规约/数据操作 | 24种类型转换+9规约(datablock/repeat/pair)+6数据操作(brcb/duplicate/gather等) | [[wiki/static/ascendc/guide/api/c_api_vector_compute_cast_reduce_manip.md]] |
| B116 ✅ | UB层Mask控制/排序/反量化/格式转换 | 8 Mask控制+3排序(bitsort/mrgsort4)+4反量化+2格式转换+7数学特殊 | [[wiki/static/ascendc/guide/api/c_api_vector_compute_mask_sort_dequant_format.md]] |

### 十七、基础API补充（B117-B121）

| 批次 | 模块 | 说明 | 链接 |
|------|------|----------|------|
| B117 ✅ | 基础API归约运算 | ReduceMax/Min/Sum + WholeReduce + BlockReduce + PairReduce + RepeatReduce(11个归约API) | [[wiki/static/ascendc/guide/api/vector_reduce.md]] |
| B118 ✅ | 基础API数据变换与收集 | Transpose(16x16+NCHW/NHWC) + TransDataTo5HD(ND→NZ) + Gather(偏移收集) | [[wiki/static/ascendc/guide/api/vector_data_transform.md]] |
| B119 ✅ | 基础API数据填充 | Duplicate(标量/立即数填充) + Brcb(8元素广播) + CreateVecIndex(索引序列) | [[wiki/static/ascendc/guide/api/vector_data_fill.md]] |
| B120 ✅ | 基础API掩码控制与量化设置 | SetMaskCount/Norm/SetVectorMask/ResetMask(Normal/Counter模式) + SetDeqScale(反量化缩放) | [[wiki/static/ascendc/guide/api/vector_mask_control.md]] |
| B121 ✅ | 基础API补充 | SuperKernel同步(5) + CPU调试(10) + GetRuntimeUBSize + GmAlloc/Free | [[wiki/static/ascendc/guide/api/basic_api_supplement.md]] |

### 十八、推理框架与DSL（B122-B126）

| 批次 | 模块 | 说明 | 链接 |
|------|------|----------|------|
| B122 ✅ | Executor框架架构 | offline/online推理、调度器、ModelWorker、ExecutionEngine | [[wiki/static/model/framework/executor_framework.md]] |
| B123 ✅ | Paged KV Cache管理 | KVCacheManager/SingleTypeKVCacheManager/BlockPool三层架构 | [[wiki/static/model/framework/paged_kv_cache.md]] |
| B124 ✅ | PD分离推理架构 | Router/Bootstrap/KVTransferManager/RDMA/ZMQ | [[wiki/static/model/framework/pd_disagg_inference.md]] |
| B125 ✅ | InferenceConfig配置体系 | DataConfig/ModelConfig/ParallelConfig/SchedulerConfig/YAML | [[wiki/static/model/framework/inference_config.md]] |
| B126 ✅ | NPU图模式优化 | GE/npugraph_ex/torch.compile/编译缓存/Graph Break排查 | [[wiki/static/model/framework/npu_graph_mode.md]] |

### 十九、可复用模型组件（B127-B128）

| 批次 | 模块 | 说明 | 链接 |
|------|------|----------|------|
| B127 ✅ | MTP执行机制 | MTPInfo/MTPWorker/推测解码流程/DeepSeekV3ModelMTPLayer适配 | [[wiki/static/model/modules/mtp_execution.md]] |
| B128 ✅ | 多模态推理管线 | infer.sh/YAML/dit_cache/blockwise_sparse/torchrun/accelerate统一拉起 | [[wiki/static/model/modules/mm_inference_pipeline.md]] |

### 二十、融合算子定义（B129-B135）

| 批次 | 模块 | 说明 | 链接 |
|------|------|----------|------|
| B129 ✅ | AscendC融合算子(V3.2-Exp) | LightningIndexer/SFA/Tiling/Pipeline/Mat-Duce量化 | [[wiki/static/model/kernels/ascendc_v32_exp_operators.md]] |
| B130 ✅ | PyPTO融合算子(V3.2-Exp) | Tensor/Tile编程/MPMD运行时/PTO指令跨平台/DSA融合Kernel | [[wiki/static/model/kernels/pypto_v32_exp_operators.md]] |
| B131 ✅ | TileLang融合算子(V3.2-Exp) | NPU适配/LI/SFA算子/Bisheng编译器 | [[wiki/static/model/kernels/tilelang_v32_exp_operators.md]] |
| B132 ✅ | AscendC融合算子(V4) | SAS/Compressor/LightningIndexer/AICPU Scheduler/FP8 | [[wiki/static/model/kernels/ascendc_v4_operators.md]] |
| B133 ✅ | PyPTO融合算子(V4) | hc_pre/SWA/CFA/SCFA/MlaProlog/IndexerProlog/PTO-ISA跨代际 | [[wiki/static/model/kernels/pypto_v4_operators.md]] |
| B134 ✅ | TileLang融合算子(V4) | SFA/MHC算子/自动流水同步/内存复用/T.Parallel/Pipelined | [[wiki/static/model/kernels/tilelang_v4_operators.md]] |
| B135 ✅ | mHC融合算子(V4) | HcPre/HcPost/CV流水并行/A3分离Decode/Prefill模板 | [[wiki/static/model/kernels/mhc_fusion_operators.md]] |

### 二十一、并行策略（B136-B138）

| 批次 | 模块 | 说明 | 链接 |
|------|------|----------|------|
| B136 ✅ | 权重在线切分 | ColumnParallel/RowParallel/VocabParallel/MoeGMM/load_weights | [[wiki/static/model/parallelism/online_split_weight.md]] |
| B137 ✅ | CANN SHMEM编程 | KVoffload/DeepEP通算融合/HIXL/SHMEM API | [[wiki/static/model/parallelism/cann_shmem.md]] |
| B138 ✅ | DeepSeek-R1 Prefill并行 | MLA DP/SP-TP-SP混合切分/Double-Routing/micro-batch/EPLB | [[wiki/static/model/parallelism/r1_prefill_parallel.md]] |

### 二十二、优化技术（B139-B140）

| 批次 | 模块 | 说明 | 链接 |
|------|------|----------|------|
| B139 ✅ | AutoFuse算子自动融合 | Inductor→AscendLoopIR/NPU亲和schedule/tiling/codegen | [[wiki/static/model/technique/autofuse.md]] |
| B140 ✅ | NPU Agent Skills设计 | Skill调度架构/Agent Team模式/阶段化编排/模型优化Skill路由 | [[wiki/static/model/technique/agent_skill_design.md]] |

### 二十三、模型架构档案—LLM（B141-B148）

| 批次 | 模块 | 说明 | 链接 |
|------|------|----------|------|
| B141 ✅ | DeepSeek-R1 Decode优化 | MLA低秩压缩/mla_prolog_v2/FIA/MoE EP/DeepEP | [[wiki/static/model/models/r1_decode_optimization.md]] |
| B142 ✅ | DeepSeek-V3.2-Exp推理 | DSA稀疏注意力/LI/SFA新算子/CP+EP并行/W8A8C16/C8 | [[wiki/static/model/models/v32_exp_inference.md]] |
| B143 ✅ | DeepSeek-V4推理 | PD分离/EP并行/SAS/Compressor/LI/HcPre/HcPost/W8A8C16/FP8-MXFP4 | [[wiki/static/model/models/v4_inference.md]] |
| B144 ✅ | Qwen Dense优化 | merged_qkv_proj/gate_up_proj/add_rms_norm残差融合/TP | [[wiki/static/model/models/qwen_dense_optimization.md]] |
| B145 ✅ | Qwen3-MoE优化 | Attention/MoE TP/swiglu/GMM/gating_top_k/DeepEP | [[wiki/static/model/models/qwen3_moe_optimization.md]] |
| B146 ✅ | Qwen3-Next优化 | GatedAttention+GatedDeltaNet/CP+TP/RecurrentGDN/ChunkGDN/W8A8C8/MTP | [[wiki/static/model/models/qwen3_next_optimization.md]] |
| B147 ✅ | Kimi-K2-Thinking推理 | MOE W4A16+Attention BF16/Flash Decode MLA/大EP/Thinking模式 | [[wiki/static/model/models/kimi_k2_inference.md]] |
| B148 ✅ | LongCat-Flash优化 | 图模式+缓存编译/多流并行+控核/四阶段并行/Ulysses/Ring Attention | [[wiki/static/model/models/longcat_flash_optimization.md]] |

### 二十四、模型架构档案—多模态与生成（B149-B153）

| 批次 | 模块 | 说明 | 链接 |
|------|------|----------|------|
| B149 ✅ | GPT-OSS优化 | Attention/MoE TP/固定KV Cache/scatter_update/rms_norm | [[wiki/static/model/models/gpt_oss_optimization.md]] |
| B150 ✅ | Hunyuan-Video优化 | FIA/RMSNorm/RoPE融合/Ulysses/Ring Attention/FBCache/TeaCache | [[wiki/static/model/models/hunyuan_video_optimization.md]] |
| B151 ✅ | Hunyuan-Image-3.0优化 | Attention/MoE TP/EP/swiglu/mla_prolog/图编译缓存 | [[wiki/static/model/models/hunyuan_image_optimization.md]] |
| B152 ✅ | Wan2.2-I2V优化 | FIA/rotary_mul/FBCache/T5编码器优化 | [[wiki/static/model/models/wan22_i2v_optimization.md]] |
| B153 ✅ | SANA-Video优化 | 1×1 conv2d→matmul/时序conv2d hw轴调换/rms_norm/FIA | [[wiki/static/model/models/sana_video_optimization.md]] |

### 二十五、模型架构档案—其他（B154-B155）

| 批次 | 模块 | 说明 | 链接 |
|------|------|----------|------|
| B154 ✅ | HSTU优化 | hstu_paged融合算子/reshape_and_cache/KV Cache管理/推荐系统 | [[wiki/static/model/models/hstu_optimization.md]] |
| B155 ✅ | NPU推理优化总览 | cann-recipes-infer仓库全貌/模型-框架-算子体系/Skill路由/硬件平台 | [[wiki/static/model/models/infer_optimization_overview.md]] |

## Open Questions

- C API reg_vector (124 文件) 的精确分组需在摄入时根据文件名模式确认
- 高阶API 中的 FlashAttention 相关文件需进一步确认是否存在（README.md 表14-26 中未见独立 FlashAttention 表，但 SoftmaxFlash 系列 + Matmul 可能覆盖）
- SIMT API 的完整文件列表需进一步扫描
- C API vector_compute (100 文件) ✅ 已摄入B114-B116（3页覆盖100个UB层API）
- guide/toolchain 中 msopgen/BiSheng/PyAsc/PYPTO/SIP 缺乏独立文档，需从其他CANN子仓库获取
- examples/ 目录下最佳实践模式文档在 docs/ 外部，process_code=false限制摄入
- 14个孤页需在后续维护中从相关页面添加入链

## Key Entities / Concepts

- **AscendC** — CANN 算子开发编程语言
- **基础数据结构** — LocalTensor, GlobalTensor, Coordinate, Layout, TensorTrait
- **基础API** — 标量计算、矢量计算、数据搬运、资源管理、同步控制
- **高阶API** — Softmax, Matmul, 归一化, 激活函数, 量化, 数学运算, 归约排序
- **C API** — 纯C风格接口（reg/vector/cube/scalar/datamove/sync/atomic/struct/cache/sys_var）
- **Tensor API** — Tensor 算法、架构、数据结构和工具
- **SIMT API** — 核函数定义、同步、数学、精度转换、比较、原子、Warp、类型转换、向量构造、Cache Hints
- **Utils API** — C++标准库traits、实用工具、平台信息、Tiling调测、Tiling模板、RTC、Log、调测
- **Tiling** — 数据分片策略与模板编程
- **Matmul** — 矩阵乘法核心运算
- **SoftmaxFlash** — FlashAttention算法的关键Softmax变体
- **硬件架构** — 昇腾AI处理器指令体系(V/S/M/MTE)、流水线执行模型
- **双层接口** — 高维切分计算(精细控制) + 前n个数据计算(简化调用)
- **三层架构** — 接口声明层 → 指令实现层 → 接口封装层
- **临时空间推导** — MaxValue/MinValue Tiling公式，sharedTmpBuffer管理
- **算子组合模式** — Cast+Muls+Add(half精度Axpy)，Muls+Add(float精度)
- **数据流模式** — C API三种模式(前n/高维切分/同步)
- **算子分类体系** — 13类功能域(数学/矩阵/激活/归一化/量化/归约/排序/索引/过滤/变换/HCCL/卷积/随机)
- **核心神经网络算子** — Gelu/SwiGLU(激活)、RmsNorm/LayerNorm(归一化)、Matmul(矩阵乘)、Quantize/Dequantize(量化)
- **调试工具** — msProf(profiling)、msSanitizer(内存检测)、孪生调试(CPU+NPU)
- **工程结构** — 基础API三层架构、C API按功能+架构隔离、高阶API目录布局
- **代码规范** — 基础API大驼峰命名、C API小写+下划线命名、ASCENDC_ASSERT/static_assert错误处理
- **Executor框架** — cann-recipes-infer推理执行框架：OfflineInference(批处理)/OnlineInference(PD分离)、ExecutionEngine/Scheduler/ModelWorker
- **Paged KV Cache** — KVCacheManager/SingleTypeKVCacheManager/BlockPool三层分块管理，FullAttention/SlidingWindow两种Manager
- **PD分离推理** — Prefill-Decode分离部署：Router双发/Bootstrap Server拓扑/KVTransferManager RDMA传输/PD专用Scheduler
- **NPU图模式** — GE图模式(npugraph_ex)/torch.compile/编译缓存(cache_compile)/Graph Break/重编译排查
- **MTP推测解码** — Multi-Token Prediction投机采样：MTPWorker/MTPInfo/DeepseekV3ModelMTPLayer
- **融合算子体系** — AscendC/PyPTO/TileLang三种算子开发DSL：LI/SFA/SAS/Compressor/mHC/HcPre/HcPost
- **权重在线切分** — ColumnParallelLinear(N轴)/RowParallelLinear(K轴)/VocabParallelEmbedding/MoeGMM
- **并行策略组合** — TP/EP/DP/CP/SP/SP-TP-SP/Ulysses/Ring Attention/micro-batch/EPLB
- **AutoFuse** — Inductor→AscendLoopIR自动融合：NPU亲和schedule/tiling/codegen
- **模型优化Skill** — model-infer-optimize编排入口/8个专业Skill(迁移/融合/图模式/精度/并行/运行时)
- **Atlas硬件平台** — Atlas A2(910B 32/64GB)/A3(910_93 64GB)/A5(950)