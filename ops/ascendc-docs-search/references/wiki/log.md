# Wiki Log

仅追加。格式：`## [YYYY-MM-DD] <操作类型> | <标题>`

---

## [2026-06-02] init | CANN 生态知识库
- Wiki 初始化完成
- 目录结构已创建
- SCHEMA.md | index.md | overview.md 已生成
- guide/static_index.jsonl | guide/dynamic_index.jsonl 已创建

## [2026-06-02] auto | Phase 1: 全局扫描与模块清单
- 扫描 raw/ 源文件数: 2097 (.md 文件)
- 源路径: raw/static/ascendc/asc-devkit/docs/
- 识别技术模块数: 23
- 知识类别分布: guide(10) | operators(7) | patterns(1) | sources(1)
- 批次总数: 23
- overview.md 已更新

## [2026-06-02] ingest | 批次 1/23: M1 快速入门与项目概述
- data_type: static
- domain: ascendc
- 创建: wiki/static/ascendc/guide/practice/quick_start_overview.md
- 交叉引用: 0 个链接建立
- jsonl: +1 条 (static_index.jsonl)

## [2026-06-02] ingest | 批次 2/23: M2 基础数据结构
- data_type: static
- domain: ascendc
- 创建: wiki/static/ascendc/guide/concepts/basic_data_structures.md
- 交叉引用: 2 个链接建立 (与 quick_start_overview 互引)
- jsonl: +1 条 (static_index.jsonl)

## [2026-06-02] ingest | 批次 3/23: M3 数据搬运API
- data_type: static
- domain: ascendc
- 创建: wiki/static/ascendc/guide/api/data_copy.md
- 交叉引用: 3 个链接建立 (与 basic_data_structures 互引)
- jsonl: +1 条 (static_index.jsonl)

## [2026-06-02] restructure | 从 23 模块扩展为 90 批次精细模块计划
- 原因: 用户要求将粗粒度 23 模块拆分为更细粒度的 ~100 批次
- 方法: 详细阅读 api/README.md（4248 行，44 个表格分类），提取完整 API 分类结构
- 结果: 90 批次计划（B1-B90），按 8 大类组织
- 分类: 基础API(16) | 高阶API(23) | SIMT(13) | Utils(9) | C API(19) | Tensor(4) | 补充(3) | 已完成(3)
- overview.md 已更新为新模块计划

## [2026-06-02] ingest | 批次 4/90: B4 标量计算API
- data_type: static
- domain: ascendc
- 创建: wiki/static/ascendc/guide/api/scalar_compute.md
- 交叉引用: 2 个链接建立 (与 basic_data_structures, data_copy 互引)
- jsonl: +1 条 (static_index.jsonl)
- 覆盖: GetBitCount, CountLeadingZero, ScalarCountLeadingZero, GetSFFValue, ScalarGetSFFValue, CountBitsCntSameAsSignBit, ScalarCast 及3个专用Cast变体

## [2026-06-02] ingest | 批次 5/90: B5 矢量计算-算术运算
- data_type: static
- domain: ascendc
- 创建: wiki/static/ascendc/guide/api/vector_arithmetic_binary.md, wiki/static/ascendc/guide/api/vector_arithmetic_scalar.md
- 交叉引用: 4 个链接建立 (与 basic_data_structures, data_copy, scalar_compute, vector_arithmetic_binary/scalar 互引)
- jsonl: +2 条 (static_index.jsonl)
- 覆盖: Add, Sub, Mul, Div (二元); Adds, Muls, Subs, Divs, Axpy (标量)
- 注意: B5 拆分为3个子页面 (binary/scalar/unary)，以保持每页 <200 行可扫描

