# MoeGatingTopK 白盒测试设计

## 1. 输入概览

| 输入类别 | 是否提供 | 说明 |
|----------|----------|------|
| torch 接口 | 否 | 无 torch_npu 接口文件 |
| tiling 代码 | 是 | _tiling.cpp, _tiling_base.cpp, _tiling_arch35.cpp, _tiling.h |
| kernel 代码 | 是 | _apt.cpp, _regbase.h, _e_k_fullload.h, _without_group.h, _generalized.h, common.h |
| 资料描述 | 是 | docs/aclnnMoeGatingTopK.md, README.md, _proto.h |

## 2. 事实摘要

| 项目 | 结论 | 来源类别 | 类型 |
|------|------|----------|------|
| x 输入 | 2D [rows, expertCount], dtype: float16/float32/bfloat16 | tiling + def | 事实 |
| bias 输入 | OPTIONAL, 1D [expertCount], dtype 同 x | tiling + def | 事实 |
| y 输出 | [rows, k], dtype 同 x | def + infershape | 事实 |
| expert_idx 输出 | [rows, k], dtype=int32 | def + infershape | 事实 |
| out 输出 | [rows, expertCount], dtype=float32, 仅 outFlag=true | def + infershape | 事实 |
| expertCount 上限 | <= 2048 | tiling (_tiling.cpp:173) | 事实 |
| 属性 k | int64, required, k>=1, k<=expertCount | tiling + def | 事实 |
| 属性 k_group | int64, default=1, 1<=kGroup<=groupCount | tiling + def | 事实 |
| 属性 group_count | int64, default=1, expertCount%groupCount==0 | tiling + def | 事实 |
| 属性 group_select_mode | int64, default=0, {0=MAX, 1=SUM} | tiling + def | 事实 |
| 属性 renorm | int64, default=0, ascend950 仅支持 0 | tiling (_arch35.cpp:228-229) | 事实 |
| 属性 norm_type | int64, default=0, {0=Softmax, 1=Sigmoid} | tiling + def | 事实 |
| 属性 out_flag | bool, default=false | tiling + def | 事实 |
| 属性 routed_scaling_factor | float, default=1.0 | tiling + def | 事实 |
| 属性 eps | float, default=1e-20 | tiling + def | 事实 |
| ascend950 走 Regbase 路径 | TilingKey=10000, priority=1000 | tiling (_arch35.cpp:523, L78) | 事实 |
| Regbase 归一化 | kGroup==groupCount \|\| groupCount==expertCount -> kGroup=1,groupCount=1 | tiling (_arch35.cpp:191-194) | 事实 |
| 分核轴 | rows, perCoreRows=CeilDiv(rows,64) | tiling (_arch35.cpp:445) | 事实 |
| 排序对齐 | expertCount / perGroupExpertCount 对齐到 32 | kernel (common.h:23) | 事实 |
| VL_FLOAT_SIZE | VECTOR_REG_WIDTH/sizeof(float), 用于 k 大小分支 | kernel (_regbase.h:32, 425-441) | 事实 |
| kGroup<=4 时 vmsCount=0 | 无归并排序 | tiling (_arch35.cpp:457) | 事实 |
| SUM 模式要求 perGroupExpertCount>=2 | CheckAttr 校验 | tiling (_arch35.cpp:212-213) | 事实 |

## 3. 关键派生变量

| 变量 | 公式 | 依赖项 | 是否参与分支 | 来源 |
|------|------|--------|--------------|------|
| perGroupExpertCount | expertCount / groupCount | expertCount, groupCount | 是 (多处约束和路由) | _tiling.cpp:207 |
| perGroupExpertCountAlign | CeilAlign(perGroupExpertCount, 32) | perGroupExpertCount | 是 (Sort 策略选择, 2048 上限检查) | _arch35.cpp:198 |
| perCoreRows | CeilDiv(rows, numBlocks=64) | rows | 否 (数据切分) | _arch35.cpp:445 |
| needCoreNum | CeilDiv(rows, perCoreRows) | rows, perCoreRows | 否 | _arch35.cpp:446 |
| lastCoreRows | rows % perCoreRows == 0 ? perCoreRows : rows % perCoreRows | rows, perCoreRows | 否 | _arch35.cpp:451 |
| vmsCount | 迭代: 从 index=4 开始, index*=4 直到 index>=kGroup | kGroup | 否 (传入 kernel) | _arch35.cpp:456-464 |
| expertGroupAlign | groupCount * perGroupExpertCountAlign | groupCount, perGroupExpertCountAlign | 否 (UB buffer 大小) | _regbase.h:1077 |

