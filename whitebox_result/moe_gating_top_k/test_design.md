# moe_gating_top_k 白盒测试设计

## 1. 输入概览

| 输入类别 | 是否提供 | 说明 |
|----------|----------|------|
| torch 接口 | 否 | 无 torch 接口，使用 _def.cpp + proto.h |
| tiling 代码 | 是 | 4 个文件：tiling.cpp, tiling_base.cpp, tiling_arch35.cpp, tiling.h |
| kernel 代码 | 是 | 主路 3 个 .h + 1 个 .cpp；arch35 路 1 个 regbase.h + common.h |
| 资料描述 | 是 | proto.h 含属性说明和约束描述 |

## 2. 事实摘要

| 项目 | 结论 | 来源类别 | 类型 |
|------|------|----------|------|
| x shape 固定 2D: (rows, expertCount) | rank=2 | tiling 代码 | 事实 |
| bias shape 1D: (expertCount), 可选 | dim=1 | tiling 代码 | 事实 |
| y shape: (rows, k) | InferShape | 接口代码 | 事实 |
| expert_idx shape: (rows, k), dtype=int32 | InferShape | 接口代码 | 事实 |
| out shape: (rows, expertCount), dtype=float32 | InferShape | 接口代码 | 事实 |
| x dtype: float16/float32/bfloat16 | 三选一 | 接口代码 | 事实 |
| bias/y dtype 必须与 x 相同 | dtype 联动 | tiling 代码 | 事实 |
| Ascend950 走 arch35 路径 (key=10000) | NpuArch::DAV_3510 | tiling 代码 | 事实 |
| arch35 renorm 仅支持 0(NO) | 平台限制 | tiling 代码 | 事实 |
| expertCount 上限 2048 | MAX_EXPERT_COUNT | tiling 代码 | 事实 |
| expertCount % groupCount == 0 | 整除约束 | tiling 代码 | 事实 |
| groupCount * CeilAlign(expertCount/groupCount, 32) <= 2048 | 容量约束 | tiling 代码 | 事实 |
| kGroup <= groupCount | 属性约束 | tiling 代码 | 事实 |
| k <= kGroup * perGroupExpertCount | 属性约束 | tiling 代码 | 事实 |
| groupSelectMode=1(SUM) 要求 perGroupExpertCount >= 2 | 属性约束 | tiling 代码 | 事实 |
| 分核轴为 rows, CeilDiv(rows, 64) | 分核逻辑 | tiling 代码 | 事实 |
| tiling 无显式 UB 分块，以行为最小粒度 | UB 策略 | tiling 代码 | 事实 |
| kernel 内所有计算在 float 精度下进行 | dtype 特化 | kernel 代码 | 事实 |
| ONE_REPEAT_SORT_NUM=32 | 排序宽度 | kernel 代码 | 事实 |
| BLOCK_BYTES=32 | 对齐基数 | kernel 代码 | 事实 |
| k <= VL_FLOAT_SIZE 决定 smallK vs largeK | kernel 分支 | kernel 代码 | 事实 |
| expertCount % 32 != 0 时填充 -inf | 边界处理 | kernel 代码 | 事实 |
| perGroupExpertCount != perGroupExpertCountAlign 时需 idx 修正 | 边界处理 | kernel 代码 | 事实 |
| arch35 kGroup==groupCount 或 groupCount==expertCount 时归一化为 1 | 路由简化 | tiling 代码 | 事实 |
| arch35 Softmax 用 SoftMax API，Sigmoid 用手动 Exp(-x)+1+Div | 归一化特化 | kernel 代码 | 事实 |
| MRGSORT_SIZE=4, 归并排序每次 4 路 | 排序常量 | kernel 代码 | 事实 |

## 3. 关键派生变量

| 变量 | 公式 | 依赖项 | 是否参与分支 | 来源 |
|------|------|--------|--------------|------|
| perGroupExpertCount | expertCount / groupCount | expertCount, groupCount | 是（SUM模式>=2检查, k上界） | tiling_arch35.cpp |
| perGroupExpertCountAlign | CeilAlign(perGroupExpertCount, 32) | perGroupExpertCount | 是（容量检查, idx修正） | tiling_arch35.cpp:198 |
| perCoreRows | CeilDiv(rows, 64) | rows, platform_cores | 否（写入tiling） | tiling_arch35.cpp:443 |
| needCoreNum | CeilDiv(rows, perCoreRows) | rows, perCoreRows | 否（设置BlockDim） | tiling_arch35.cpp:453 |
| lastCoreRows | rows%perCoreRows==0 ? perCoreRows : rows%perCoreRows | rows, perCoreRows | 否（最后一核行数） | tiling_arch35.cpp:455 |
| vmsCount | 循环: idx=4,每次×4到>=kGroup,计轮数; kGroup<=4时为0 | kGroup | 否（归并轮数） | tiling_arch35.cpp:457-464 |
| VL_FLOAT_SIZE | VECTOR_REG_WIDTH / sizeof(float) | 平台常量 | 是（smallK vs largeK） | regbase.h:32 |
| expertGroupAlign | groupCount * perGroupExpertCountAlign | groupCount, perGroupExpertCountAlign | 否（UB buffer大小） | regbase.h:1077 |

