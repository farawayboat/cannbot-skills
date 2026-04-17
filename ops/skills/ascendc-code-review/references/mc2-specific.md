# MC2 领域特定检视规则

> **适用场景**：MC2 领域算子代码检视（ops-transformer/mc2 目录）
>
> **说明**：本规则与通用规范配合使用，补充 MC2 领域特定检视要求
>
> **规则来源**：
> 1. MC2 算子开发团队日常开发聊天记录（17条核心规则）
> 2. 人工检视意见提炼（256条检视意见，归纳为16条具体规则）

---

## 核心原则

1. **兼容性优先** - 所有修改必须保证与已发布版本的兼容性，不能删除或修改已有算子原型
2. **双仓同步** - 涉及图模式 IR 变更时，需同步修改 transformer 仓和 canndev 仓
3. **校验下沉 tiling** - 接口层尽量薄，校验逻辑优先放在 tiling 公共流程中

---

## 规则体系

本规则体系包含以下分类：

| 分类 | 规则数 | 说明 |
|-----|-------|------|
| **兼容性规则** | 4条 | 算子原型、芯片版本、双仓同步 |
| **架构约束** | 5条 | legacy包、GEIR注册、硬件限制 |
| **通信同步规则** | 4条 | 核间同步、流同步、全局操作 |
| **MoE专家路由规则** | 4条 | 专家索引、分发组合、参数校验 |
| **量化精度规则** | 4条 | 类型一致性、模式校验、精度保护 |
| **安全规则** | 4条 | PTA通信域、GetAttrPointer、SyncAll |
| **测试规范** | 2条 | UT芯片打桩、csv表格驱动 |
| **维护规则** | 2条 | 3rd同步、tilingKey宏判断 |
| **编码规范** | 3条 | 华为风格、通信域配置、校验下沉 |

---

## 快速索引

| 规则编号 | 规则名称 | 类别 | 严重级别 |
|---------|---------|------|---------|
| COMP-1 | 禁止使用 SocVersion::ASCEND950 枚举值 | 兼容性 | 高 |
| COMP-2 | 算子原型禁止修改已有定义（12.30 后） | 兼容性 | 高 |
| COMP-3 | 图模式 IR 变更需双仓合入 | 兼容性 | 高 |
| COMP-4 | legacy 包优先链接导致本地验证踩坑 | 兼容性 | 高 |
| ARCH-1 | GEIR 注册由 canndev proto 生效（过渡期） | 架构约束 | 高 |
| ARCH-2 | CCU 模式单次传输量不高于 256Mb | 架构约束 | 高 |
| ARCH-3 | Tiling 中校验应优先于接口层校验 | 架构约束 | 中 |
| ARCH-4 | workspace 数值单位为字节，与 win 区独立 | 架构约束 | 中 |
| ARCH-5 | 新算子和原型应只在 transformer 仓修改 | 架构约束 | 高 |
| SYNC-1 | 通算并行 SyncAll 需确保同步生效 | 通信同步 | 高 |
| SYNC-2 | 核间同步必要性（多轮计算和通信） | 通信同步 | 高 |
| SYNC-3 | 流同步正确性（SetFlag/WaitFlag） | 通信同步 | 高 |
| SYNC-4 | 全局操作一致性（AllGather/AllReduce） | 通信同步 | 高 |
| MOE-1 | 专家索引边界检查 | MoE专家路由 | 高 |
| MOE-2 | 专家分发组合一致性 | MoE专家路由 | 高 |
| MOE-3 | 专家参数合法性校验 | MoE专家路由 | 高 |
| MOE-4 | MoE 属性从 context 获取，禁止 CompileInfo | MoE专家路由 | 高 |
| QUANT-1 | 量化参数类型一致性 | 量化精度 | 高 |
| QUANT-2 | 量化模式校验完整性 | 量化精度 | 高 |
| QUANT-3 | 量化精度保护 | 量化精度 | 高 |
| QUANT-4 | EP/TP 配置类型匹配 | 量化精度 | 高 |
| SAFE-1 | PTA 层传递通信域字符串必须深拷贝 | 安全 | 高 |
| SAFE-2 | GetAttrPointer 类型转换前先 check 范围 | 安全 | 高 |
| SAFE-3 | 除零保护必要性 | 安全 | 高 |
| SAFE-4 | 类型声明与赋值一致性 | 安全 | 高 |
| TEST-1 | UT 芯片版本打桩必须 setup 设置目标值 | 测试规范 | 高 |
| TEST-2 | 新算子 UT 建议使用 csv 表格驱动参数化 | 测试规范 | 中 |
| TEST-3 | 测试用例去重 | 测试规范 | 中 |
| TEST-4 | 测试初始化有效性 | 测试规范 | 中 |
| MAINT-1 | MC2 解耦后仍需定期同步 3rd matmul 代码 | 维护 | 高 |
| MAINT-2 | kernel 侧 tilingKey 需加芯片版本宏判断 | 维护 | 高 |
| CODE-1 | C++ 代码按华为编码风格 | 编码规范 | 中 |
| CODE-2 | 通信域名称需按 HCCL TOPO / RANKTABLE 配置 | 编码规范 | 中 |
| CODE-3 | 拼写正确性 | 编码规范 | 中 |
| CODE-4 | 格式化字符串规范性 | 编码规范 | 高 |
| CODE-5 | 多卡协调 globalBs 参数一致性 | 编码规范 | 中 |