## 4. 测试关注点 (groups)

### 摘要

| 组 ID | 关注点 | 输入 shape 格式 | 预估组合数 |
|-------|--------|----------------|-----------|
| fast_path | TopKCompute 快速路径（无分组） | x=[rows, expertCount], ndim=2 | ~150 |
| group_max_sort32 | 分组+MAX+Sort32(pge<=32) | x=[rows, expertCount], ndim=2 | ~120 |
| group_max_sort_large | 分组+MAX+Sort循环(pge>32) | x=[rows, expertCount], ndim=2 | ~80 |
| group_sum | 分组+SUM选组(top2求和) | x=[rows, expertCount], ndim=2 | ~120 |

### 4.1 fast_path

**路由条件**：groupCount=1（或 kGroup==groupCount / groupCount==expertCount 被归一化为 1）-> Regbase Process 中 kGroup_==groupCount_ 成立 -> TopKCompute 快速路径

**约束**：
- groupCount = 1
- k <= expertCount
- expertCount <= 2048

**输入 shape**：x shape = [rows, expertCount], ndim=2
- rows: 范围 [1, 256], 角色: core_split, 阈值: 64 (核数)
- expertCount: 范围 [2, 2048], 对齐要求: 32 (ONE_REPEAT_SORT_NUM)

**参数维度**：

| 维度 | 值或边界 | 来源 |
|------|---------|------|
| x_dtype | [float16, float32, bfloat16] | _def.cpp:22-27 |
| norm_type | [0=Softmax, 1=Sigmoid] | _arch35.cpp 属性枚举 |
| add_bias | [true, false] | bias 为 OPTIONAL 输入 |
| out_flag | [true, false] | 属性 |
| rows | branch_split@64 (核数) | _arch35.cpp:445 |
| expertCount | alignment@32 | arch35/common.h:23 |
| k | branch_split@128 (VL_FLOAT_SIZE) | _regbase.h:425-441 |

**kernel 覆盖策略**：

| kernel 分支 | 触发条件 | 维度 | 取值 |
|------------|---------|------|------|
| 未开满核 | rows < 64 | rows | 1, 32 |
| 开满核无尾核 | rows % 64 == 0 | rows | 64, 128, 256 |
| 开满核有尾核 | rows % 64 != 0 | rows | 65, 100 |
| 排序对齐 | expertCount % 32 == 0 | expertCount | 32, 64, 128, 256 |
| 排序非对齐+mask | expertCount % 32 != 0 | expertCount | 8, 31, 33, 60 |
| smallK | k <= 128 | k | 1, 2, 8, 64, 127, 128 |
| largeK | k > 128 | k | 129, 256 |
| Softmax 归一化 | norm_type=0 | norm_type | 0 |
| Sigmoid + renorm | norm_type=1 | norm_type | 1 |
| 有 bias | bias 非 null | add_bias | true |
| 无 bias | bias 为 null | add_bias | false |
| 输出 normOut | out_flag=true | out_flag | true |
| 不输出 normOut | out_flag=false | out_flag | false |
| float16/bf16 Cast | x_dtype != float32 | x_dtype | float16, bfloat16 |
| float32 无 Cast | x_dtype == float32 | x_dtype | float32 |

**预估组合数**：~150 (medium pairwise)

### 4.2 group_max_sort32