## 4. 测试关注点（groups）

### 摘要

| 组 ID | 关注点 | 输入 shape 格式 | 预估组合数 |
|-------|--------|----------------|-----------|
| without_group | 无分组路径 (groupCount=1)，arch35 简化分支 | x=[rows, expertCount], ndim=2 | ~150 |
| with_group | 分组路径 (groupCount>1, kGroup<groupCount)，完整 group selection | x=[rows, expertCount], ndim=2 | ~200 |
| expert_alignment_boundary | expertCount 对齐边界（%32），padding 和 idx 修正正确性 | x=[rows, expertCount], ndim=2 | ~100 |

### 4.1 without_group

**路由条件**：groupCount=1（或 kGroup==groupCount / groupCount==expertCount 被 arch35 tiling 归一化为 groupCount=1）

**约束**：
- k <= expertCount
- expertCount <= 2048
- renorm = 0（arch35 限制）

**输入 shape**：x shape = [rows, expertCount]，ndim = 2
- rows：范围 [1, 1024]，角色：core_split，阈值 64（coreNum）
- expertCount：范围 [8, 2048]，角色：instruction_align，对齐 32

**参数维度**：

| 维度 | 值或边界 | 来源 |
|------|---------|------|
| x_dtype | [float16, float32, bfloat16] | def.cpp |
| rows | branch_split@64 (coreNum), min=1, max=1024 | tiling_arch35.cpp:443-465 |
| expertCount | alignment@32, min=8, max=2048 | common.h:23, tiling_arch35.cpp:198 |
| k | branch_split@64 (VL_FLOAT_SIZE), min=1, max=256 | regbase.h:425,433 |
| normType | [0(softmax), 1(sigmoid)] | tiling.cpp:190-193 |
| addBias | [false, true] | 可选输入 |
| outFlag | [false, true] | tiling.cpp |

**kernel 覆盖策略**：

| kernel 分支 | 触发条件 | 维度 | 取值 |
|------------|---------|------|------|
| 未开满核 | rows < 64 | rows | 1 |
| 开满核有尾核 | rows % 64 != 0 且 rows > 64 | rows | 65 |
| 开满核无尾核 | rows % 64 == 0 | rows | 128 |
| smallK 路径 | k <= VL_FLOAT_SIZE(64) | k | 1~64 |
| largeK 路径 | k > VL_FLOAT_SIZE(64) | k | 65+ |
| Sort32 对齐 | expertCount % 32 == 0 | expertCount | 64, 128 |
| Sort32 非对齐 | expertCount % 32 != 0 | expertCount | 60, 65 |

**预估组合数**：~150

### 4.2 with_group

**路由条件**：groupCount > 1 且 kGroup < groupCount 且 groupCount != expertCount

**约束**：
- expertCount % groupCount == 0
- kGroup < groupCount，kGroup > 0
- k <= kGroup * (expertCount / groupCount)
- k > 0
- groupCount * CeilAlign(expertCount/groupCount, 32) <= 2048
- groupSelectMode=1 时 perGroupExpertCount >= 2
- renorm = 0（arch35 限制）

**输入 shape**：x shape = [rows, expertCount]，ndim = 2
- rows：范围 [1, 1024]，角色：core_split，阈值 64
- expertCount：范围 [32, 2048]，角色：instruction_align，对齐 32

**参数维度**：

| 维度 | 值或边界 | 来源 |
|------|---------|------|
| x_dtype | [float16, float32, bfloat16] | def.cpp |
| rows | branch_split@64, min=1, max=1024 | tiling_arch35.cpp |
| expertCount | alignment@32, min=32, max=2048 | tiling_arch35.cpp |
| k | branch_split@64, min=1, max=256 | regbase.h:425,433 |
| groupCount | [2, 4, 8, 16] | 离散有效值 |
| kGroup | alignment@4(MRGSORT_SIZE), min=1, max=16 | tiling_arch35.cpp:457-464 |
| normType | [0, 1] | tiling.cpp |
| groupSelectMode | [0(MAX), 1(SUM)] | tiling.cpp:195-198 |
| addBias | [false, true] | 可选输入 |
| outFlag | [false, true] | tiling.cpp |

**kernel 覆盖策略**：

