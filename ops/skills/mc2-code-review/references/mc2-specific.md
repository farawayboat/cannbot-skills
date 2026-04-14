# MC2 领域特定检视规则

> **适用场景**：MC2 领域算子代码检视（ops-transformer/mc2 目录）
>
> **说明**：本规则与通用规范配合使用，补充 MC2 领域特定检视要求
>
> **规则来源**：基于 MC2 算子开发团队人工检视意见提炼（256条检视意见）

## 规则体系说明

本文档包含 MC2 领域特定的检视规则，是对通用规范（`../ascendc-code-review/references/`）的补充。

规则来源于：
1. MC2 算子开发团队的实践经验（5位专家，256条检视意见）
2. 通信计算融合算子的特殊要求
3. MoE 专家模型的特点
4. 量化计算的安全要求
5. 多卡分布式计算的一致性要求

---

## 一、通信同步规则

> **适用范围**：Kernel 侧（Device 侧）
> 
> **检视意见数**：21条

### MC2-1.1 核间同步必要性 `[适用: Kernel]` `[严重级别: 高]`

**规则描述**：涉及多轮计算和集合通信之间，必须增加核间同步。

**判定标准**：
- 检查是否存在多轮循环计算
- 检查每轮计算后是否与通信算子进行同步
- 检查同步机制是否正确（核间同步/流同步）

**典型违规示例**：
```cpp
// 违规：多轮计算和通信之间缺少同步
for (int i = 0; i < roundNum; i++) {
    ComputeRound();  // 计算
    HcomAllGather(); // 通信 - 缺少同步！
}
```

**正确实现示例**：
```cpp
// 正确：多轮计算和通信之间增加同步
for (int i = 0; i < roundNum; i++) {
    ComputeRound();
    SyncFunc<HardEvent::S_MTE3>();  // 核间同步
    HcomAllGather();
}
```

**检视方法**：
- 搜索循环结构中的通信 API 调用
- 检查同步 API 是否存在
- 查阅 `/ascendc-docs-search` skill 了解同步 API 用法

---

### MC2-1.2 流同步正确性 `[适用: Kernel]` `[严重级别: 高]`

**规则描述**：通信算子与计算算子之间，必须保证正确的同步顺序。

**判定标准**：
- 检查 SetFlag/WaitFlag 的使用顺序
- 检查 EVENT_ID 是否匹配
- 检查同步位置是否正确（计算前/计算后）

**典型违规示例**：
```cpp
// 违规：SetFlag缩进不一致，影响可读性
SetFlag<HardEvent::MTE1_M>(EVENT_ID_MTE1_TO_M);
    WaitFlag<HardEvent::MTE1_M>(EVENT_ID_MTE1_TO_M);  // 缩进错误
```

**正确实现示例**：
```cpp
// 正确：SetFlag/WaitFlag顺序正确，缩进一致
SetFlag<HardEvent::MTE1_M>(EVENT_ID_MTE1_TO_M);
WaitFlag<HardEvent::MTE1_M>(EVENT_ID_MTE1_TO_M);
```

**检视方法**：
- 搜索 SetFlag/WaitFlag 调用
- 检查缩进一致性
- 检查 EVENT_ID 配对

---

### MC2-1.3 全局操作一致性 `[适用: Host/Kernel]` `[严重级别: 高]`

**规则描述**：AllGather、AllReduce、AllToAll 等全局操作，必须保证所有参与节点的一致性。

**判定标准**：
- 检查通信拓扑配置是否与硬件拓扑一致
- 检查所有 rank 的参数配置是否一致
- 检查全局操作的数据大小是否匹配

**典型违规示例**：
```cpp
// 违规：不同rank配置不一致
if (rankId == 0) {
    HcomAllGather(dataSize);  // rank 0
} else {
    HcomAllGather(dataSize / 2);  // 其他rank大小不一致
}
```

