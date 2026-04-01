---
name: precision-verify-and-debug
description: "算子精度验证与调试。先验证精度（生成 golden reference + 对比算子输出），失败时半自动化定位根因（自动插入调试代码到 kernel、编译运行、解析结果）。支持 ascend950（cannsim 仿真）和 ascend910b（真机/TTK）。触发：'精度验证'、'精度调试'、'精度定位'、'precision'、'verify accuracy'、'golden reference'。"
---

# 精度验证与调试（precision-verify-and-debug）

两阶段 skill：Phase 1 验证精度，Phase 2 定位根因。支持 ascend950 和 ascend910b。

## 前提条件

1. 算子已编译通过（`Build binary success` + `Build package success`）
2. 算子已安装到 CANN vendors 目录
3. spec.json 和算子源码可用

## Phase 1: 精度验证（Verify）

### Step 1.1: 收集信息

从用户获取或从上下文推断：

| 信息 | 来源 |
|------|------|
| 算子名 | 用户指定 / 当前会话上下文 |
| 目标平台 | ascend950 / ascend910b |
| spec.json 路径 | `output/<op_name>/spec.json` |
| 算子代码目录 | `ops-*/.../<op_name>/` |
| 已有输出 | precision_report.json / TTK 结果 / cannsim 输出 / aclnn example 输出 |

### Step 1.2: 执行算子获取实际输出

按平台路由，**调用已有 skill**：

| 平台 | 执行方式 | 调用 |
|------|---------|------|
| ascend950 | cannsim 仿真 | 调用 `cannsim` skill |
| ascend910b | TTK 真机 | 调用 `ttk` skill |
| ascend910b | aclnn example | 编译运行 C++ test binary |

如果用户已有算子输出（.bin 文件、TTK result CSV、cannsim log），直接解析，跳过执行。

### Step 1.3: 生成 Golden Reference

基于 `spec.json` 和算子源码，生成 Python golden 脚本：

```python
# golden_<op_name>.py
import numpy as np
import struct

def golden_<op_name>(inputs, attrs):
    """与 kernel 完全等价的计算逻辑"""
    # 1. 解析输入
    # 2. 逐步骤计算（与 kernel 一一对应）
    # 3. 返回输出
    return [output]
```

**精度模拟要求**（参考 `references/precision_methodology.md`）：
- BF16：使用 truncation（截断低 16 位），不是 round-to-nearest
- FP8 E4M3：饱和处理（超范围 clamp 到 max）
- MXFP8：block 量化流程（取 block 最大值 → 共享指数 → 逐元素量化）
- 搬运类算子：golden 就是带 pad/transpose 的 numpy 操作，无需精度模拟

工具函数：`scripts/precision_verify_template.py` 提供 bf16/fp8/mxfp8 的编解码函数。

### Step 1.4: 逐元素精度对比

| 数据类型 | 精度标准 | 说明 |
|---------|---------|------|
| fp8 (E4M3/E5M2) | bit-exact | 完全一致 |
| e8m0 (共享指数) | bit-exact | 完全一致 |
| bf16 | ≤ 1 ULP | 允许最后一位单元差异 |
| fp16 | ≤ 1 ULP | 允许最后一位单元差异 |
| fp32 | relative < 1e-6 | 相对误差 |
| int8/int32 | exact | 整数完全一致 |

ULP 计算方法见 `references/precision_methodology.md`。

### Step 1.5: 生成精度报告

输出：`output/<op_name>/precision_report.json`

```json
{
  "op_name": "<op_name>",
  "platform": "ascend910b",
  "status": "PASS|FAIL",
  "test_cases": [
    {
      "name": "case_1",
      "input_shapes": [...],
      "output_shape": [...],
      "dtype": "fp32",
      "total_elements": 1536,
      "match_count": 1536,
      "max_diff": 0.0,
      "first_mismatch": null,
      "status": "PASS"
    }
  ],
  "failure_pattern": null
}
```

### Step 1.6: 判定

- **PASS**（所有 test case 通过）→ 报告结果，结束
- **FAIL**（任一 test case 失败）→ 分析失败模式，进入 Phase 2

---

## Phase 2: 精度调试（Debug）

**核心原则：不要猜测。每个假设必须有打印数据支撑。逐步验证，一步确认后再进入下一步。**

### Step 2.0: 前置检查 — OPC 编译验证

**每次调试前必须先执行此步。**

检查项：
1. 最近一次 build 日志是否包含 `Build binary success`（不仅仅是 `Build package success`）
2. kernel `.o` 文件时间戳是否晚于 kernel 源码修改时间
3. 不通过 → 执行完整清理重编：`rm -rf build build_out && bash build.sh ...`

详见 `references/debug_code_templates.md` Step 0。

### Step 2.1: 失败模式分析

读取 Phase 1 的 precision_report.json，自动分类失败模式：

| 模式 | 判定条件 | 首选调试路径 |
|------|---------|-------------|
| 全零 | >95% 输出为 0 | Step 2.2 → Step 2.5 |
| 系统偏移 | diff 均匀，std 小 | Step 2.2 |
| 部分错位 | 前 N 正确后面错 | Step 2.2 → Step 2.4 |
| 随机垃圾 | diff 极大无规律 | Step 2.0 → Step 2.2 |
| 非确定性 | 多次运行不同 | Step 2.0 → Step 2.5 |
| 微小差异 | < 数个 ULP | 通常非 bug，调整阈值 |