---

## 一、兼容性规则

> **适用范围**：Host 侧（Tiling）和 Kernel 侧（Device）
> 
> **说明**：MC2 算子开发必须保证与已发布版本的兼容性

### COMP-1: 禁止使用 SocVersion::ASCEND950 枚举值 `[适用: All]` `[严重级别: 高]`

**问题说明**：

`op::SocVersion::ASCEND950` 这个枚举值已经不能使用了。虽然不会编译报错，但会有兼容性问题，因为发布的 socversion 名已经变了。所有代码都应替换为 `NpuArch::DAV_3510` 这个 npuarch 的枚举值。

**判定标准**：
- 检查代码中是否使用 `op::SocVersion::ASCEND950`
- 检查是否使用 `rtGetSocSpec` 正确获取版本信息

**典型违规示例**：
```cpp
// 违规：使用 ASCEND950 枚举值
if (op::SocVersion::ASCEND950 == socVersion) {
    // ...
}
```

**正确实现示例**：
```cpp
// 正确：通过 rtGetSocSpec 获取
char versionVal[VERSION_SIZE];
rtGetSocSpec("version", "NpuArch", versionVal, VERSION_SIZE);
if (strcmp(versionVal, "DAV_3510") == 0) {
    // ...
}
```

**检视方法**：
- 搜索 `ASCEND950` 关键字
- 搜索 `SocVersion::` 使用情况
- 检查是否使用正确的新枚举值

---

### COMP-2: 算子原型禁止修改已有定义（12.30 后） `[适用: Host]` `[严重级别: 高]`

**问题说明**：

自 12.30 之后不允许修改已有算子原型（def 文件中的属性、输入输出定义），只能新增算子。必须保证老包和新包的兼容性。原因：legacy 包编译时会去 transformer 仓找当前算子 def 编进去，新增属性或修改定义会与已发布版本的 legacy 冲突。

**规则细目**：
- 不能删除已有属性和输入输出
- 新增能力扩充（不涉及兼容性的情况）可以加，如新增数据类型支持
- 编译 legacy 包对 def 的依赖是工程层面的问题，但在解决方案出来之前必须遵守
- A5 首商用版本发布后就必须考虑兼容性问题

**判定标准**：
- 检查 def 文件的修改是否删除已有定义
- 检查是否新增算子（允许）
- 检查是否修改已有属性（不允许）

**检视方法**：
- 查看 def 文件变更
- 检查是否删除已有属性或输入输出
- 对比旧版本 def 文件

---

### COMP-3: 图模式 IR 变更需双仓合入 `[适用: Host]` `[严重级别: 高]`