## [2026-06-02] ingest | 批次 5/90: B5 矢量计算-算术运算（一元补充）
- data_type: static
- domain: ascendc
- 创建: wiki/static/ascendc/guide/api/vector_arithmetic_unary.md
- 交叉引用: 3 个链接建立 (与 binary/scalar/basic_data_structures 互引)
- jsonl: +1 条 (static_index.jsonl)
- 覆盖: Exp, Ln, Abs, Reciprocal, Sqrt, Rsqrt, Relu, LeakyRelu (一元运算)

## [2026-06-02] ingest | 批次 6/90: B6 矢量计算-比较与选择
- data_type: static
- domain: ascendc
- 创建: wiki/static/ascendc/guide/api/vector_compare_select.md
- 交叉引用: 3 个链接建立 (与 arithmetic系列/basic_data_structures 互引)
- jsonl: +1 条 (static_index.jsonl)
- 覆盖: Compare, Compare(寄存器), Compares, Max, Min, Maxs, Mins, Select, GatherMask

## [2026-06-02] ingest | 批次 7/90: B7 矢量计算-逻辑与位运算
- data_type: static
- domain: ascendc
- 创建: wiki/static/ascendc/guide/api/vector_logic_bitwise.md
- 交叉引用: 3 个链接建立 (与 arithmetic系列/compare_select/basic_data_structures 互引)
- jsonl: +1 条 (static_index.jsonl)
- 覆盖: Not, And, Or, ShiftLeft, ShiftRight, Ands, Ors

## [2026-06-02] ingest | 批次 8/90: B8 矢量计算-精度转换
- data_type: static
- domain: ascendc
- 创建: wiki/static/ascendc/guide/api/vector_cast.md
- 交叉引用: 3 个链接建立 (与 scalar_compute/data_copy/basic_data_structures 互引)
- jsonl: +1 条 (static_index.jsonl)
- 覆盖: Cast (8种RoundMode, 20+类型转换矩阵), ReinterpretCast

## [2026-06-02] ingest | 批次 9/90: B9 矢量计算-融合运算
- data_type: static
- domain: ascendc
- 创建: wiki/static/ascendc/guide/api/vector_fusion.md
- 交叉引用: 4 个链接建立 (与 arithmetic系列/cast/data_copy/basic_data_structures 互引)
- jsonl: +1 条 (static_index.jsonl)
- 覆盖: CastDequant, AddRelu, AddReluCast, AddDeqRelu, SubRelu, SubReluCast, MulAddDst, MulCast, FusedMulAdd, MulAddRelu

## [2026-06-03] ingest | 批次 10-17/90: B10-B17 基础API基础设施（批量摄入）
- data_type: static
- domain: ascendc
- 创建: 7个wiki页面
  - B10: resource_memory.md (TPipe/TBuf/SpmBuffer/Workspace/AllocTensor/FreeTensor)
  - B11: resource_queue.md (TQue/TQueBind/TQueSync)
  - B12: sync_control.md (IBSet/IBWait/SyncAll/PipeBarrier/DataSyncBarrier)
  - B13+B14: cache_sysvar.md (DataCache/GetBlockIdx/GetBlockNum/GetArchVersion/InitSocState)
  - B15+B16: atomic_debug.md (SetAtomicAdd/AtomicAdd/DumpTensor/printf/assert)
  - B17+B18: util_tiling.md (Async/NumericLimits/GetTaskRatio/GET_TILING_DATA)
  - B19: isasi_cube.md (Mmad/Fixpipe/CubeResGroupHandle/ISASI全栈)
- jsonl: +7 条 (static_index.jsonl)
- 备注: B13+B14/B15+B16/B17+B18 合页以减少碎片化

