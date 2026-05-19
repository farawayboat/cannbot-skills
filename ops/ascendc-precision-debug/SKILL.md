---
name: ascendc-precision-debug
description: Ascend C 算子精度调试技能，提供精度问题诊断和解决方法。触发：输出异常（全为0、随机值、未初始化）、精度验证失败（rtol/atol 不达标）、FP16 精度差于预期、Cast 后数据错误、需要排查流水线同步（EnQue/DeQue）或 DataCopy 对齐问题、量化场景Scale错误、集合通信多卡失败、偶现精度问题。
---

# Ascend C 算子精度调试

## 核心理念

> **精度调试 = 理解 + 分析 + 定位 + 修复**

1. **理解数据类型限制**：FP16 约 3-4 位有效数字，FP32 约 6-7 位
2. **识别数值稳定性问题**：大数吃小数、灾难性抵消
3. **掌握科学调试方法**：从最小复现到根因分析
4. **应用现象-根因映射**：基于真实案例快速定位问题类别

## 使用时机

**适用**：精度验证失败（rtol/atol 不达标）、输出全为0或随机值、FP16差于FP32、特定数值范围误差大、流水线同步问题、DataCopy对齐问题、**量化场景Scale错误、集合通信多卡失败、偶现精度问题、Tiling参数异常**

**不适用**（功能问题）：编译错误、运行时错误、逻辑异常

---

## 调试前置要求 ⭐⭐⭐

> 进入调试前**必须**完成以下三步

### 1. 固定最小可复现用例

| 项目 | 说明 | 示例 |
|------|------|------|
| Shape | tensor 形状 | `{8, 16}` |
| Dtype | 数据类型 | `float16` |
| 固定值 | 具体数值 | `[1.0, 2.0, -0.5, ...]` |

**选择原则**：优先简单 → 优先32字节对齐 → 优先FP32 → 覆盖边界值

### 2. 检索 asc-devkit ⭐

> **禁止凭直觉修改代码**

**检索顺序**：
1. 搜索 `asc-devkit/examples/` 查找类似算子
2. 查看 `asc-devkit/docs/api/context/` API 文档
3. 对比官方实现与当前实现

### 3. 清理缓存和临时文件

```bash
rm -rf build input output
mkdir -p build/input build/output
```

---

## 快速决策树

```
[前置检查] 已固定用例？已检索API？已清理缓存？
    │
    └─ 否 → 先完成前置步骤
    └─ 是 → 继续
        │
        ├─ [第0步] ⭐ 代码修改后输出完全不变？
        │   ├─ 是 → 清理 build/ 和 kernel_cache 后重试
        │   └─ 否 → 继续
        │
        ├─ [第0.5步] ⭐ 多 dtype 交叉验证
        │   ├─ FP32通过但FP16/BF16失败 → 见下方诊断模式（优先检查类型推导）
        │   ├─ BF16通过但FP16/FP32失败 → API fallback 路径差异 或 精度阈值差异，见下方诊断模式
        │   └─ 全部通过/全部失败 → 继续
        │
        ├─ [新增] [第0.6步] ⭐⭐⭐ 类型推导分析（优先级最高）
        │   ├─ 输入 dtype 与实际处理 dtype 是否一致？
        │   ├─ 检查模板特化是否完整（BiasType、DtypeTraits 等）
        │   ├─ 对比工作版本 vs 失败版本的差异
        │   └─ 验证：grep搜索模板特化定义
        │
        ├─ [第一步] 排查数据搬运 ⭐⭐⭐
        │   ├─ 输出是否全为 0 或随机错误？
        │   │   ├─ 是 → 检查流水线同步（EnQue/DeQue）⭐⭐⭐
        │   │   │       └─ DataCopy 后直接计算？→ 添加 EnQue/DeQue
        │   │   │       └─ 临时验证：加 PipeBarrier，若正确则确认同步问题
        │   │   ├─ 检查 DataCopy 是否 32 字节对齐
        │   │   │       └─ 非对齐 → 改用 DataCopyPad
        │   │   └─ 检查是否使用 GlobalTensor.SetValue
        │   │           └─ 是 → 改用 LocalTensor.SetValue + DataCopyPad 搬出到 GM
        │   └─ 验证：用 "CopyIn → CopyOut" 测试搬运
        │
        ├─ [第二步] 对比分析
        │   ├─ 对比官方示例与当前实现 → 发现差异
        │   └─ ⭐NEW：对比算子内部多路径实现（CPU/HCCL/NPU）
        │       └─ 对比关键参数传递、API调用差异
        │
        └─ [第三步] 诊断问题类型
            ├─ 所有结果都差 → 公式/常量/API选择
            ├─ 个别值错误 → 边界条件/除零/溢出
            ├─ 误差整体偏大 → FP16精度不足 → 尝试FP32中间计算
            └─ ⭐NEW：多路径结果不一致 → 实现一致性检查
```