**正确实现示例**：
```cpp
// 正确：所有rank配置一致
HcomAllGather(dataSize);  // 所有rank使用相同的dataSize
```

**检视方法**：
- 搜索全局通信 API（AllGather、AllReduce、AllToAll）
- 检查 rank 相关的条件分支
- 检查通信参数的一致性

---

## 二、MoE 专家路由规则

> **适用范围**：Host 侧（Tiling）和 Kernel 侧（Device）
> 
> **检视意见数**：19条

### MC2-2.1 专家索引边界检查 `[适用: Kernel]` `[严重级别: 高]`

**规则描述**：访问专家索引数组必须进行边界检查，防止越界访问。

**判定标准**：
- 检查专家索引访问是否有边界检查
- 检查专家数量参数是否进行合法性校验
- 检查专家索引值的范围是否合理

**典型违规示例**：
```cpp
// 违规：无专家数量边界检查
int expertIdx = expertIndices[tokenIdx];  // 直接访问，可能越界
ProcessExpert(expertIdx);
```

**正确实现示例**：
```cpp
// 正确：增加专家数量边界检查
if (expertNum > MAX_EXPERT_NUM) {
    OP_LOGE("The expert Num is larger than MAX_EXPERT_NUM, expertNum is %ld !", expertNum);
    return;
}
int expertIdx = expertIndices[tokenIdx];
ProcessExpert(expertIdx);
```

**检视方法**：
- 搜索 expert 相关变量访问
- 检查边界检查代码
- 检查 MAX_EXPERT_NUM 等上限常量

---

### MC2-2.2 专家分发组合一致性 `[适用: Host/Kernel]` `[严重级别: 高]`

**规则描述**：分发（Dispatch）和组合（Combine）操作的专家对应关系必须一致。

**判定标准**：
- 检查 Dispatch 和 Combine 的专家数量是否一致
- 检查 expertPerRank 配置是否匹配
- 检查 sharedExpert 相关参数是否一致

**典型违规示例**：
```cpp
// 违规：Dispatch和Combine参数不一致
// Dispatch: sharedExpertXOptional shape要求为(Bs, H)
// Combine: sharedExpertXOptional shape要求为(BS, H) - 大小写不一致
```

**正确实现示例**：
```cpp
// 正确：统一使用BS（大写）
// Dispatch和Combine都使用：sharedExpertXOptional要求为2D或3D Tensor
// 2D时shape为(BS, H)；3D时前两位乘积等于BS、第三维等于H
```

**检视方法**：
- 搜索 sharedExpert 相关参数
- 检查 Dispatch 和 Combine 文档的一致性
- 检查 Bs/BS 等命名是否统一

---

### MC2-2.3 专家参数合法性校验 `[适用: Host]` `[严重级别: 高]`

**规则描述**：专家数量、容量因子等参数必须进行合法性校验。

**判定标准**：
- 检查 expertNum 是否进行范围校验
- 检查 capacityFactor 是否进行合法性校验
- 检查相关参数的拼写和格式化字符串是否正确

**典型违规示例**：
```cpp
// 违规：拼写错误和格式化错误
OP_LOGE("The expert Num is lager than MAX_EXPERT_NUM, expertNum is %lu !", expertNum);
// 错误：lager应为larger，%lu应为%ld（expertNum是int64_t）
```

**正确实现示例**：
```cpp
// 正确：拼写正确，格式化字符串匹配类型
OP_LOGE("The expert Num is larger than MAX_EXPERT_NUM, expertNum is %ld !", expertNum);
```

**检视方法**：
- 搜索 expertNum 相关校验代码
- 检查拼写（lager vs larger）
- 检查格式化字符串与类型匹配（%ld vs %lu）

---

## 三、量化精度规则

> **适用范围**：Host 侧（Tiling）和 Kernel 侧（Device）
> 
> **检视意见数**：48条

### MC2-3.1 量化参数类型一致性 `[适用: Host/Kernel]` `[严重级别: 高]`