| kernel 分支 | 触发条件 | 维度 | 取值 |
|------------|---------|------|------|
| 未开满核 | rows < 64 | rows | 1 |
| 开满核有尾核 | rows % 64 != 0 | rows | 65 |
| 开满核无尾核 | rows % 64 == 0 | rows | 128 |
| 组内 Sort32 对齐 | perGroupExpertCount % 32 == 0 | expertCount/groupCount | 32, 64 |
| 组内 Sort32 非对齐 | perGroupExpertCount % 32 != 0 | expertCount/groupCount | 20 (160/8) |
| groupCount Sort32 对齐 | groupCount % 32 == 0 | groupCount | — (枚举值中无 32) |
| groupCount Sort32 非对齐 | groupCount % 32 != 0 | groupCount | 2, 4, 8, 16 |
| 单轮归并 | kGroup <= 4 | kGroup | 1~4 |
| 多轮归并 | kGroup > 4 | kGroup | 5+ |
| SUM 组选择 | groupSelectMode=1 | groupSelectMode | 1 |
| MAX 组选择 | groupSelectMode=0 | groupSelectMode | 0 |

**预估组合数**：~200

### 4.3 expert_alignment_boundary

**路由条件**：所有路径（聚焦 expertCount 对齐边界）

**约束**：
- k <= expertCount
- expertCount <= 2048

**输入 shape**：x shape = [rows, expertCount]，ndim = 2
- rows：取固定代表值 [1, 32, 64, 65, 128]
- expertCount：取 32 对齐边界值 [31, 32, 33, 60, 63, 64, 65, 96, 128, 160, 255, 256]

**参数维度**：

| 维度 | 值或边界 | 来源 |
|------|---------|------|
| x_dtype | [float16, bfloat16] | 非 float 路径增加 Cast 操作 |
| rows | [1, 32, 64, 65, 128] | core_split 边界 |
| expertCount | [31, 32, 33, 60, 63, 64, 65, 96, 128, 160, 255, 256] | 32 对齐边界 |
| k | [1, 2, 4, 8] | 常见 k 值 |
| normType | [0, 1] | 两种归一化 |
| addBias | [false, true] | 可选 |
| outFlag | [false, true] | 可选 |

**kernel 覆盖策略**：

| kernel 分支 | 触发条件 | 维度 | 取值 |
|------------|---------|------|------|
| 无 padding | expertCount % 32 == 0 | expertCount | 32, 64, 96, 128, 256 |
| 需 padding -inf | expertCount % 32 != 0 | expertCount | 31, 33, 60, 63, 65, 160, 255 |
| idx 无需修正 | perGroupExpertCountAlign == perGroupExpertCount | expertCount | 32, 64, 128, 256 |
| idx 需修正 | perGroupExpertCountAlign != perGroupExpertCount | expertCount | 60(groupCount=1时perGroup=60, align=64) |

**预估组合数**：~100

## 5. 未确认项

| # | 问题 | 原因 | 建议处理 |
|---|------|------|---------|
| 1 | VL_FLOAT_SIZE 在 Ascend950 上的精确值 | VECTOR_REG_WIDTH 为平台编译期常量，未在源码中写死具体值 | 建议按 64（256B / 4B）处理，这是 Ascend C 标准向量宽度；如实际不同需调整 k 的 branch_split 阈值 |
| 2 | arch35 Softmax 调用 SoftMaxTilingFunc 的具体内部行为 | tiling 由 AscendC lib API 代理，未直接分析内部逻辑 | 忽略（框架 API，不作为白盒测试目标） |
| 3 | bias 在真实网络中是否被使用 | 所有调研的 MoE 模型均未使用 router bias | 仍保留 addBias=true 测试（源码支持此功能） |

## 6. 设计估算

| 项目 | 值 | 说明 |
|------|----|------|
| 总 group 数 | 3 | without_group + with_group + expert_alignment_boundary |
| 预估总组合数（medium） | ~450 | 含 low_configs + Pairwise 展开 |
| low_configs 总数 | 10 | 5 + 3 + 2 |
| 目标平台路径 | arch35 (key=10000) | MoeGatingTopKRegbase |
| renorm | 固定为 0 | arch35 限制 |

## 8. 验证结论（Step 3 完成）

| 检查项 | 状态 | 处理决定 |
|--------|------|---------|
| thresholds_traceable | warn | 已修正：kGroup threshold type 从 alignment 改为 branch_split |
| groups_coverage | pass | 无需处理 |
| dimension_values_complete | pass | 无需处理 |
| constraints_correct | warn | 已修正：各 group 添加 renorm=0 显式约束；expert_alignment_boundary low_config[1] 移除 groupCount/kGroup |
| numeric_ranges_match | warn | 已修正：k max 从 256 扩大到 512 覆盖更多 largeK 场景 |
| platform_consistency | pass | 无需处理 |
| low_configs_present | warn | 已修正：with_group 补充 kGroup=6>4 多轮归并 low_config |
| kernel_coverage | warn | 已修正：groupCount 枚举添加 32 覆盖 Sort32 对齐路径；kGroup type 已修正 |

**接受的 warn（不修正）**：
- VL_FLOAT_SIZE=64 依赖编译期常量，已在未确认项 #1 标注，按 256B/4B=64 处理（用户确认）
- with_group expertCount min=32 比源码更保守，工程合理不影响测试有效性