---

## 现象-根因快速诊断 ⭐

> 基于28个真实精度问题案例总结，提供从现象到根因的快速诊断入口

| 现象特征 | 问题类别 | 典型根因 | 诊断方向 |
|---------|---------|---------|---------|
| **偶现失败 / 批跑失败单跑通过** | 流水线与同步 | SyncFunc缺失、Duplicate同步问题 | 检查V_S/V_MTE3、全核同步 |
| **UB Size Exceeded** | 内存与对齐 | Double Buffer漏算、对齐开销 | 检查Alloc对齐、×2系数 |
| **末尾随机值/脏数据** | 内存与对齐 | H轴非对齐、Scale踩踏 | 改用DataCopyPad、调整存储位置 |
| **输出全0** | Tiling与边界 | Token=0、M=0 | Dump Tiling参数、检查Token分配 |
| **特定Shape失败** | Tiling与边界 | 三维合轴未对齐、特殊专家 | 检查切分策略、专家数更新 |
| **微小误差(1e-3~1e-2)** | 量化与数值 | Golden版本差异、量化模式混淆 | 检查PyTorch版本、区分MXFP8/PerTile |
| **Scale计算错误** | 量化与数值 | MX量化对齐不足(需128B) | 检查填充对齐逻辑 |
| **Nan/Inf溢出** | 量化与数值 | 边界值处理差异 | 检查数值保护、溢出位置 |
| **图外执行失败** | 框架与图编译 | Fusion Pass未识别 | 检查.t()是否在forward内 |
| **空Tensor报错** | 框架与图编译 | m=0与n=0处理不统一 | 统一拦截逻辑 |
| **多卡/8卡失败** | 集合通信与API | Base分形对齐、shmem_signal寻址 | 检查BaseM/N/K对齐、流水同步 |
| **多路径结果不一致** ⭐NEW | 实现一致性 | 权重转置不一致、参数语义差异 | 对比CPU/HCCL/NPU路径、检查before_trans状态 ⭐⭐⭐ |
| **量化维度变化** ⭐NEW | 实现一致性 | 权重转置后scale不匹配 | 检查scale维度跟随调整 ⭐⭐ |

详细诊断流程见 **[precision-phenomenon-mapping.md](references/precision-phenomenon-mapping.md)**

---

## 症状-原因速查表

| 症状 | 可能原因 | 诊断方向 |
|------|----------|----------|
| **输出全为 0 或随机错误** | 流水线同步缺失 / DataCopy 非对齐 / GlobalTensor.SetValue | 检查 EnQue/DeQue、数据对齐、改用 LocalTensor.SetValue + DataCopyPad ⭐⭐⭐ |
| `sum=0, max_err=输入级别` | 输出没写出 | 检查输出队列类型（VECIN vs VECOUT） |
| `sum=0, max_err≈0` | 输出全0/未初始化 | 检查 UB 溢出、buffer 分配 |
| `核心超时/挂起` | Buffer 冲突/死锁 | 检查 Alloc/Free 配对 |
| `特定参数范围失败` | 阈值/边界错误 | 验证阈值计算、检查分支条件 |
| `非对齐数据失败` | DataCopy 对齐问题 | 改用 DataCopyPad |
| `FP16 差但 FP32 好` | 精度不足 | 中间计算用 FP32 |
| `Cast 后数据错误` | RoundMode 错误 | half→float用CAST_NONE，float→half用CAST_ROUND |
| **FP32 通过但 FP16/BF16 失败** | (1) 模板特化缺失导致类型推导错误；(2) 半精度中间计算精度不足；(3) Cast RoundMode 错误 | **优先检查模板特化**（BiasType等），再检查精度转换 ⭐⭐⭐ |
| **BF16 失败但类似算子FP16通过** | 模板特化只适配FP16未适配BF16 | 检查 BiasType<bfloat16_t> 是否存在特化 ⭐⭐⭐ |
| **BF16 通过但 FP16/FP32 失败** | (1) 部分 API 不支持 BF16，BF16 走了更简单的 fallback 路径反而正确；(2) BF16 与 FP16/FP32 精度特性不同（BF16 mantissa 7bit vs FP16 10bit），精度阈值或溢出行为差异 | 先排查 API fallback 分支差异，再检查精度阈值是否适配各 dtype |
| **修改代码后输出完全不变** | 二进制未更新 / 编译器缓存 | 清理 build/ 和 $HOME/atc_data/kernel_cache/ 后重试 |