**规则描述**：量化参数（quantMode、scale等）的类型声明和格式化字符串必须一致。

**判定标准**：
- 检查 quantMode 变量的类型声明（int64_t/uint64_t）
- 检查格式化字符串是否匹配类型（%ld for int64_t, %lu for uint64_t）
- 检查 quantMode 的常量值类型是否匹配

**典型违规示例**：
```cpp
// 违规：类型和格式化字符串不匹配
int64_t gmmXQuantMode = localParams_.gmmXQuantMode;
OP_LOGE("gmmXQuantMode is %lu", gmmXQuantMode);  // %lu错误，应为%ld

// 违规：%d可能导致截断
OP_LOGE("QuantMode is %d", QUANT_MX);  // QUANT_MX是int64_t，%d会截断
```

**正确实现示例**：
```cpp
// 正确：类型和格式化字符串匹配
int64_t gmmXQuantMode = localParams_.gmmXQuantMode;
OP_LOGE("gmmXQuantMode is %ld", gmmXQuantMode);  // %ld正确

OP_LOGE("QuantMode is %ld", QUANT_MX);  // %ld匹配int64_t
```

**检视方法**：
- 搜索 quantMode、scale 相关变量
- 检查变量类型声明
- 检查 OP_LOGE/OP_LOGW 中的格式化字符串

---

### MC2-3.2 量化模式校验完整性 `[适用: Host]` `[严重级别: 高]`

**规则描述**：量化模式校验必须覆盖所有支持的模式，并提供明确的错误信息。

**判定标准**：
- 检查是否校验了 NO_QUANT、MX_QUANT、GROUP_QUANT 等所有模式
- 检查错误信息是否包含具体参数名称（xName）
- 检查错误信息是否包含实际值

**典型违规示例**：
```cpp
// 违规：错误信息不完整
OP_LOGE("Quant template does not support NO_QUANT mode.");  // 缺少xName和实际值

// 违规：格式化字符串和参数不匹配
OP_LOGE("should be MX mode (value=%d)", QUANT_MX, localParams_.gmmXQuantMode);
// 只有一个%d，传了两个参数，gmmXQuantMode不会打印
```

**正确实现示例**：
```cpp
// 正确：包含xName和实际值
OP_LOGE("%s Quant template does not support NO_QUANT mode, actual mode is %ld !", 
        xName, actualQuantMode);

// 正确：格式化字符串匹配参数数量
OP_LOGE("should be MX mode (value=%ld), but actual mode is %ld !", 
        QUANT_MX, localParams_.gmmXQuantMode);
```

**检视方法**：
- 搜索 Quant mode 校验代码
- 检查错误信息的完整性
- 检查格式化字符串和参数数量是否匹配

---

### MC2-3.3 量化精度保护 `[适用: Kernel]` `[严重级别: 高]`

**规则描述**：量化/反量化操作必须考虑中间精度保护，避免精度损失。

**判定标准**：
- 检查量化计算是否使用合适的中间精度类型
- 检查是否考虑了 FP8/BF16 等低精度类型的精度损失
- 检查 permute_out 等输出是否支持必要的精度类型

**典型违规示例**：
```cpp
// 违规：注释和实际定义不一致
// 注释说支持"float16, bfloat16 or hifloat8"
REG_OP(permute_out)
    .Output(0, "y", TensorType({DT_HIFLOAT8, DT_FLOAT8_E4M3FN, DT_FLOAT8_E5M2}))
    // 实际不包含float16和bfloat16，多了float8_e4m3fn和float8_e5m2
```

**正确实现示例**：
```cpp
// 正确：注释和实际定义一致
REG_OP(permute_out)
    .Output(0, "y", TensorType({DT_HIFLOAT8, DT_FLOAT16, DT_BF16}))
    // 注释和定义一致
```