## [2026-06-03] auto | Phase 2: B20-B90 全批次自动摄入完成
- 总批次数: 90 (B1-B9前期完成 + B10-B19基础设施 + B20-B42高阶API + B43-B55 SIMT + B56-B64 Utils + B65-B83 C API + B84-B87 Tensor + B88-B90补充)
- 总页面数: 44 wiki页面
- JSONL条目: 44 条
- 各批次页面映射:
  - B20+B21→high_math_trig_exp, B22→high_math_round, B23→high_logic_bitwise, B24→high_misc, B25→high_quantize
  - B26+B27+B28→high_norm, B29+B30→high_softmax, B31+B32+B33→high_activation, B34→high_reduce
  - B35+B36→high_sort_filter, B37+B38→high_transform, B39+B40+B41+B42→high_compute
  - B43→simt_core, B44-B46→simt_math, B47-B50→simt_special, B51-B52→simt_atomic_warp, B53-B55→simt_type_cache
  - B56+B57→utils_traits, B58+B59→utils_util, B60+B61→utils_tiling, B62+B63+B64→utils_rtc_log_debug
  - B65→c_api_overview, B66+B67→c_api_reg_load_store, B68-B70→c_api_reg_vector_arith_cmp_logic
  - B71-B73→c_api_reg_vector_cast_reduce_special, B74-B76→c_api_scalar_cube_datamove, B77-B83→c_api_infra
  - B84-B87→tensor_api, B88-B90→supplements

## [2026-06-03] lint | --quick 检查
- 死链 4, 孤页 0, 标签不一致 0, 陈旧 0, 矛盾 0
- 覆盖率: 100% (47/47 pages indexed)
- JSONL 缺口: 0 条目无效 / 0 页面缺条目
- 缺少日期: 0 页
- 死链已修复: cache_sysvar→atomic_debug, resource_queue→sync_control路径修正, sync_control→cache_sysvar合并引用
- index.md 已补全 B43-B90 共18条条目

## [2026-06-03] auto | 批次 B91: 硬件架构与编程模型
- data_type: static
- domain: ascendc
- knowledge_class: guide/concepts
- 创建: wiki/static/ascendc/guide/concepts/hardware_and_programming_model.md
- 交叉引用: 4 个链接建立 (basic_data_structures, c_api_overview, tiling_and_dataflow, project_structure)
- jsonl: +1 条 (static_index.jsonl)

## [2026-06-03] auto | 批次 B94: API开发流程与Axpy实战
- data_type: static
- domain: ascendc
- knowledge_class: guide/engineering
- 创建: wiki/static/ascendc/guide/engineering/api_development_workflow.md
- 交叉引用: 4 个链接建立 (project_structure, tiling_and_dataflow, testing_and_code_style, basic_data_structures)
- jsonl: +1 条 (static_index.jsonl)

## [2026-06-03] auto | 批次 B95: 测试验证与代码规范
- data_type: static
- domain: ascendc
- knowledge_class: guide/engineering
- 创建: wiki/static/ascendc/guide/engineering/testing_and_code_style.md
- 交叉引用: 3 个链接建立 (project_structure, api_development_workflow, atomic_debug)
- jsonl: +1 条 (static_index.jsonl)

## [2026-06-03] auto | 批次 B96: 调试与性能分析工具参考
- data_type: static
- domain: ascendc
- knowledge_class: guide/toolchain
- 创建: wiki/static/ascendc/guide/toolchain/debug_and_profiling.md
- 交叉引用: 2 个链接建立 (atomic_debug, quick_start_overview)
- jsonl: +1 条 (static_index.jsonl)

## [2026-06-03] auto | 批次 B97: 算子分类总览
- data_type: static
- domain: ascendc
- knowledge_class: operators/nn
- 创建: wiki/static/ascendc/operators/nn/operator_catalog.md
- 交叉引用: 13 个链接建立 (所有guide/api高阶页面 + isasi_cube + basic_data_structures + hardware_and_programming_model)
- jsonl: +1 条 (static_index.jsonl)

## [2026-06-03] auto | 批次 B98: 神经网络核心算子详解
- data_type: static
- domain: ascendc
- knowledge_class: operators/nn
- 创建: wiki/static/ascendc/operators/nn/nn_core_operators.md
- 交叉引用: 8 个链接建立 (operator_catalog, high_activation, high_norm, high_compute, high_softmax, high_quantize, tiling_and_dataflow)
- jsonl: +1 条 (static_index.jsonl)

