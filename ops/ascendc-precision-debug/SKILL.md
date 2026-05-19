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
        ├─ [第0步] ⭐ 检查是否有多路径实现？
        │   ├─ 搜索 get_cpu、get_hccl_mm、get_npu、get_graph
        │   ├─ 存在多路径 → 对比路径间参数传递 ⭐⭐⭐
        │   │   ├─ 检查权重传递：before_trans vs after_trans
        │   │   ├─ 检查参数语义：trans_* 标志含义是否一致
        │   │   ├─ 检查量化维度：scale 是否匹配权重变化
        │   │   └─ 发现不一致 → 统一参数处理逻辑
        │   └─ 无多路径 → 继续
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

---

## 常见陷阱速查

| 陷阱 | 症状 | 解决方案 |
|-----|------|----------|
| **流水线同步缺失** | 输出全0或随机错误 | DataCopy 后必须 EnQue/DeQue 同步 ⭐⭐⭐ |
| **DataCopy 非对齐** | 小规模数据全0/异常 | 使用 DataCopyPad ⭐⭐⭐ |
| **GlobalTensor.SetValue** | 输出全为0 | 改用 LocalTensor.SetValue + DataCopyPad 搬出到 GM ⭐⭐⭐ |
| **Cast RoundMode** | Cast后数据混乱 | half→float用CAST_NONE，float→half用CAST_ROUND ⭐ |
| FP16 精度不足 | 简单计算也有误差 | 关键中间值用 FP32 |
| exp/log 溢出 | 出现 Inf 或 NaN | 先减最大值再计算 |
| 减法抵消 | a≈b 时 a-b 误差大 | 使用数值稳定等价公式 |
| Reduce 误差 | Reduce 结果比逐元素误差大 | 使用 FP32 累加器 |
| 除零风险 | NaN 或异常大值 | 添加 epsilon 保护 |

### 流水线同步调试

**核心问题**：DataCopy/DataCopyPad 是异步 DMA 操作，直接在搬运后的数据上做 Vector 计算可能读到未完成的数据！

```cpp
// ❌ 错误：AllocTensor 后直接用
LocalTensor<T> x = inQueue.AllocTensor<T>();
DataCopy(x, gm, size);
Compute(x);  // 错！可能读到未完成搬运的数据

// ✅ 正确：DeQue 后再计算
LocalTensor<T> x = inQueue.AllocTensor<T>();
DataCopy(x, gm, size);
inQueue.EnQue(x);
LocalTensor<T> xIn = inQueue.DeQue<T>();  // 等待搬运完成
Compute(xIn);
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

详细说明见 [references/common-traps.md](references/common-traps.md)

---

## 调试策略层级

```
调试方法
    │
    ├─ 快速方法（优先尝试，≤7次）
    │   ├─ 误差分布分析 → 识别误差模式
    │   ├─ Printf 特定位置 → 缩小范围
    │   └─ 常见陷阱排查 → 对症下药
    │
    └─ 二分调试（保底手段）
        └─ 快速方法尝试≥7次或方法穷尽时立即切换
```

> **重要原则**：不要盲目试错超过 7 次

---

## 问题定位方法

### 1. 对比法（与工作的代码对比）

找到正常工作的代码，逐行对比差异

### 2. 边界二分法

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
每次尝试快速方法（误差分析/Printf/陷阱排查）→ 计数器+1
当 计数器 >= 7 或 快速方法穷尽 → 立即切换二分调试
```

### 调试总结要求

每步调试成功后**必须**形成总结：

- 文档描述不清晰的地方
- 需要改进的地方及推荐方案
- 给 Agent 造成困扰的点
- 调试过程记录

总结模板：[references/debug-summary-template.md](references/debug-summary-template.md)

### 检查清单

**调试阶段**：
- [ ] 已固定最小可复现用例
- [ ] 已检索 asc-devkit 确认 API 用法 ⭐
- [ ] 已清理缓存和临时文件
- [ ] **已排查流水线同步问题**（DataCopy 后是否 EnQue/DeQue）⭐⭐⭐
- [ ] **已排查输出全为 0 问题**（DataCopy 对齐 / GlobalTensor.SetValue → LocalTensor.SetValue + DataCopyPad）⭐⭐⭐
- [ ] 对比官方示例与当前实现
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
- [tools-reference.md](references/tools-reference.md) - 工具和命令参考

### 实战案例
- [case-studies.md](references/case-studies.md) - 实战调试案例
- [debug-summary-template.md](references/debug-summary-template.md) - 调试总结模板