**问题说明**：

当前 GEIR 算子原型注册文件生效逻辑：
1. 仅在 transformer 仓注册的算子 → 由 `op_graph/proto.h` 生效
2. 老算子（在 fusion_ops.h/experiment_ops.h 也注册了） → 暂时仍由 canndev 仓生效

因此，老算子如有原型变更，目前需要双合 canndev（管控）仓和 transformer 仓。

**关键要点**：
- canndev 仓的代码合入已受管控，新算子和原型都应该只在 transformer 仓修改
- 在方案落地前（fusion_pass 方案、3-8 包下线），仍需双合
- 确保两个仓的 proto.h 内容一致，便于后续切换
- 合入记录表中应增加"是否涉及 IR 变更"标记

**检视方法**：
- 检查老算子的 proto.h 变更
- 检查是否同步修改 canndev 仓
- 检查合入记录表中的标记

---

### COMP-4: legacy 包优先链接导致本地验证踩坑 `[适用: Host]` `[严重级别: 高]`

**问题说明**：

GE 框架写死了优先链接 legacy 包的 `opapi.so`（包含 canndev 的 proto + 子包 infershape 等）。这导致本地用自定义算子包验证时，新增的 def 变更会被旧 legacy 中的 def 覆盖，出现难以发现的兼容性问题。

**关键说明**：
- legacy 包包含 opp + oppkernel 的残躯，编译时会合成一个大包
- 子包（transformer 分包）如果 def 有修改，legacy 包不会自动同步
- 本地指定自定义算子包优先级高于 legacy 是不行的，GE 写死了顺序
- 走 PTA 调用是 dlopen 的，不出 legacy 也可以本地验证

**检视方法**：
- 检查本地验证是否使用 PTA 调用
- 检查 def 变更是否与 legacy 包冲突
- 检查合入记录表中的兼容性标记

---

## 二、架构约束

> **适用范围**：架构设计和代码实现
> 
> **说明**：MC2 算子开发需遵守的架构约束

### ARCH-1: GEIR 注册由 canndev proto 生效（过渡期） `[适用: Host]` `[严重级别: 高]`

**问题说明**：

算子入图的 GEIR 注册由各算子目录 `/op_graph/` 下的 `proto.h` 生效。老算子在 `fusion_ops.h`/`experiment_ops.h` 也注册了的情况，暂时仍由 canndev 仓生效（优先生效 fusion_ops 里的注册）。

方案拍板前，仍然以 canndev 仓的原型作为唯一生效处。但要确保 transformer 仓 proto.h 内容一致，便于后续切换。用户兼容性问题导致 fusion_ops 那套需保留一年。

**检视方法**：
- 检查 proto.h 文件内容是否与 canndev 一致
- 检查老算子的 GEIR 注册是否正确

---

### ARCH-2: CCU 模式单次传输量不高于 256Mb `[适用: Kernel]` `[严重级别: 高]`

**问题说明**：

CCU 对于 AlltoAll 和 AlltoAllv 有单次最大数据传输量不高于 256Mb 的硬件限制。单个块数据量过大可能导致卡死。临时方案是在 tiling 结束后进行修改规避，后续需要修改公式化 tiling 去适配 CCU 限制。

**判定标准**：
- 检查 AlltoAll/AlltoAllv 的单次传输数据量
- 检查是否超过 256Mb 限制
- 检查是否有规避方案

**检视方法**：
- 计算单次传输数据量
- 检查是否添加了限制校验
- 检查 tiling 中的规避方案

---

### ARCH-3: Tiling 中校验应优先于接口层校验 `[适用: Host]` `[严重级别: 中]`

**问题说明**：

接口层（aclnn/PTA）尽量薄，tiling 是公共流程，单算子和图模式都走。校验逻辑应尽量下沉到 tiling，而不是在外层重复做。