## [2026-06-03] auto | 批次 B99: AscendC计算模式
- data_type: static
- domain: ascendc
- knowledge_class: patterns
- 创建: wiki/static/ascendc/patterns/computing_patterns.md
- 交叉引用: 4 个链接建立 (tiling_and_dataflow, hardware_and_programming_model, project_structure, debug_and_profiling)
- jsonl: +1 条 (static_index.jsonl)

## [2026-06-03] auto | 批次 B100: AscendC源资料摄入摘要
- data_type: static
- domain: ascendc
- knowledge_class: sources
- 创建: wiki/static/ascendc/sources/ascendc_ingestion_summary.md
- 交叉引用: 2 个链接建立 (overview.md, index.md)
- jsonl: +1 条 (static_index.jsonl)

## [2026-06-03] auto | Phase 3: 全量lint与完成总结
- 总批次: 100 (B1-B90 + B91-B100)
- 总页面: 57
- 覆盖类别: guide/practice(1) + guide/api/concepts(1) + guide/api(44) + guide/concepts(2) + guide/engineering(3) + guide/toolchain(1) + operators/nn(2) + patterns(1) + sources(1)
- JSONL条目: 57 条 (static_index.jsonl)
- overview.md 待最终更新

## [2026-06-03] lint | Phase 3 --quick 检查(B91-B100后)
- 死链 5, 孤页 14, 标签不一致 0, 陈旧 0, 矛盾 0
- Frontmatter 完整: 57/57 (100%)
- JSONL 条目: 57 条 (1 条格式错误已修复: line 6拼接)
- 死链已修复: ascendc_ingestion_summary 3条wiki/路径→正确路径, operators 2条目录引用→具体页面引用
- 14孤页待后续维护添加入链

## [2026-06-03] ingest | B101 HelloWorld核函数直调入门
- data_type: static
- domain: ascendc
- knowledge_class: guide/practice
- 创建: wiki/static/ascendc/guide/practice/hello_world_kernel_call.md
- 交叉引用: 4 个链接建立 (quick_start_overview, hardware_and_programming_model, vector_add_end_to_end, operator_compilation_invocation)
- jsonl: +1 条 (static_index.jsonl)

## [2026-06-03] ingest | B103 Matmul算子编程实战
- data_type: static
- domain: ascendc
- knowledge_class: guide/practice
- 创建: wiki/static/ascendc/guide/practice/matmul_programming.md
- 交叉引用: 5 个链接建立 (high_compute, tiling_and_dataflow, vector_add_end_to_end, fusion_operator_practice, nn_core_operators)
- jsonl: +1 条 (static_index.jsonl)
- data_type: static
- domain: ascendc
- knowledge_class: guide/practice
- 创建: wiki/static/ascendc/guide/practice/vector_add_end_to_end.md
- 交叉引用: 8 个链接建立 (data_copy, vector_arithmetic_binary, hardware_and_programming_model, tiling_and_dataflow, simt_core, c_api_overview, hello_world_kernel_call, computing_patterns, c_api_scalar_cube_datamove)
- jsonl: +1 条 (static_index.jsonl)

## [2026-06-03] ingest | B104 融合算子实战
- data_type: static
- domain: ascendc
- knowledge_class: guide/practice
- 创建: wiki/static/ascendc/guide/practice/fusion_operator_practice.md
- 交叉引用: 6 个链接建立 (matmul_programming, tiling_and_dataflow, simt_programming_practice, computing_patterns, attention_and_grouped_matmul, optimization_patterns)
- jsonl: +1 条 (static_index.jsonl)

