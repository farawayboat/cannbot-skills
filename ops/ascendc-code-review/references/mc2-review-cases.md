# MC2 检视参考案例

> 本文档收录过去 MC2 算子代码中的真实问题和检视意见，作为 Agent 检视时的参考。
>
> **使用方式**：这些案例是检视方法论的学习素材，Agent 应学会识别同类问题的模式，而非机械对照某个固定代码片段。每个案例标注了检视方法论要点。

---

## 案例 1：循环中通信缺少同步屏障

**来源**：MC2 AllGatherMatmul 算子检视

**问题代码**：
```cpp
for (int i = 0; i < roundNum; i++) {
    ComputeRound();
    HcomAllGather();  // 上轮计算结果未同步就启动通信 → UB数据踩踏
}
```

**检视意见**：多轮计算与通信交替执行时，每轮通信前必须插入核间同步。缺少同步会导致上一轮计算结果尚未写入通信缓冲区就启动通信操作，引发数据踩踏。

**检视方法论要点**：
- 搜索循环结构内的通信 API 调用
- 检查每轮通信前是否有 SyncFunc / SetFlag+WaitFlag 等同步屏障
- 确认同步事件类型与流水线阶段匹配

**修复**：
```cpp
for (int i = 0; i < roundNum; i++) {
    ComputeRound();
    SyncFunc<HardEvent::S_MTE3>();
    HcomAllGather();
}
```

---

## 案例 2：SetFlag/WaitFlag 顺序颠倒

**来源**：MC2 通算并行 Kernel 检视

**问题代码**：
```cpp
WaitFlag<HardEvent::MTE1_M>(EVENT_ID);  // 先等信号 → 死等
SetFlag<HardEvent::MTE1_M>(EVENT_ID);
```

**检视意见**：流同步的 SetFlag/WaitFlag 必须保证 SetFlag 先执行。若 WaitFlag 先调用，会等待一个尚未发出的信号，导致死等。

**检视方法论要点**：
- 追踪所有 SetFlag / WaitFlag 的调用顺序
- 检查同对操作是否使用相同 EVENT_ID
- 确认同步事件类型与数据流方向匹配

---

## 案例 3：SyncAll V核同步失效导致精度问题

**来源**：MatmulAllReduce FP8 算子检视

**问题描述**：通算并行场景下，SyncAll 未确保 V 核同步生效，导致 matmul 和后续计算在 UB 互相踩踏，引起精度问题或卡死。

**检视意见**：通算并行场景必须使用 SyncAll 同步，且必须确认 V 核同步机制正确配置。仅使用普通核间同步不足以保证 V 核间的数据一致性。

**检视方法论要点**：
- 识别通算并行场景（matmul + 通信融合）
- 检查 SyncAll 是否存在且在正确位置
- 确认 V 核同步机制是否配置

---

## 案例 4：不同 rank 通信参数不一致

**来源**：MC2 集合通信参数检视

**问题代码**：
```cpp
if (rankId == 0) {
    HcomAllGather(dataSize);
} else {
    HcomAllGather(dataSize / 2);  // 不同 rank 传不同数据量 → 集合通信卡死
}
```

**检视意见**：全局通信操作（AllGather / AllReduce / AllToAll）要求所有 rank 的参数一致。不同 rank 传不同数据量会导致集合通信卡死或结果错误。

**检视方法论要点**：
- 搜索所有 Hcom* 通信 API 调用
- 追踪参数来源是否有 rank 相关条件分支
- 确认全局通信参数对所有 rank 一致

---

## 案例 5：专家索引无边界检查

**来源**：MoE Dispatch 算子检视

**问题代码**：
```cpp
int expertIdx = expertIndices[tokenIdx];  // 直接访问，无边界保护
```

**检视意见**：专家索引数组访问前必须进行边界检查。tokenIdx 或 expertIdx 可能越界，导致 UB 访问越界或计算错误。

**检视方法论要点**：
- 搜索 expert / expertNum / expertIndices 相关代码
- 检查数组访问前是否有范围校验
- 确认 expertNum 是否校验超过 MAX_EXPERT_NUM

---

## 案例 6：日志拼写错误与格式化字符串不匹配

**来源**：MC2 MoE 算子 Host 侧检视

**问题代码**：
```cpp
OP_LOGE("The expert Num is lager than MAX, value %lu", expertNum);
// lager → larger（拼写错误）
// int64_t 应使用 %ld 而非 %lu（格式化字符串类型不匹配）
```

**检视意见**：错误日志中的拼写错误和格式化字符串类型不匹配是 MC2 算子的高频问题。lager 应为 larger，int64_t 变量应使用 %ld。

**检视方法论要点**：
- 搜索所有 OP_LOGE / OP_LOGD 中涉及 MoE / quant 参数的日志
- 逐一检查拼写和格式化字符串与变量类型是否匹配
- int64_t → %ld，uint64_t → %lu，int → %d

---