**检视方法**：
- 搜索 REG_OP 定义中的 TensorType
- 对比注释文档和实际定义
- 检查精度类型支持列表

---

## 四、多卡协调规则

> **适用范围**：Host 侧（Tiling）
> 
> **检视意见数**：36条

### MC2-4.1 EP/TP 配置类型匹配 `[适用: Host]` `[严重级别: 高]`

**规则描述**：EP（Expert Parallel）和 TP（Tensor Parallel）配置参数的类型必须匹配，避免类型不匹配导致的溢出。

**判定标准**：
- 检查 epWorldSize、tpWorldSize 的类型声明
- 检查循环变量类型是否匹配（避免 int vs uint64_t 比较）
- 检查 rank 相关变量的类型是否一致

**典型违规示例**：
```cpp
// 违规：循环变量类型不匹配
for (int i = 0; i < e_ * epWorldSize_; i++) {  // i是int，右侧是uint64_t
    // 当 e_ * epWorldSize_ > INT_MAX 时会发生有符号/无符号比较问题
}

// 违规：rankOffset类型不匹配
uint32_t rankOffset = expertPerSizeOnWin_ * epRankId_;  // 右侧是uint64_t，可能溢出
```

**正确实现示例**：
```cpp
// 正确：统一使用uint64_t
for (uint64_t i = 0; i < e_ * epWorldSize_; i++) {
    // 类型匹配，避免溢出
}

// 正确：统一类型
uint64_t rankOffset = expertPerSizeOnWin_ * epRankId_;
```

**检视方法**：
- 搜索 epWorldSize、tpWorldSize 相关代码
- 检查循环变量类型
- 检查乘法运算的类型一致性

---

### MC2-4.2 globalBs 参数一致性 `[适用: Host]` `[严重级别: 中]`

**规则描述**：globalBs（全局 batch size）参数的命名和计算必须保持一致。

**判定标准**：
- 检查 BS/Bs 命名是否统一（建议统一使用大写 BS）
- 检查 globalBs 计算逻辑是否正确
- 检查文档说明是否一致

**典型违规示例**：
```cpp
// 违规：大小写不一致
"当每个rank的BS数一致时，globalBs = BS * epWorldSize 或 0；"
"当每个rank的Bs数不一致时，globalBs = maxBs * epWorldSize"
// 同一段文字中BS和Bs大小写不一致
```

**正确实现示例**：
```cpp
// 正确：统一使用大写BS
"当每个rank的BS数一致时，globalBs = BS * epWorldSize 或 0；"
"当每个rank的BS数不一致时，globalBs = maxBS * epWorldSize"
```

**检视方法**：
- 搜索 globalBs 相关说明
- 检查 BS/Bs 命名一致性
- 检查文档说明的统一性

---

### MC2-4.3 接口废弃一致性 `[适用: Host]` `[严重级别: 中]`

**规则描述**：废弃接口的告警信息、替换接口推荐、文档说明必须保持一致。

**判定标准**：
- 检查 __attribute__((deprecated)) 消息是否一致
- 检查推荐替换接口是否正确
- 检查文档说明与代码一致

**典型违规示例**：
```cpp
// 违规：废弃消息不一致
__attribute__((deprecated("use aclnnQuantMatmulAllReduce")))
// 但文档推荐：aclnnQuantMatmulAllReduceV2
// 推荐接口不一致！

// 违规：告警字符串拼接问题
"...GetWorkspaceSize." "We apologize..."
// C/C++相邻字符串拼接，句号和We之间没有空格
```

**正确实现示例**：
```cpp
// 正确：废弃消息一致
__attribute__((deprecated("use aclnnQuantMatmulAllReduceV2")))
// 文档也推荐：aclnnQuantMatmulAllReduceV2

// 正确：字符串拼接有空格
"...GetWorkspaceSize. We apologize..."
```

**检视方法**：
- 搜索 __attribute__((deprecated))
- 检查废弃消息的推荐接口
- 检查文档与代码的一致性
- 检查字符串拼接是否有空格