详细模式描述和根因分析见 `references/debug_patterns.md`。

### Step 2.2: Tiling Data 验证

**目标**：确认 kernel 收到的 tiling 参数与 host 设置的一致。

**自动流程**：
1. 读取 `<op_name>_struct.h`，解析 TilingData 字段列表
2. 生成 SetValue dump 代码（模板见 `references/debug_code_templates.md` Step 1）
3. 插入 `<op_name>.cpp`（`GET_TILING_DATA_WITH_STRUCT` 之后）
4. 编译安装（**确认 `Build binary success`**）
5. 运行算子
6. 读取 output 前 N 个 uint32，对比期望值
7. 还原代码

**异常判断**：
- 所有字段为 0 → OPC 编译失败（跑的旧 binary）或 GET_TILING_DATA_WITH_STRUCT 解析失败
- 字段值从某位置开始全部错位 → host/kernel struct 字段不匹配
- 个别字段不对 → tiling 计算逻辑 bug

### Step 2.3: GM 地址验证

**目标**：确认 kernel 入口函数收到的 GM_ADDR 参数与 host 分配的 device pointer 一致。

**自动流程**：
1. 读取 `<op_name>.cpp` kernel 入口参数列表
2. 生成地址 dump + 首元素读取代码（模板见 Step 2）
3. 插入、编译、运行、解析、还原
4. 对比 host 侧 device pointer 与 kernel 侧地址

**异常判断**：
- 地址不匹配 → kernel 参数顺序与 `_def.cpp` 不一致
- 首元素值不对 → 数据未正确 H2D 传输

### Step 2.4: CopyIn UB 数据验证

**目标**：确认 DataCopy(GM→UB) 正确搬运了输入数据到 UB。

**自动流程**：
1. 在 CopyInRows 的 DataCopy 之后插入 UB 数据读取代码（模板见 Step 3）
2. 使用 `PipeBarrier<PIPE_MTE2>()` 等待搬运完成
3. 用 `ReinterpretCast<uint32_t>().GetValue()` 读取 UB 数据的 bit pattern
4. 写到 output 特定位置（不干扰正常流程，**此步不加 early return**）
5. 编译运行后对比 UB 数据与输入 GM 的期望值

**异常判断**：
- UB 全零 → DataCopy 未执行（参数错误或 TQue 未正确 Alloc）
- UB 数据与 GM 不一致 → DataCopy offset 计算错误

### Step 2.5: CopyOut 写入验证

**目标**：确认 DataCopy(UB→GM) 正确将数据写到 output。

**自动流程**：
1. 在 CopyOutRows 的 DataCopy 前读取待写出的 UB 数据
2. 写到 output 尾部作为 debug 区域
3. 编译运行后检查：
   - debug 区域的 UB 数据是否正确
   - output 正常区域是否被正确写入

**异常判断**：
- UB 数据正确但 output 全零 → **Pipeline 同步问题**
  - 检查 DataCopy 的 source buffer 是 VECIN 还是 VECOUT
  - ascend910b: VECIN→GM 需要 HardEvent 同步或 3-stage pipeline
  - 详见 `references/debug_patterns.md` 平台特有问题
- UB 数据正确、output 部分正确 → DataCopy offset 或 stride 计算错误

### Step 2.6: 根因匹配与修复建议

当 Step 2.2-2.5 发现异常时，自动匹配 `references/debug_patterns.md` 中的根因模式库。

给出：
1. 最可能的根因（含置信度）
2. 具体的修复建议（含代码示例）
3. 修复后的验证方法

询问用户是否执行修复 → 修复后重新进入 Phase 1 验证。

---

## 调试循环协议

```
for step in [2.0, 2.2, 2.3, 2.4, 2.5]:
    自动生成调试代码（参考 debug_code_templates.md）
    插入 kernel 源码（保存备份）
    编译（确认 Build binary success）
    安装
    运行算子
    解析 output 中的 debug 数据
    还原代码（从备份恢复）

    if 发现异常:
        匹配根因模式库（debug_patterns.md）
        给出修复建议
        → 用户确认修复 → 重新 Phase 1 验证
        break
    else:
        报告本步正常，继续下一步

if 所有步骤正常但精度仍 FAIL:
    报告："搬运链路正常，问题在计算逻辑。建议人工检查 kernel 核心计算代码。"
```

**每步之间不跳步**。即使怀疑是后面步骤的问题，也从 Step 2.0 开始逐步确认。

---

## 资源

| 文件 | 说明 |
|------|------|
| `references/precision_methodology.md` | 精度对比方法论（BF16/FP8/MXFP8 模拟） |
| `references/debug_patterns.md` | 常见根因模式库（6 类失败模式 + 平台特有问题） |
| `references/debug_code_templates.md` | 调试代码模板（5 个 Step 的代码生成规则） |
| `scripts/precision_verify_template.py` | Python 工具函数（bf16/fp8 编解码） |

## 产出文件

| 文件 | 阶段 | 说明 |
|------|------|------|
| `output/<op>/golden_<op>.py` | Phase 1 | Golden reference 脚本 |
| `output/<op>/precision_report.json` | Phase 1 | 精度对比报告 |
| `output/<op>/debug_report.json` | Phase 2 | 调试过程记录 |