### 诊断模式："FP32 通过但 FP16/BF16 失败"（修订版）

> **实战教训（matmulreducescatterv2）**：曾定位为"Cast RoundMode问题"，实际根因是"BiasType<bfloat16_t>模板特化缺失"

**核心认知**：FP32通过说明核心算法正确，问题在半精度类型处理。但"类型处理"不仅指Cast精度转换，更包括**模板特化与类型推导**。

```
确认: FP32通过，FP16/BF16失败
    │
    ├─ [新增] 第一步：检查模板特化与类型推导 ⭐⭐⭐
    │   ├─ 搜索代码中的模板特化定义（如 BiasType<half>）
    │   ├─ 检查是否存在 BiasType<bfloat16_t> 特化
    │   ├─ 检查默认模板定义（如 template<class T> struct BiasType { using type = float; })
    │   ├─ 追问：输入BF16时，实际推导的类型是什么？
    │   │   ├─ 预期：BiasType<bfloat16_t>::type = bfloat16_t
    │   │   ├─ 实际：BiasType<bfloat16_t>::type = float（因缺少特化）
    │   │   └─ 验证：编译器类型推导检查或打印类型信息
    │   └─ 对比工作版本（如v1）是否有适配逻辑
    │       ├─ v1是否在kernel侧有BF16→FP32转换？
    │       ├─ v2是否缺少相同的特化或适配？
    │
    ├─ [原有] 第二步：检查中间计算精度
    │   ├─ FP16/BF16 Cast→FP32 计算路径是否正确？
    │   ├─ 是否有未升精度的中间运算（如直接 Add<half>）？
    │   └─ 验证：将 FP16 路径的中间计算全部用 FP32，观察结果
    │
    ├─ [原有] 第三步：检查 Cast RoundMode
    │   ├─ half→float 应使用 CAST_NONE
    │   ├─ float→half 应使用 CAST_ROUND
    │   └─ 验证：对比 Cast 前后的数值
    │
    ├─ [原有] 第四步：检查 Pipeline 同步
    │   ├─ FP16/BF16 路径有额外的 Cast 操作，Cast 后是否 EnQue/DeQue？
    │   ├─ FP32 路径无 Cast，天然无此同步问题
    │   └─ 验证：在 Cast 后加 PipeBarrier，若正确则确认同步问题
    │
    └─ [原有] 第五步：检查 Buffer 大小
        ├─ FP16/BF16 路径需额外 Cast buffer（2× innerDim × sizeof(float)）
        ├─ FP32 路径不需要 Cast buffer
        └─ 验证：检查 Tiling 中 castBuf 大小计算
```

**典型案例：BiasType 模板特化缺失**

```cpp
// common_def.h（问题代码）
template <class T>
struct BiasType {
    using type = float;  // 默认类型
};

template <>
struct BiasType<half> {
    using type = half;  // FP16特化存在
};

// ❌ 缺少 BF16 特化 → BiasType<bfloat16_t>::type 推导为 float
// 导致：bias 类型不匹配 → 整个计算链精度错误

// ✅ 修复：添加 BF16 特化
template <>
struct BiasType<bfloat16_t> {
    using type = bfloat16_t;
};
```

**临时调试方法**：
```cpp
DataCopy(x, gm, size);
PipeBarrier<PIPE_ALL>();  // 临时加，如果结果正确说明是同步问题
Compute(x);
```

**如果 PipeBarrier 能解决问题，说明是同步问题** → 修复方案：改为 EnQue/DeQue 机制

| 误区 | 正确理解 |
|-----|---------|
| AllocTensor 后数据就可用 | AllocTensor 只分配内存，不等待搬运 |
| DataCopy 是同步的 | DataCopy 是异步 DMA，立即返回 |
| 不用 EnQue/DeQue 也能正常工作 | 必须用 EnQue/DeQue 或 PipeBarrier 同步 |
| PipeBarrier 性能好 | PipeBarrier 是全流水线停顿，性能差 |