**具体规则**：
- world_size 的校验不建议校验具体范围，校验 != 0 即可
- 依靠 tiling 中对推导出的 shape 合法性做拦截
- 特殊的硬约束（如 k 轴对齐 64）可以放 aclnn
- 但最终要确保 tiling 一定能拦截住，否则视为 tiling 校验缺失

**检视方法**：
- 检查 aclnn 层是否有重复校验
- 检查 tiling 中是否缺少必要校验
- 检查校验逻辑是否下沉到 tiling

---

### ARCH-4: workspace 数值单位为字节，与 win 区独立 `[适用: Kernel]` `[严重级别: 中]`

**问题说明**：

算子申请的 workspace 数值单位是**字节**。win 区是 HCCL 申请的，与 workspace 不是同一个，win 区会做地址映射。

**典型问题**：

同样的用例，申请 4G 的 HCCL buffer 能跑通，申请 18G 反而报错，需要排查 workspace 与 HCCL buffer 的关系。

**检视方法**：
- 检查 workspace 数值单位是否正确
- 检查 workspace 与 win 区是否混淆

---

### ARCH-5: 新算子和原型应只在 transformer 仓修改 `[适用: Host]` `[严重级别: 高]`

**问题说明**：

canndev 仓的代码合入已受管控，新算子和原型都应该只在 transformer 仓修改。老算子如有原型变更需要双合，但新算子只在 transformer 仓。

**检视方法**：
- 检查新算子的注册位置
- 检查是否在 canndev 仓修改新算子

---

## 三、通信同步规则

> **适用范围**：Kernel 侧（Device 侧）
> 
> **检视意见数**：21条

### SYNC-1: 通算并行 SyncAll 需确保同步生效 `[适用: Kernel]` `[严重级别: 高]`

**问题说明**：

通算并行期间，`SyncAll<true>()` 的 V 核同步如果未能按预期做好同步，会导致 matmul 和后续计算的数据在 UB 互相踩踏，引起精度问题或卡死。

**典型案例**：

MatmulAllReduce FP8 通信场景中，SyncAll V 核同步未按预期生效，导致 matmul 和后续计算数据在 UB 踩踏。临时修复方案是添加全核同步（流水变为串行，但性能仍达标）。根本原因是 V 核同步机制在特定场景下不生效。

**判定标准**：
- 检查通算并行场景是否正确使用 SyncAll
- 检查 V 核同步是否生效
- 检查是否有 UB 踩踏风险

**检视方法**：
- 搜索 `SyncAll` 调用
- 检查同步机制是否正确
- 检查通算并行流水线设计

---

### SYNC-2: 核间同步必要性 `[适用: Kernel]` `[严重级别: 高]`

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

---

### SYNC-3: 流同步正确性 `[适用: Kernel]` `[严重级别: 高]`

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

### SYNC-4: 全局操作一致性 `[适用: Host/Kernel]` `[严重级别: 高]`

**规则描述**：AllGather、AllReduce、AllToAll 等全局操作，必须保证所有参与节点的一致性。

**判定标准**：
- 检查通信拓扑配置是否与硬件拓扑一致
- 检查所有 rank 的参数配置是否一致
- 检查全局操作的数据大小是否匹配

**检视方法**：
- 搜索全局通信 API（AllGather、AllReduce、AllToAll）
- 检查 rank 相关的条件分支
- 检查通信参数的一致性

---

## 四、MoE 专家路由规则

> **适用范围**：Host 侧（Tiling）和 Kernel 侧（Device）
> 
> **检视意见数**：19条

### MOE-1: 专家索引边界检查 `[适用: Kernel]` `[严重级别: 高]`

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

### MOE-2: 专家分发组合一致性 `[适用: Host/Kernel]` `[严重级别: 高]`

**规则描述**：分发（Dispatch）和组合（Combine）操作的专家对应关系必须一致。

**判定标准**：
- 检查 Dispatch 和 Combine 的专家数量是否一致
- 检查 expertPerRank 配置是否匹配
- 检查 sharedExpert 相关参数是否一致

**检视方法**：
- 搜索 sharedExpert 相关参数
- 检查 Dispatch 和 Combine 文档的一致性