## [2026-06-03] ingest | B105 双缓冲流水线与Tiling策略实战
- data_type: static
- domain: ascendc
- knowledge_class: guide/practice
- 创建: wiki/static/ascendc/guide/practice/double_buffer_tiling_practice.md
- 交叉引用: 5 个链接建立 (vector_add_end_to_end, tiling_and_dataflow, api_development_workflow, computing_patterns, optimization_patterns)
- jsonl: +1 条 (static_index.jsonl)

## [2026-06-03] ingest | B106 SIMT编程实战
- data_type: static
- domain: ascendc
- knowledge_class: guide/practice
- 创建: wiki/static/ascendc/guide/practice/simt_programming_practice.md
- 交叉引用: 5 个链接建立 (simt_core, simt_math, vector_add_end_to_end, fusion_operator_practice, hardware_and_programming_model)
- jsonl: +1 条 (static_index.jsonl)

## [2026-06-03] ingest | B107 算子编译打包与调用实战
- data_type: static
- domain: ascendc
- knowledge_class: guide/engineering
- 创建: wiki/static/ascendc/guide/engineering/operator_compilation_invocation.md
- 交叉引用: 5 个链接建立 (hello_world_kernel_call, project_structure, api_development_workflow, framework_integration, double_buffer_tiling_practice)
- jsonl: +1 条 (static_index.jsonl)

## [2026-06-03] ingest | B108 框架适配实操
- data_type: static
- domain: ascendc
- knowledge_class: guide/engineering
- 创建: wiki/static/ascendc/guide/engineering/framework_integration.md
- 交叉引用: 3 个链接建立 (operator_compilation_invocation, project_structure, vector_add_end_to_end)
- jsonl: +1 条 (static_index.jsonl)

## [2026-06-03] ingest | B109 调测工具实操
- data_type: static
- domain: ascendc
- knowledge_class: guide/toolchain
- 创建: wiki/static/ascendc/guide/toolchain/debug_tools_practice.md
- 交叉引用: 4 个链接建立 (debug_and_profiling, simt_programming_practice, optimization_patterns, testing_and_code_style)
- jsonl: +1 条 (static_index.jsonl)

## [2026-06-03] ingest | B110 数学运算算子示例集
- data_type: static
- domain: ascendc
- knowledge_class: operators/math
- 创建: wiki/static/ascendc/operators/math/math_operator_examples.md
- 交叉引用: 5 个链接建立 (vector_add_end_to_end, tensor_api, utils_traits, fusion_operator_practice, attention_and_grouped_matmul)
- jsonl: +1 条 (static_index.jsonl)

## [2026-06-03] ingest | B111 Transformer核心算子
- data_type: static
- domain: ascendc
- knowledge_class: operators/transformer
- 创建: wiki/static/ascendc/operators/transformer/attention_and_grouped_matmul.md
- 交叉引用: 6 个链接建立 (matmul_programming, fusion_operator_practice, nn_core_operators, math_operator_examples, computing_patterns, optimization_patterns)
- jsonl: +1 条 (static_index.jsonl)

## [2026-06-03] ingest | B112 性能优化模式
- data_type: static
- domain: ascendc
- knowledge_class: patterns
- 创建: wiki/static/ascendc/patterns/optimization_patterns.md
- 交叉引用: 5 个链接建立 (double_buffer_tiling_practice, fusion_operator_practice, debug_tools_practice, attention_and_grouped_matmul, computing_patterns)
- jsonl: +1 条 (static_index.jsonl)

## [2026-06-03] ingest | B113 架构兼容迁移
- data_type: static
- domain: ascendc
- knowledge_class: patterns
- 创建: wiki/static/ascendc/patterns/compatibility_migration.md
- 交叉引用: 5 个链接建立 (simt_programming_practice, fusion_operator_practice, computing_patterns, optimization_patterns, matmul_programming)
- jsonl: +1 条 (static_index.jsonl)