### 诊断模式："BF16 通过，但 FP16/FP32 失败"

这是一个有价值的诊断信号，可能由两类原因导致：

**原因1：API 不支持导致 fallback 路径差异**。部分 Ascend C 算术/归约 API 不支持 BF16，开发者为 BF16 实现更简单的 fallback 路径。BF16 fallback 通过说明逻辑正确，问题出在 FP16/FP32 路径中调用的复杂 API 上。

**原因2：精度阈值 / 数值范围差异**。BF16 (mantissa 7bit, 指数范围同 FP32) 与 FP16 (mantissa 10bit, 指数范围更小) 精度特性不同：BF16 不易溢出但尾数精度低，FP16 易溢出但尾数精度高。如果验证阈值（rtol / atol）未区分适配，或 FP16 发生溢出而 BF16 没有，就会出现 BF16 通过但 FP16 失败。

```
确认: BF16通过，FP16/FP32失败
    │
    ├─ [原因1] API fallback 路径差异
    │   ├─ 搜索代码中 if constexpr (std::is_same_v<T, bfloat16_t>) 分支
    │   ├─ BF16 走的 fallback 路径 vs FP16/FP32 的主路径，差异在哪里？
    │   ├─ 列出 FP16 / FP32 路径中使用但 BF16 路径未使用的 API
    │   ├─ 逐个验证差异 API 的参数（mask、repeatTime、stride）
    │   └─ 临时将 FP16 路径改为与 BF16 相同的 fallback 实现，观察是否通过
    │
    ├─ [原因2] 精度阈值 / 数值范围差异
    │   ├─ FP16 是否溢出？（FP16 max ≈ 65504，BF16 指数范围同 FP32）
    │   ├─ 验证阈值是否按 dtype 区分？
    │   │   ├─ BF16: rtol=1e-2 级别（mantissa 仅 7bit）
    │   │   └─ FP16: rtol=1e-3 级别（mantissa 10bit）
    │   └─ 检查中间计算是否因 FP16 的更高精度要求暴露了算法缺陷
    │
    └─ 交叉验证
        ├─ 检查 asc-devkit 文档确认相关 API 是否支持 BF16
        ├─ 如果 API 不支持 BF16 → 优先按原因1排查
        └─ 如果 API 支持 BF16（BF16/FP16 走相同路径）→ 优先按原因2排查
```

详细说明见 [references/common-traps.md](references/common-traps.md)

---

## 调试策略层级（修订版）

```
调试方法
    │
    ├─ 快速方法（优先尝试，≤7次）
    │   ├─ 类型推导分析 → 检查模板特化 ⭐⭐⭐（新增）
    │   ├─ 版本对比分析 → 发现差异 ⭐⭐（新增）
    │   ├─ 误差分布分析 → 识别误差模式
    │   ├─ Printf 特定位置 → 缩小范围
    │   └─ 常见陷阱排查 → 对症下药
    │
    └─ 二分调试（保底手段）
        └─ 快速方法尝试≥7次或方法穷尽时立即切换
```

> **重要原则**：不要盲目试错超过 7 次

---

## 问题定位方法（修订版）

### 1. 对比法（与工作的代码对比）

找到正常工作的代码，逐行对比差异

### 2. 版本对比分析法 ⭐⭐（新增）

**适用场景**：v1版本通过，v2版本失败；用户提示"某个版本没问题"

**对比步骤**：
```bash
# 1. 定位差异文件
diff -rq v1_dir/ v2_dir/ | grep "Files.*differ"

# 2. 对比关键代码段
diff -u v1/common_def.h v2/common_def.h

# 3. 分析差异影响
# - 模板特化差异？
# - API调用差异？
# - 精度处理差异？

# 4. 确认缺失逻辑
# - v1是否有特殊适配？
# - v2是否缺少相同逻辑？
```

### 3. 边界二分法

记录通过/失败的临界点，分析分支选择

### 3. 数值验证法

不要相信估算公式，用代码计算实际值

### 4. Buffer 调试要点

| 问题 | 表现 | 解决方案 |
|------|------|----------|
| VECIN 用于输出 | 输出等于输入 | 输出必须用 VECOUT 队列 |
| Buffer 未释放 | 核心挂起/超时 | 循环内 Alloc 后必须 Free |
| Double Buffer 漏算 | 阈值错误 | 计算阈值时 ×2 |