---

## 五、数值安全规则（MC2 扩展）

> **适用范围**：Host 侧（Tiling）和 Kernel 侧（Device）
> 
> **检视意见数**：23条
> 
> **说明**：本节是对通用数值安全规则的 MC2 领域扩展

### MC2-5.1 类型声明与赋值一致性 `[适用: Host]` `[严重级别: 高]`

**规则描述**：变量声明类型与赋值类型必须一致，避免隐式类型转换。

**判定标准**：
- 检查变量声明类型（int64_t/uint64_t）
- 检查赋值表达式返回类型
- 检查是否存在类型不匹配

**典型违规示例**：
```cpp
// 违规：声明类型与赋值类型不匹配
int64_t permuteScaleOutSize_;
permuteScaleOutSize_ = CeilAlign(...);  // CeilAlign返回uint64_t
```

**正确实现示例**：
```cpp
// 正确：统一类型
uint64_t permuteScaleOutSize_;
permuteScaleOutSize_ = CeilAlign(...);
```

**检视方法**：
- 搜索变量声明
- 检查赋值表达式的返回类型
- 检查类型是否匹配

---

### MC2-5.2 除零保护必要性 `[适用: Host]` `[严重级别: 高]`

**规则描述**：涉及除法运算必须进行除零保护，特别是 TP_WORLD_SIZE 等参数。

**判定标准**：
- 检查是否存在除法运算
- 检查除数是否可能为零（如 TP_WORLD_SIZE）
- 检查是否有除零保护

**典型违规示例**：
```cpp
// 违规：可能除零
int result = rank_id / TP_WORLD_SIZE;
// 如果 TP_WORLD_SIZE = 0，会除零崩溃

// 违规：默认值导致的除零
int batch_ = 0;  // 默认值为0
// 后续可能使用 batch 进行除法运算
```

**正确实现示例**：
```cpp
// 正确：除零保护
if (TP_WORLD_SIZE == 0) {
    OP_LOGE("TP_WORLD_SIZE is zero, division error !");
    return;
}
int result = rank_id / TP_WORLD_SIZE;

// 正确：参数校验
if (batch_ <= 0) {
    OP_LOGE("batch must be positive, but is %d", batch_);
    return;
}
```

**检视方法**：
- 搜索除法运算（/ operator）
- 检查除数是否可能为零
- 检查参数默认值

---

## 六、代码风格规则（MC2 扩展）

> **适用范围**：Host 侧和 Kernel 侧
> 
> **检视意见数**：53条
> 
> **说明**：本节是对通用代码风格规则的 MC2 领域扩展

### MC2-6.1 拼写正确性 `[适用: All]` `[严重级别: 中]`

**规则描述**：代码中的英文单词拼写必须正确，避免误导。

**判定标准**：
- 检查常见拼写错误：lager→larger, aclual→actual, then→than
- 检查测试用例命名拼写：unkownshape→unknownshape
- 检查注释和文档中的拼写

**典型违规示例**：
```cpp
// 违规：拼写错误
OP_LOGE("The expert Num is lager than MAX_EXPERT_NUM");  // lager→larger
OP_LOGE("is not support group quant now");  // "is not supported"或"not support"
"Bs为batch size"  // BS（大写）和Bs（小写）不一致
"unkownshape"  // unknownshape
```

**正确实现示例**：
```cpp
// 正确：拼写正确
OP_LOGE("The expert Num is larger than MAX_EXPERT_NUM");
OP_LOGE("group quant is not supported yet");
"BS为batch size"
"unknownshape"
```

**检视方法**：
- 搜索常见拼写错误关键词
- 检查变量名、函数名、注释
- 使用拼写检查工具

---

### MC2-6.2 格式化字符串规范性 `[适用: Host]` `[严重级别: 高]`