## [2026-06-03] lint | --quick 检查 (B101-B113)
- 死链 12(raw/路径不匹配→已修正), 孤页 1(B113→已添加入链), wiki死链 0
- 覆盖率: 100% (70/70)
- JSONL 缺口: 0 / 0
- 缺少日期: 0 页
- 修复: B111 softmax路径→01_activation/softmaxflashv2/v3, B112 vf_optimization→04_memory_access_practices/bank_conflict/optimize_datacopy, B113 compatibility扁平化→data_copy_l1togm_950/fill_950/matmul_s4_950/scatter; B113入链已添加至computing_patterns.md

## [2026-06-03] ingest | B114 C API UB层矢量算术/融合/比较/逻辑运算
- data_type: static
- domain: ascendc
- knowledge_class: guide/api
- 创建: wiki/static/ascendc/guide/api/c_api_vector_compute_arith_fused_cmp_logic.md
- 交叉引用: 7 个链接建立 (c_api_overview, c_api_reg_vector_arith_cmp_logic, c_api_reg_vector_cast_reduce_special, c_api_vector_compute_cast_reduce_manip, c_api_vector_compute_mask_sort_dequant_format, c_api_scalar_cube_datamove, c_api_infra)
- jsonl: +1 条 (static_index.jsonl)

## [2026-06-03] ingest | B115 C API UB层类型转换/规约/数据操作
- data_type: static
- domain: ascendc
- knowledge_class: guide/api
- 创建: wiki/static/ascendc/guide/api/c_api_vector_compute_cast_reduce_manip.md
- 交叉引用: 5 个链接建立 (c_api_overview, c_api_reg_vector_cast_reduce_special, c_api_vector_compute_arith_fused_cmp_logic, c_api_vector_compute_mask_sort_dequant_format, c_api_scalar_cube_datamove)
- jsonl: +1 条 (static_index.jsonl)

## [2026-06-03] ingest | B116 C API UB层Mask控制/排序/反量化/格式转换
- data_type: static
- domain: ascendc
- knowledge_class: guide/api
- 创建: wiki/static/ascendc/guide/api/c_api_vector_compute_mask_sort_dequant_format.md
- 交叉引用: 6 个链接建立 (c_api_overview, c_api_vector_compute_arith_fused_cmp_logic, c_api_vector_compute_cast_reduce_manip, c_api_reg_vector_cast_reduce_special, c_api_infra, c_api_reg_load_store)
- jsonl: +1 条 (static_index.jsonl)

## [2026-06-03] lint | --quick 检查 (B114-B116)
- 死链 0, 孤页 0, wiki死链 0, raw死链 0
- 覆盖率: 100% (73/73)
- JSONL parity: 3/3 ✅, index.md 3/3 ✅
- Frontmatter 3/3 ✅

## [2026-06-03] ingest | B117-B121 基础API归约/变换/填充/掩码/补充（5模块拆分摄入）
- data_type: static
- domain: ascendc
- knowledge_class: guide/api
- 创建: 5个wiki页面
  - B117: vector_reduce.md (ReduceMax/Min/Sum/WholeReduceMax/Min/Sum/BlockReduceMax/Min/Sum/PairReduceSum/RepeatReduceSum)
  - B118: vector_data_transform.md (Transpose/TransDataTo5HD/Gather)
  - B119: vector_data_fill.md (Duplicate/Brcb/CreateVecIndex)
  - B120: vector_mask_control.md (SetMaskCount/SetMaskNorm/SetVectorMask/ResetMask/SetDeqScale)
  - B121: basic_api_supplement.md (InitDetermineComputeWorkspace/WaitPreBlock/NotifyNextBlock/SetNextTaskStart/WaitPreTaskEnd/ascendc_assert/GmAlloc/GmFree/ICPU_RUN_KF/SetKernelMode/GetRuntimeUBSize/TRACE_START/TRACE_STOP)