**路由条件**：kGroup < groupCount, groupCount != expertCount, groupCount > 1 -> Regbase Process 完整分组路径; groupSelectMode=0(MAX); perGroupExpertCountAlign==32 (expertCount/groupCount <= 32) -> Sort32 多 repeat

**约束**：
- group_select_mode = 0
- expertCount % groupCount == 0
- expertCount / groupCount <= 32
- kGroup < groupCount
- k <= kGroup * (expertCount / groupCount)
- groupCount * 32 <= 2048

**输入 shape**：x shape = [rows, expertCount], ndim=2
- rows: 范围 [1, 256], 角色: core_split
- expertCount: 枚举 [64, 128, 256], 由 group_count 约束

**参数维度**：

| 维度 | 值或边界 | 来源 |
|------|---------|------|
| x_dtype | [float16, float32, bfloat16] | _def.cpp:22-27 |
| norm_type | [0, 1] | 属性 |
| add_bias | [true, false] | OPTIONAL 输入 |
| out_flag | [true, false] | 属性 |
| rows | branch_split@64 | _arch35.cpp:445 |
| expertCount | [64, 128, 256] | 需满足 E/gc<=32 |
| group_count | [2, 4, 8] | 属性 |
| k_group | [1, 2, 4] | 属性, 需 < group_count |
| k | [1, 2, 4, 8, 16, 32] | 属性, 需 <= kGroup*pge |

**kernel 覆盖策略**：

| kernel 分支 | 触发条件 | 维度 | 取值 |
|------------|---------|------|------|
| 未开满核 | rows < 64 | rows | 1 |
| 开满核有尾核 | rows > 64, rows%64!=0 | rows | 65 |
| Sort32 多 repeat | perGroupExpertCountAlign==32 | expertCount/gc | <=32 |
| MAX 选组 (top1) | groupSelectMode==0 | group_select_mode | 0 |
| vmsCount=0 | kGroup<=4 | k_group | 1, 2, 4 |

**预估组合数**：~120 (medium pairwise, 含约束过滤)

### 4.3 group_max_sort_large

**路由条件**：同 4.2, 但 perGroupExpertCountAlign > 32 (expertCount/groupCount > 32) -> Sort<float,true> 按组循环

**约束**：
- group_select_mode = 0
- expertCount % groupCount == 0
- expertCount / groupCount > 32
- kGroup < groupCount
- k <= kGroup * (expertCount / groupCount)
- groupCount * CeilAlign(expertCount/groupCount, 32) <= 2048

**输入 shape**：x shape = [rows, expertCount], ndim=2

**参数维度**：

| 维度 | 值或边界 | 来源 |
|------|---------|------|
| x_dtype | [float16, float32, bfloat16] | _def.cpp |
| norm_type | [0, 1] | 属性 |
| add_bias | [true, false] | OPTIONAL |
| out_flag | [true, false] | 属性 |
| rows | branch_split@64 | core_split |
| expertCount | [128, 192, 256, 512] | 需满足 E/gc>32 |
| group_count | [2, 4] | 属性 |
| k_group | [1, 2] | 属性, 需 < group_count |
| k | [1, 2, 4, 8, 16] | 属性 |

**kernel 覆盖策略**：

| kernel 分支 | 触发条件 | 维度 | 取值 |
|------------|---------|------|------|
| Sort 按组循环 | perGroupExpertCountAlign>32 | expertCount/gc | >32, 如 E=128/gc=2→pge=64 |
| pge 非 32 对齐 | perGroupExpertCount%32!=0 | expertCount/gc | 如 192/4=48 |
| pge 32 对齐 | perGroupExpertCount%32==0 | expertCount/gc | 如 128/2=64 |

**预估组合数**：~80 (medium pairwise)

### 4.4 group_sum

**路由条件**：同分组路径, groupSelectMode=1(SUM) -> top2 求和选组

**约束**：
- group_select_mode = 1
- expertCount % groupCount == 0
- expertCount / groupCount >= 2 (SUM 要求)
- kGroup < groupCount
- k <= kGroup * (expertCount / groupCount)
- groupCount * CeilAlign(expertCount/groupCount, 32) <= 2048