---

### MOE-3: 专家参数合法性校验 `[适用: Host]` `[严重级别: 高]`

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
- 检查格式化字符串与类型匹配

---

### MOE-4: MoE 属性从 context 获取，禁止 CompileInfo `[适用: Host]` `[严重级别: 高]`

**规则描述**：专家数量、容量因子等属性必须从 context 获取，禁止使用 CompileInfo 传递算子属性值。

**判定标准**：
- 检查 MoE 相关属性是否从 context 获取
- 检查是否使用 CompileInfo 传递属性
- 检查属性获取的类型是否正确

**检视方法**：
- 搜索 MoE 属性获取代码
- 检查是否使用 CompileInfo
- 检查属性获取方式

---

## 五、量化精度规则

> **适用范围**：Host 侧（Tiling）和 Kernel 侧（Device）
> 
> **检视意见数**：48条

### QUANT-1: 量化参数类型一致性 `[适用: Host/Kernel]` `[严重级别: 高]`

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

### QUANT-2: 量化模式校验完整性 `[适用: Host]` `[严重级别: 高]`

**规则描述**：量化模式校验必须覆盖所有支持的模式，并提供明确的错误信息。

**判定标准**：
- 检查是否校验了 NO_QUANT、MX_QUANT、GROUP_QUANT 等所有模式
- 检查错误信息是否包含具体参数名称（xName）
- 检查错误信息是否包含实际值

**检视方法**：
- 搜索 Quant mode 校验代码
- 检查错误信息的完整性
- 检查格式化字符串和参数数量是否匹配

---

### QUANT-3: 量化精度保护 `[适用: Kernel]` `[严重级别: 高]`

**规则描述**：量化/反量化操作必须考虑中间精度保护，避免精度损失。

**判定标准**：
- 检查量化计算是否使用合适的中间精度类型
- 检查是否考虑了 FP8/BF16 等低精度类型的精度损失
- 检查输出是否支持必要的精度类型

**检视方法**：
- 搜索 REG_OP 定义中的 TensorType
- 对比注释文档和实际定义
- 检查精度类型支持列表

---

### QUANT-4: EP/TP 配置类型匹配 `[适用: Host]` `[严重级别: 高]`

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

## 六、安全规则

> **适用范围**：Host 侧和 Kernel 侧
> 
> **说明**：MC2 特有安全规则，补充通用安全规范

### SAFE-1: PTA 层传递通信域字符串必须深拷贝 `[适用: Host]` `[严重级别: 高]`

**问题说明**：

在 PTA 框架 `TASK_QUEUE_ENABLE=2` 场景下，`EXEC_NPU_CMD` 宏仅实现了对 `char*` 类型的深拷贝实现。如果在 OpPlugin 层用 `const char*` 去传递通信域名，算子调用是异步的，当算子函数退出后外部 Python 可能释放字符串，导致整网运行时通信域出现乱码。

**正确做法**：

```cpp
// 深拷贝一份，与外部无关
std::string hcomStr(hcom);
```

**错误做法**：

```cpp
// string_view 是浅拷贝，只存了指针
// 异步执行时可能已经被释放
const char* hcomPtr = hcom;  // 不安全
```

**关键说明**：
- `string_view` 是浅拷贝，存了一个指针；`string` 是深拷贝，存了一份备份
- 算子函数退出后，外部 Python 可能对字符串做 delete 操作
- 其他算子用 `.data()` 方式在单算子下没问题，但在特定用户网络中通信域会乱码

**检视方法**：
- 搜索通信域字符串传递代码
- 检查是否使用深拷贝
- 检查 PTA 层的字符串处理方式

---

### SAFE-2: GetAttrPointer 类型转换前先 check 范围 `[适用: Host]` `[严重级别: 高]`

**问题说明**：

使用 `GetAttrPointer` 获取属性时，需要注意：
1. 避免不同类型的数据进行比较
2. 类型转换前需要先 check 范围，不能先转类型再 check 范围
3. 打印中的 `%d` 格式需要根据实际类型调整