详细定位流程见 [references/diagnosis-workflow.md](references/diagnosis-workflow.md)

---

## 精度标准来源优先级

1. **优先级1**：算子开发 Plan 中明确的精度要求
2. **优先级2**：华为昇腾官方精度标准文档
3. **优先级3**：本 Skill 默认值（仅作兜底）

| 数据类型 | rtol | atol |
|---------|------|------|
| FP16 | 1e-3 | 1e-4 |
| FP32 | 1e-5 | 1e-6 |
| INT | - | 0 |

---

## Agent 使用指南

### 调试计数规则

```
计数器 = 0
每次尝试快速方法（类型推导分析/版本对比/误差分析/Printf/陷阱排查）→ 计数器+1
当 计数器 >= 7 或 快速方法穷尽 → 立即切换二分调试
```

> **💡 经验建议**：如果多次尝试未取得进展（失败用例数量未减少），建议：
> 1. 检查是否清理了编译缓存（`rm -rf build/ $HOME/atc_data/kernel_cache/`）
> 2. 验证修改后二进制 sha256 是否确实改变
> 3. 切换到完全不同的调试策略（如二分法降级到最小工作路径）
> 4. **优先检查模板特化与类型推导**（新增）

### 调试总结要求

每步调试成功后**必须**形成总结：

- 文档描述不清晰的地方
- 需要改进的地方及推荐方案
- 给 Agent 造成困扰的点
- 调试过程记录

总结模板：[references/debug-summary-template.md](references/debug-summary-template.md)

### 检查清单（修订版）

**调试阶段**：
- [ ] 已固定最小可复现用例
- [ ] 已检索 asc-devkit 认 API 用法 ⭐
- [ ] 已清理缓存和临时文件
- [ ] **已检查模板特化与类型推导**（输入dtype vs 实际推导dtype）⭐⭐⭐ **[新增]**
- [ ] **已对比版本差异**（v1/v2 或 工作版本/失败版本）⭐⭐ **[新增]**
- [ ] **已排查流水线同步问题**（DataCopy 后是否 EnQue/DeQue）⭐⭐⭐
- [ ] **已排查输出全为 0 问题**（DataCopy 对齐 / GlobalTensor.SetValue → LocalTensor.SetValue + DataCopyPad）⭐⭐⭐
- [ ] 对比官方示例与当前实现
- [ ] 检查 Cast RoundMode（如有 Cast 操作）
- [ ] ⭐NEW：**已排查多路径实现一致性**（CPU vs HCCL vs NPU）⭐⭐⭐
- [ ] ⭐NEW：**已检查参数语义一致性**（trans_*等状态标志）⭐⭐⭐
- [ ] ⭐NEW：**已检查量化场景scale维度**（权重转置后scale匹配）⭐⭐
- [ ] ⭐NEW：**已检查before/after状态管理**（是否有状态丢失）⭐⭐
- [ ] 尝试次数 < 7
- [ ] 达到阈值立即切换二分调试

---

## 参考资料

### 核心诊断
- **[precision-phenomenon-mapping.md](references/precision-phenomenon-mapping.md)** - 现象-根因映射表（基于28个真实案例）⭐

### 工作流程
- [diagnosis-workflow.md](references/diagnosis-workflow.md) - 完整诊断工作流程
- [binary-search-debug.md](references/binary-search-debug.md) - 二分调试详细指南

### 问题诊断
- [common-traps.md](references/common-traps.md) - 常见精度陷阱详解
- [best-practices.md](references/best-practices.md) - 最佳实践

### 调试工具
- [printf-debug.md](references/printf-debug.md) - Printf 调试法
- [data-comparison.md](references/data-comparison.md) - 数据对比法
- [tools-reference.md](references/tools-reference.md) - 工具和命令参考（含模板特化检查命令）

### 检查脚本
- [scripts/check_template_specialization.py](scripts/check_template_specialization.py) - 模板特化完整性检查 ⭐⭐⭐（新增）
- [scripts/error_analysis.py](scripts/error_analysis.py) - 误差分析脚本
- [scripts/gen_boundary_test.py](scripts/gen_boundary_test.py) - 边界值测试数据生成

### 实战案例
- [case-studies.md](references/case-studies.md) - 实战调试案例（含案例13：模板特化缺失）⭐⭐⭐
- [debug-summary-template.md](references/debug-summary-template.md) - 调试总结模板