## 案例 7：量化参数类型截断

**来源**：MC2 量化算子检视

**问题代码**：
```cpp
int64_t quantMode = ...;
OP_LOGE("quantMode is %d", quantMode);   // 64位值被截断为32位打印
OP_LOGE("quantMode is %lu", quantMode);  // int64_t 应使用 %ld
```

**检视意见**：quantMode 声明为 int64_t，但打印时使用 %d（截断为32位）或 %lu（类型不匹配）。应统一使用 %ld。

**检视方法论要点**：
- 对每个量化参数变量，从声明追踪到所有使用点
- 确认格式化字符串与变量类型完全匹配
- int64_t → %ld，uint64_t → %lu，int → %d

---

## 案例 8：量化模式校验信息不完整

**来源**：MC2 量化算子校验逻辑检视

**问题代码**：
```cpp
// 问题一：缺少实际值，无法诊断
OP_LOGE("Quant template does not support NO_QUANT mode.");

// 问题二：占位符与参数数量不匹配
OP_LOGE("value=%d", QUANT_MX, actualMode);  // 1个%d，2个参数 → actualMode丢失
```

**检视意见**：错误日志必须包含参数名和实际值以便诊断。格式化字符串占位符数量必须与传入参数数量匹配。

**检视方法论要点**：
- 检查错误日志是否包含参数名和实际值
- 确认 %d / %ld / %lu 占位符数量与参数数量匹配
- 校验是否覆盖所有量化模式（NO_QUANT / MX_QUANT / GROUP_QUANT）

---

## 案例 9：EP/TP 配置参数类型溢出

**来源**：MC2 分布式推理参数检视

**问题代码**：
```cpp
for (int i = 0; i < epSize * tpSize; i++) {  // int 与 uint64_t 比较 → 大值溢出
uint32_t offset = baseSize * rankId;          // 大规模推理 uint32_t 可能溢出
```

**检视意见**：EP/TP 相关计算应使用足够大的类型。int 循环变量与 uint64_t 配置参数比较时可能溢出，uint32_t 偏移量在大规模场景下可能溢出。

**检视方法论要点**：
- 搜索 epWorldSize / tpWorldSize / rankOffset 相关计算
- 确认循环变量类型与配置参数类型兼容
- 检查乘法运算结果是否可能溢出当前类型

---

## 案例 10：PTA 通信域字符串浅拷贝

**来源**：MC2 PTA 层安全检视

**问题代码**：
```cpp
const char* hcomPtr = hcom;  // 浅拷贝，异步执行时 hcom 可能已释放 → 乱码
```

**检视意见**：PTA 层异步执行场景下，通信域字符串必须深拷贝。const char* 是浅拷贝，外部字符串释放后指针指向无效内存。

**检视方法论要点**：
- 搜索 hcom / 通信域字符串的传递方式
- 确认使用 std::string 深拷贝而非 const char* 浅拷贝
- TASK_QUEUE_ENABLE=2 场景必须遵守

---

## 案例 11：直接引用 kernel_operator.h

**来源**：MC2 Kernel 编译规范检视

**问题代码**：
```cpp
#include "kernel_operator.h"  // 直接引用，未做版本隔离 → 编译耗时增加
```

**检视意见**：自 2025年2月27日起，禁止直接引用 kernel_operator.h，应改为按需引用拆分后的 API 头文件并用宏进行版本隔离。

**检视方法论要点**：
- 搜索所有 #include "kernel_operator.h"
- 检查是否使用 ASC_DEVKIT_MAJOR 宏做版本判断
- 新版本（>= 9）使用 basic_api/ 拆分头文件

---

## 案例 12：CCU 通信数据量超过限制

**来源**：MC2 AllToAll 算子检视

**问题描述**：CCU 模式下单块数据量超过 256MB（256 × 1024 × 1024 字节）会导致算子卡死。

**检视意见**：CCU 硬件有严格的单次传输数据量限制。Tiling 中必须有规避方案或拆分策略。

**检视方法论要点**：
- 计算单次通信数据量 = 元素数 × dtype字节数 × rank数
- 检查是否超过 256MB 限制
- 确认 Tiling 中是否有拆分策略

---

## 检视意见综合要点

> 以下为 PR 检视中收到的结构性改进意见，已融入 mc2-specific.md 的设计：

1. **Agent 无法理解 MC2** → 补充 MC2 全称定义和含义解释，提供 Agent 识别提示词
2. **文件层次过深** → 作为 reference 文档直接放在 references/ 目录下，不嵌套多层子目录
3. **领域特定规则需独立披露入口** → 与通用规则并列，在 SKILL.md 中提供独立入口
4. **按算子类别二次分类** → 新增通信场景分类表（TP权重聚合/TP输出分发/EP专家分发/全局归约），Agent 先识别场景再选取规则子集
5. **真实问题代码作为 reference** → 本文档收录真实案例，供 Agent 学习检视模式而非固定检视模板