**正确示例**：

```cpp
auto ret = context->GetAttrPointer<int64_t>(ATTR_INDEX);
if (ret == nullptr) {
    return ge::GRAPH_FAILED;
}
int64_t attrValue = *ret;
// 先校验范围再做类型转换
if (attrValue > INT32_MAX || attrValue < INT32_MIN) {
    // 报错
}
int32_t value = static_cast<int32_t>(attrValue);
```

**检视方法**：
- 搜索 GetAttrPointer 使用
- 检查类型转换前的范围检查
- 检查格式化字符串类型

---

### SAFE-3: 除零保护必要性 `[适用: Host]` `[严重级别: 高]`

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
```

**正确实现示例**：
```cpp
// 正确：除零保护
if (TP_WORLD_SIZE == 0) {
    OP_LOGE("TP_WORLD_SIZE is zero, division error !");
    return;
}
int result = rank_id / TP_WORLD_SIZE;
```

**检视方法**：
- 搜索除法运算（/ operator）
- 检查除数是否可能为零

---

### SAFE-4: 类型声明与赋值一致性 `[适用: Host]` `[严重级别: 高]`

**规则描述**：变量声明类型与赋值类型必须一致，避免隐式类型转换。

**判定标准**：
- 检查变量声明类型（int64_t/uint64_t）
- 检查赋值表达式返回类型
- 检查是否存在类型不匹配

**检视方法**：
- 搜索变量声明
- 检查赋值表达式的返回类型

---

## 七、测试规范

> **适用范围**：测试代码
> 
> **检视意见数**：47条

### TEST-1: UT 芯片版本打桩必须 setup 设置目标值 `[适用: Test]` `[严重级别: 高]`

**问题说明**：

OpAPI UT 在 CI 环境上多算子连跑时，芯片版本打桩 setup 设置后缺少 teardown 恢复，导致一个算子打桩后影响后续算子执行。不同 UT 排列组合引发不同连锁反应（segmentation fault）。

**正确做法**：
1. 所有算子 UT 的 setup 都要设置芯片版本为目标值
2. 如果框架不能保证每次运行重置状态，建议 teardown 重置回初始芯片号
3. 使用 `CCE_KT_TEST` 宏隔离 UT 和正式代码

**问题根因**：

CI 环境默认是 910B，多个算子连跑时 setup 只设置了目标值，没有 teardown 恢复，影响了后续算子的芯片版本判断。

**检视方法**：
- 检查 UT setup/teardown 是否正确设置芯片版本
- 检查是否使用 CCE_KT_TEST 宏

---

### TEST-2: 新算子 UT 建议使用 csv 表格驱动参数化 `[适用: Test]` `[严重级别: 中]`

**问题说明**：

新算子写 UT 时，建议优先参考 matmul_all_reduce，以 csv 表格驱动的方式执行用例。导入 csv 表格的工具函数已经封装在框架里。

**优势**：
1. 减少代码量，AI 补用例也更容易
2. 数据是动态导入的，调试用例时不用重复编译代码
3. 编一次 UT 后，只改 csv 表格可以复用可执行程序

**检视方法**：
- 检查新算子 UT 是否使用 csv 表格驱动
- 检查 UT 代码量是否过多

---

### TEST-3: 测试用例去重 `[适用: Test]` `[严重级别: 中]`

**规则描述**：测试用例参数必须覆盖不同场景，避免重复用例。

**判定标准**：
- 检查测试用例参数是否完全一致
- 检查是否存在参数相同但名称不同的用例
- 检查是否能覆盖不同的分支

**检视方法**：
- 检查测试用例定义
- 对比用例参数

---

### TEST-4: 测试初始化有效性 `[适用: Test]` `[严重级别: 中]`

**规则描述**：测试输出的初始值应与期望值不同，才能真正验证推导逻辑。

**判定标准**：
- 检查测试输出的初始值设置
- 检查初始值是否与期望值相同

**检视方法**：
- 检查测试输出变量初始化

---

## 八、维护规则

> **适用范围**：代码维护和同步

### MAINT-1: MC2 解耦后仍需定期同步 3rd matmul 代码 `[适用: Host]` `[严重级别: 高]`

**问题说明**：

MC2 代码虽然已解耦，但仍然需要定期同步 3rd 中的 matmul 代码。对 3rd 代码做不同步的修改会引入 bug，因为 MC2 的 Tiling GetPlatformInfo 等逻辑需要与 matmul 保持一致。

**典型案例**：

MC2 的 `GetPlatformInfo` 中 `initcompileinfo` 的判空逻辑与 matmul 不同，静态图场景下出现了不为空的情况导致没有 init 出现报错。

**检视方法**：
- 检查 MC2 代码是否与 3rd matmul 保持同步
- 检查 GetPlatformInfo 等逻辑的一致性

---

### MAINT-2: kernel 侧 tilingKey 需加芯片版本宏判断 `[适用: Kernel]` `[严重级别: 高]`

**问题说明**：

kernel 代码在 tilingKey 上需要根据芯片版本加宏判断（如 `#ifdef` 判断 910_96 等），避免在低版本芯片上编译高阶 API 引起的编译错误。