- 交叉引用: 15 个链接建立 (与 high_reduce, high_transform, vector_fusion, vector_cast, data_copy, sync_control, resource_memory, cache_sysvar, vector_arithmetic_scalar 等互引)
- jsonl: +5 条 (static_index.jsonl)
- 备注: 原supplements.md将B117-B121合并为一页，违反SCHEMA"禁止将多个独立模块简单概括到1个页面"规则，现已拆分为5个独立模块页面

## [2026-06-03] ingest | B122-B155 model 领域全量摄入（cann-recipes-infer/docs/ 35 源文件 → 34 wiki 页面）
- data_type: static
- domain: model
- 源文件数: 35 (agent/1 + cann/1 + common/3 + design/5 + models/25)
- 创建: 34 个 wiki 页面
  - B122: framework/executor_framework.md (Executor框架架构)
  - B123: framework/paged_kv_cache.md (Paged KV Cache管理)
  - B124: framework/pd_disagg_inference.md (PD分离推理架构)
  - B125: framework/inference_config.md (InferenceConfig配置体系)
  - B126: framework/npu_graph_mode.md (NPU图模式优化)
  - B127: modules/mtp_execution.md (MTP执行机制)
  - B128: modules/mm_inference_pipeline.md (多模态推理管线)
  - B129: kernels/ascendc_v32_exp_operators.md (AscendC融合算子V3.2-Exp)
  - B130: kernels/pypto_v32_exp_operators.md (PyPTO融合算子V3.2-Exp)
  - B131: kernels/tilelang_v32_exp_operators.md (TileLang融合算子V3.2-Exp)
  - B132: kernels/ascendc_v4_operators.md (AscendC融合算子V4)
  - B133: kernels/pypto_v4_operators.md (PyPTO融合算子V4)
  - B134: kernels/tilelang_v4_operators.md (TileLang融合算子V4)
  - B135: kernels/mhc_fusion_operators.md (mHC融合算子V4)
  - B136: parallelism/online_split_weight.md (权重在线切分)
  - B137: parallelism/cann_shmem.md (CANN SHMEM编程)
  - B138: parallelism/r1_prefill_parallel.md (DeepSeek-R1 Prefill并行)
  - B139: technique/autofuse.md (AutoFuse算子自动融合)
  - B140: technique/agent_skill_design.md (NPU Agent Skills设计)
  - B141: models/r1_decode_optimization.md (DeepSeek-R1 Decode优化)
  - B142: models/v32_exp_inference.md (DeepSeek-V3.2-Exp推理)
  - B143: models/v4_inference.md (DeepSeek-V4推理)
  - B144: models/qwen_dense_optimization.md (Qwen Dense优化)
  - B145: models/qwen3_moe_optimization.md (Qwen3-MoE优化)
  - B146: models/qwen3_next_optimization.md (Qwen3-Next优化)
  - B147: models/kimi_k2_inference.md (Kimi-K2-Thinking推理)
  - B148: models/longcat_flash_optimization.md (LongCat-Flash优化)
  - B149: models/gpt_oss_optimization.md (GPT-OSS优化)
  - B150: models/hunyuan_video_optimization.md (Hunyuan-Video优化)
  - B151: models/hunyuan_image_optimization.md (Hunyuan-Image-3.0优化)
  - B152: models/wan22_i2v_optimization.md (Wan2.2-I2V优化)
  - B153: models/sana_video_optimization.md (SANA-Video优化)
  - B154: models/hstu_optimization.md (HSTU优化)
  - B155: models/infer_optimization_overview.md (NPU推理优化总览)
- 知识类别分布: framework(5) + modules(2) + kernels(7) + parallelism(3) + technique(2) + models(15)
- jsonl: +34 条 (static_index.jsonl), 总计 112 条
- index.md: model 领域 34 条目已更新
- 交叉引用: framework→modules/kernels/parallelism/models 互引已建立
- 备注: model领域归纳规则按技术维度归类不按模型名细分, 35源文件→34页面(MTP设计+模型适配指南合并为1页)