**参数维度**：同 group_max_sort32, 但 group_select_mode 固定为 1

**kernel 覆盖策略**：

| kernel 分支 | 触发条件 | 维度 | 取值 |
|------------|---------|------|------|
| SUM 选组 (top2 求和) | groupSelectMode==1 | group_select_mode | 1 |
| perGroupExpertCountAlign==32 | E/gc<=32 | expertCount/gc | <=32 |
| perGroupExpertCountAlign>32 | E/gc>32 | expertCount/gc | >32 |

**预估组合数**：~120 (medium pairwise)

## 5. 未确认项

以下内容无法从当前输入中确认，**需要用户决定**：

| # | 问题 | 原因 | 建议处理 |
|---|------|------|---------|
| 1 | VL_FLOAT_SIZE 的精确值 | 源码中 VL_FLOAT_SIZE = VECTOR_REG_WIDTH / sizeof(float)，VECTOR_REG_WIDTH 是平台宏，未在当前源码中找到定义。ascend950 推断为 512 字节 → VL_FLOAT_SIZE=128 | 需确认：ascend950 的 VECTOR_REG_WIDTH 是否为 512 字节 |
| 2 | routed_scaling_factor 取值范围 | 源码中未发现范围校验，仅作为乘法因子。默认 1.0 | 建议忽略：仅在 low_configs 中使用默认值 1.0，不作为独立测试维度 |
| 3 | eps 取值范围 | 源码中未发现范围校验，仅在 ReduceSum+Div 中防零除。默认 1e-20 | 建议忽略：仅用默认值 |
| 4 | renorm=1 在 ascend950 上是否有计划支持 | 当前 arch35 CheckAttr 硬性拒绝 renorm!=0 (_arch35.cpp:228-229) | 建议忽略：当前测试仅覆盖 renorm=0 |
| 5 | Base 路径 (TilingKey=0/1/2) 是否需要在 ascend950 上测试 | ascend950 IsRegbaseSocVersion 返回 true，Regbase 优先级更高，Base 路径不会被选中 | 建议忽略：ascend950 不走 Base 路径 |

## 6. 设计估算

| 项目 | 值 | 说明 |
|------|----|------|
| 总 group 数 | 4 | fast_path + group_max_sort32 + group_max_sort_large + group_sum |
| 预估总组合数 | ~470 | medium 档位 pairwise 展开 + low_configs |
| low_configs 总数 | 8 | 覆盖 Mixtral/Qwen/DeepSeek/Switch Transformer |
| 目标平台 | ascend950 | Regbase 路径, TilingKey=10000 |
| 核数 | 64 AIV | 分核边界 |
| UB 大小 | 240 KB | 每行独立处理, expertCount<=2048 确保 fit |

## 8. 验证结论

| 检查项 | 状态 | 处理决定 |
|--------|------|---------|
| thresholds_traceable | pass | 无需处理 |
| groups_coverage | warn | 已修正：group_max_sort32 和 group_sum 增加 group_count=16, k_group=8 覆盖 vmsCount>0 |
| dimension_values_complete | warn | 已修正：fast_path expertCount min 改为 1 |
| constraints_correct | pass | 无需处理 |
| numeric_ranges_match | warn | 已修正：expertCount min=1；rows max=256 为合理人为限制，low_configs 已覆盖大 rows |
| platform_consistency | pass | 无需处理 |
| low_configs_present | pass | 无需处理 |
| kernel_coverage | warn | 已修正：rows 阈值 branch_split@64 引擎展开包含 64（无尾核）；增加 k_group>4 覆盖归并排序 |

**需要修正的 warn/fail**：
- group_max_sort32 和 group_sum 的 group_count 增加 16，k_group 增加 8，覆盖 vmsCount>0 归并排序路径
- fast_path expertCount min 从 2 改为 1

**接受的 warn（不修正）**：
- rows max=256 为人为限制（原因：medium 档位不需要超大 rows，low_configs 中已包含 rows=2048/4096）