**正确做法**：

```cpp
// tilingKey 加芯片版本宏判断
#ifdef ASCEND_910_96
// 高版本特有逻辑
#endif
```

**检视方法**：
- 搜索 tilingKey 使用
- 检查是否有芯片版本宏判断
- 检查是否使用高阶 API

---

## 九、编码规范

> **适用范围**：所有代码
> 
> **检视意见数**：53条

### CODE-1: C++ 代码按华为编码风格 `[适用: All]` `[严重级别: 中]`

**问题说明**：

ops-transformer 仓的 C++ 代码一律按华为编码风格来。存量代码有一些没按华为编码风格来的，应该尽量修改。即便不改存量代码，新增代码都需要按华为编码风格来。

**检视方法**：
- 检查代码是否遵守华为编码风格
- 检查新增代码的风格一致性

---

### CODE-2: 通信域名称需按 HCCL TOPO / RANKTABLE 配置 `[适用: Host]` `[严重级别: 中]`

**问题说明**：

通信域建立连接依赖 HCCL 的 topo 和 ranktable 配置。需要设置环境变量：

```bash
export HCCL_TOPO_FILE_PATH=/mnt/hccl/topo-new-2p.json
export RANK_TABLE_FILE=/mnt/hccl/ranktable-new-2p.json
```

如果 PTA 通路正常但图模式不通，通常是通信域配置问题。

**检视方法**：
- 检查通信域配置是否正确
- 检查环境变量设置

---

### CODE-3: 拼写正确性 `[适用: All]` `[严重级别: 中]`

**规则描述**：代码中的英文单词拼写必须正确，避免误导。

**判定标准**：
- 检查常见拼写错误：lager→larger, aclual→actual, then→than
- 检查测试用例命名拼写：unkownshape→unknownshape
- 检查注释和文档中的拼写

**检视方法**：
- 搜索常见拼写错误关键词
- 使用拼写检查工具

---

### CODE-4: 格式化字符串规范性 `[适用: Host]` `[严重级别: 高]`

**规则描述**：格式化字符串必须与参数类型和数量匹配，避免未定义行为。

**判定标准**：
- 检查格式化字符串占位符数量与参数数量是否匹配
- 检查格式化字符串类型与参数类型是否匹配
- 检查是否存在截断风险

**检视方法**：
- 搜索 OP_LOGE/OP_LOGW 调用
- 检查格式化字符串和参数

---

### CODE-5: 多卡协调 globalBs 参数一致性 `[适用: Host]` `[严重级别: 中]`

**规则描述**：globalBs（全局 batch size）参数的命名和计算必须保持一致。

**判定标准**：
- 检查 BS/Bs 命名是否统一（建议统一使用大写 BS）
- 检查 globalBs 计算逻辑是否正确
- 检查文档说明是否一致