## [2026-06-03] ingest | B156-B183 model 领域扩展摄入（28 新增 wiki 页面）
- data_type: static
- domain: model
- 创建: 28 个 wiki 页面
  - B156: models/r1_deployment_guide.md (DeepSeek-R1 部署指南)
  - B157: models/v32_exp_deployment_guide.md (DeepSeek-V3.2-Exp 部署指南)
  - B158: models/v4_deployment_guide.md (DeepSeek-V4 部署指南)
  - B159: models/v4_flash_tilelang_autofuse.md (DeepSeek-V4-Flash TileLang+AutoFuse)
  - B160: models/qwen_dense_deployment_guide.md (Qwen Dense 部署指南)
  - B161: models/qwen3_moe_deployment_guide.md (Qwen3-MoE 部署指南)
  - B162: models/qwen3_moe_sglang_inference.md (Qwen3-MoE sglang推理)
  - B163: models/qwen3_next_deployment_guide.md (Qwen3-Next 部署指南)
  - B164: models/kimi_k2_deployment_guide.md (Kimi-K2-Thinking 部署指南)
  - B165: models/longcat_flash_deployment_guide.md (LongCat-Flash 部署指南)
  - B166: models/longcat_flash_lite_inference.md (LongCat-Flash-Lite推理)
  - B167: models/gpt_oss_deployment_guide.md (GPT-OSS 部署指南)
  - B168: models/hunyuan_video_deployment_guide.md (HunyuanVideo 部署指南)
  - B169: models/hunyuan_image_deployment_guide.md (HunyuanImage-3.0 部署指南)
  - B170: models/wan22_i2v_deployment_guide.md (Wan2.2-I2V 部署指南)
  - B171: models/sana_video_deployment_guide.md (SANA-Video 部署指南)
  - B172: models/hstu_deployment_guide.md (HSTU 部署指南)
  - B173: models/hy3_preview_inference.md (Hy3-preview推理)
  - B174: models/gemma4_a4b_inference.md (Gemma-4-26B-A4B推理)
  - B175: models/glm_5_inference.md (GLM-5推理)
  - B176: models/llada2_sglang_inference.md (LLaDA2.x sglang推理)
  - B177: models/pangu_7b_inference.md (PanGu-7B推理)
  - B178: kernels/qwen3_next_npu_ops_transformer_ext.md (Qwen3-Next NPU融合算子扩展)
  - B179: technique/hy3_preview_optimization_report.md (Hy3-preview优化过程报告)
  - B180: technique/longcat_flash_lite_tp_optimization_report.md (LongCat-Flash-Lite TP优化报告)
  - B181: technique/longcat_flash_lite_ep_optimization_report.md (LongCat-Flash-Lite EP优化报告)
  - B182: technique/gemma4_a4b_optimization_report.md (Gemma-4-26B-A4B优化报告)
  - B183: framework/model_yaml_config_params.md (模型YAML配置参数集)
- 知识类别分布: models(22) + kernels(1) + technique(4) + framework(1)
- jsonl: +28 条 (static_index.jsonl), 总计 140 条
- index.md: model 领域 28 条目已更新

## [2026-06-08] lint | 路径修复: concepts 目录归位
- 问题: basic_data_structures.md 错误放在 guide/api/concepts/ 下，按 SCHEMA.md 应属 guide/concepts/
- 操作: 文件移动 + ID/路径/交叉引用全量更新
- 移动: wiki/static/ascendc/guide/api/concepts/basic_data_structures.md → wiki/static/ascendc/guide/concepts/basic_data_structures.md
- ID变更: wiki_static_ascendc_guide_api_concepts_basic_data_structures → wiki_static_ascendc_guide_concepts_basic_data_structures
- 交叉引用更新: 22 处 (18 wiki页面 + index.md + overview.md + log.md + static_index.jsonl)
- jsonl: ~1 条更新 (ID + content_path)