**规则描述**：格式化字符串必须与参数类型和数量匹配，避免未定义行为。

**判定标准**：
- 检查格式化字符串占位符数量与参数数量是否匹配
- 检查格式化字符串类型与参数类型是否匹配
- 检查是否存在截断风险

**典型违规示例**：
```cpp
// 违规：占位符数量不匹配
OP_LOGE("should be MX mode (value=%d)", QUANT_MX, localParams_.gmmXQuantMode);
// 只有一个%d，传了两个参数

// 违规：类型不匹配
int64_t value = ...;
OP_LOGE("value is %d", value);  // %d会截断int64_t
OP_LOGE("value is %lu", value);  // int64_t应使用%ld而非%lu
```

**正确实现示例**：
```cpp
// 正确：占位符数量匹配
OP_LOGE("should be MX mode (value=%ld), but actual mode is %ld !", 
        QUANT_MX, localParams_.gmmXQuantMode);

// 正确：类型匹配
int64_t value = ...;
OP_LOGE("value is %ld", value);  // %ld匹配int64_t
```

**检视方法**：
- 搜索 OP_LOGE/OP_LOGW 调用
- 检查格式化字符串和参数
- 检查类型是否匹配

---

## 七、测试用例规则（MC2 扩展）

> **适用范围**：测试代码
> 
> **检视意见数**：47条
> 
> **说明**：本节是对通用测试规则的 MC2 领域扩展

### MC2-7.1 测试用例去重 `[适用: Test]` `[严重级别: 中]`

**规则描述**：测试用例参数必须覆盖不同场景，避免重复用例。

**判定标准**：
- 检查测试用例参数是否完全一致
- 检查是否存在参数相同但名称不同的用例
- 检查是否能覆盖不同的分支

**典型违规示例**：
```cpp
// 违规：测试用例参数完全一致，属于重复
{.case_name = "arch35_test7", .param1 = 1, .param2 = 2},
{.case_name = "arch35_test8", .param1 = 1, .param2 = 2},  // 参数完全一致
```

**正确实现示例**：
```cpp
// 正确：参数不同，覆盖不同场景
{.case_name = "arch35_test7", .param1 = 1, .param2 = 2},
{.case_name = "arch35_test8", .param1 = 3, .param2 = 4},  // 参数不同
```

**检视方法**：
- 检查测试用例定义
- 对比用例参数
- 检查是否覆盖不同分支

---

### MC2-7.2 测试初始化有效性 `[适用: Test]` `[严重级别: 中]`

**规则描述**：测试输出的初始值应与期望值不同，才能真正验证推导逻辑。

**判定标准**：
- 检查测试输出的初始值设置
- 检查初始值是否与期望值相同
- 检查是否能发现推导逻辑错误

**典型违规示例**：
```cpp
// 违规：初始值直接设成期望值
ge::DataType output_0 = ge::DT_FLOAT16;  // 期望值
ge::DataType output_1 = ge::DT_INT32;    // 期望值
infer_datatype(output_0, output_1);
// 如果infer_datatype实现有误，测试也不会失败
```

**正确实现示例**：
```cpp
// 正确：初始值与期望值不同
ge::DataType output_0 = ge::DT_UNDEFINED;  // 初始值
ge::DataType output_1 = ge::DT_UNDEFINED;  // 初始值
infer_datatype(output_0, output_1);
EXPECT_EQ(output_0, ge::DT_FLOAT16);  // 期望值
EXPECT_EQ(output_1, ge::DT_INT32);    // 期望值
```

**检视方法**：
- 检查测试输出变量初始化
- 检查初始值是否为期望值
- 检查是否能发现推导错误

---

## 快速检视清单

### Host 侧（Tiling）检视清单