**检视方法**：
- 搜索 globalBs 相关说明
- 检查 BS/Bs 命名一致性

---

## 快速检视清单

### Host 侧检视清单

| 优先级 | 检查项 | 规则来源 |
|-------|-------|---------|
| 红线 | 禁止使用 ASCEND950 | COMP-1 |
| 红线 | 禁止修改已有算子原型 | COMP-2 |
| 红线 | IR变更双仓同步 | COMP-3 |
| 红线 | 量化参数类型一致性 | QUANT-1 |
| 红线 | EP/TP配置类型匹配 | QUANT-4 |
| 红线 | PTA通信域深拷贝 | SAFE-1 |
| 红线 | GetAttrPointer范围检查 | SAFE-2 |
| 红线 | 除零保护 | SAFE-3 |
| TOPK | Tiling校验优先 | ARCH-3 |
| TOPK | MoE属性从context获取 | MOE-4 |
| TOPK | 量化参数校验 | QUANT-2 |
| TOPK | 定期同步3rd | MAINT-1 |

### Kernel 侧检视清单

| 优先级 | 检查项 | 规则来源 |
|-------|-------|---------|
| 红线 | SyncAll同步生效 | SYNC-1 |
| 红线 | 核间同步必要性 | SYNC-2 |
| 红线 | 专家索引边界检查 | MOE-1 |
| 红线 | CCU传输量≤256Mb | ARCH-2 |
| TOPK | 流同步正确性 | SYNC-3 |
| TOPK | 量化精度保护 | QUANT-3 |
| TOPK | tilingKey宏判断 | MAINT-2 |
| TOPK | workspace单位字节 | ARCH-4 |

### 测试代码检视清单

| 优先级 | 检查项 | 规则来源 |
|-------|-------|---------|
| 红线 | UT芯片版本打桩 | TEST-1 |
| 中 | csv表格驱动 | TEST-2 |
| 中 | 测试用例去重 | TEST-3 |
| 中 | 测试初始化有效性 | TEST-4 |

---

## 附录：常见问题速查表

### 拼写错误速查

| 错误拼写 | 正确拼写 | 出现频率 |
|---------|---------|---------|
| lager | larger | 高 |
| aclual | actual | 高 |
| then（用于less than） | than | 中 |
| unkownshape | unknownshape | 低 |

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

## 检视方法总结

### 搜索关键词建议

| 规则类别 | 搜索关键词 |
|---------|-----------|
| 兼容性 | `ASCEND950`, `SocVersion::`, `proto.h`, `def文件` |
| 架构约束 | `legacy`, `GEIR`, `CCU`, `workspace`, `tiling校验` |
| 通信同步 | `SyncAll`, `SetFlag`, `WaitFlag`, `HcomAllGather` |
| MoE专家路由 | `expert`, `ExpertNum`, `dispatch`, `combine` |
| 量化精度 | `quant`, `QuantMode`, `scale`, `MX` |
| 安全 | `GetAttrPointer`, `hcom`, `/ operator` |
| 测试 | `setup`, `teardown`, `csv`, `CCE_KT_TEST` |
| 维护 | `3rd`, `tilingKey`, `GetPlatformInfo` |
| 编码规范 | `lager`, `aclual`, `OP_LOGE` |

---

## 规则维护说明

本文档基于以下来源提炼：

### 主要来源

1. **团队日常开发聊天记录**：17条核心规则（兼容性、架构、安全、测试、维护）
2. **人工检视意见**：256条检视意见归纳为16条具体规则（通信同步、MoE、量化、编码）

### 更新流程

1. **收集意见**：定期收集新的检视意见和团队经验
2. **分类分析**：按类别统计和分类
3. **提炼规则**：识别共性问题，提炼检视规则
4. **补充示例**：提供典型违规和正确实现示例
5. **更新文档**：更新本文档并发布

---

## 规则版本

- **v2.0**：整合团队开发规则（17条）+ 人工检视意见（16条），共37条规则（2026-04-14）
- **后续版本**：根据新的检视意见和团队经验持续更新