| 检查项 | 规则编号 | 严重级别 |
|-------|---------|---------|
| 量化参数类型与格式化字符串匹配 | MC2-3.1 | 高 |
| 量化模式校验完整性 | MC2-3.2 | 高 |
| EP/TP 配置类型匹配 | MC2-4.1 | 高 |
| 专家参数合法性校验 | MC2-2.3 | 高 |
| globalBs 参数一致性 | MC2-4.2 | 中 |
| 类型声明与赋值一致性 | MC2-5.1 | 高 |
| 除零保护必要性 | MC2-5.2 | 高 |
| 拼写正确性 | MC2-6.1 | 中 |
| 格式化字符串规范性 | MC2-6.2 | 高 |
| 接口废弃一致性 | MC2-4.3 | 中 |

### Kernel 侧（Device）检视清单

| 检查项 | 规则编号 | 严重级别 |
|-------|---------|---------|
| 核间同步必要性 | MC2-1.1 | 高 |
| 流同步正确性 | MC2-1.2 | 高 |
| 专家索引边界检查 | MC2-2.1 | 高 |
| 专家分发组合一致性 | MC2-2.2 | 高 |
| 量化精度保护 | MC2-3.3 | 高 |
| 拼写正确性 | MC2-6.1 | 中 |

### 测试代码检视清单

| 检查项 | 规则编号 | 严重级别 |
|-------|---------|---------|
| 测试用例去重 | MC2-7.1 | 中 |
| 测试初始化有效性 | MC2-7.2 | 中 |

---

## 附录：常见问题速查表

### 拼写错误速查

| 错误拼写 | 正确拼写 | 出现频率 |
|---------|---------|---------|
| lager | larger | 高 |
| aclual | actual | 高 |
| then（用于less than） | than | 中 |
| unkownshape | unknownshape | 低 |
| Bs（batch size小写） | BS（大写） | 高 |

### 格式化字符串错误速查

| 类型 | 错误格式 | 正确格式 |
|-----|---------|---------|
| int64_t | %d, %lu | %ld |
| uint64_t | %d | %lu |
| 多参数 | 占位符数量不匹配 | 占位符数量匹配参数数量 |

### 类型不匹配速查

| 场景 | 错误示例 | 正确做法 |
|-----|---------|---------|
| 循环变量 | int i vs uint64_t right | 统一使用uint64_t |
| 赋值类型 | int64_t left = uint64_t right | 统一类型声明 |
| rank计算 | uint32_t = uint64_t * uint64_t | 使用uint64_t避免溢出 |

---

## 规则维护说明

本文档基于 MC2 算子开发团队的人工检视意见提炼，将持续更新维护。

### 更新流程

1. **收集意见**：定期收集新的检视意见
2. **分类分析**：按类别统计和分类
3. **提炼规则**：识别共性问题，提炼检视规则
4. **补充示例**：提供典型违规和正确实现示例
5. **更新文档**：更新本文档并发布

### 规则版本

- **v1.0**：基于 256 条检视意见提炼（2026-04-14）
- **后续版本**：根据新的检视意见持续更新

---

## 检视方法总结

### 搜索关键词建议

| 规则类别 | 搜索关键词 |
|---------|-----------|
| 通信同步 | `SetFlag`, `WaitFlag`, `SyncFunc`, `HcomAllGather`, `HcomAllReduce` |
| MoE专家路由 | `expert`, `ExpertNum`, `dispatch`, `combine`, `sharedExpert` |
| 量化精度 | `quant`, `QuantMode`, `scale`, `MX`, `hifloat8` |
| 多卡协调 | `epWorldSize`, `tpWorldSize`, `rank`, `globalBs`, `BS` |
| 数值安全 | `int64_t`, `uint64_t`, `/ operator`, `CeilAlign` |
| 代码风格 | `lager`, `aclual`, `OP_LOGE`, `OP_LOGW` |

### LSP/Grep 使用建议

- 使用 LSP 获取符号定义和类型信息
- 使用 Grep 搜索关键字词和模式
- 使用 `/ascendc-docs-search` skill 查阅 Ascend C API 文档