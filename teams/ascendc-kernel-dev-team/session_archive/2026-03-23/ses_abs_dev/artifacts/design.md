# Abs 算子设计与实施文档

---

## 0. 概述

### 0.0 需求类型判断

| 项目 | 内容 |
|-----|------|
| 需求类型 | 特定用例 |
| 判断依据 | 用户明确指定 shape=[1,128]、[4,2048]、[32,4096]，dtype=float16 |
| 影响范围 | Phase 2/3 测试只验证用户指定的 shape/dtype，不泛化 |

### 0.1 基本信息

| 项目 | 内容 |
|-----|------|
| 算子名称 | abs |
| 算子类别 | Elementwise 逐元素类 |
| 需求类型 | 特定用例 |
| 支持数据类型 | float16 (half) |
| 支持服务器 | A2/A3 |
| 特殊约束 | 无 |

### 0.2 算子类别识别

- **类别**：Elementwise 逐元素类
- **判断依据**：
  - 输入输出 Shape 相同
  - 每个元素独立计算，无数据依赖
  - 一元运算，单输入

### 0.3 成熟方案查阅

- **是否查阅成熟方案**：是
- **参考文档**：
  - `asc-devkit/docs/api/context/Abs.md` - Abs API 官方文档
  - `asc-devkit/examples/01_simd_cpp_api/00_introduction/01_add/basic_api_memory_allocator_add/add.asc` - 逐元素算子实现模板

### 0.4 应用关键设计

| 设计项 | 成熟方案 | 应用到当前算子 |
|--------|---------|----------------|
| 多核切分 | 按元素总数均分 | totalElements / usedCoreNum |
| UB 切分 | 固定 TILE_LENGTH=4096 | 单次处理 4096 个元素 |
| Buffer 规划 | 双缓冲 + LocalMemAllocator | xLocalPing/Pong + yLocalPing/Pong |
| 流水线 | MTE2→V→MTE3 三级流水 | DataCopy→Abs→DataCopy |

---

## 1. 算子设计

### 1.1 数学公式

```
// 输入输出定义
输入: x - shape=[M, N], dtype=float16
输出: y - shape=[M, N], dtype=float16

// 数学公式
y[i] = |x[i]|  // 取绝对值
```

### 1.2 API 映射

| 数学操作 | 对应 API | 关键参数 | 数据布局 | 官方文档 |
|---------|---------|---------|---------|---------|
| 取绝对值 | `Abs(dst, src, count)` | count=元素个数 | 连续内存 | [Abs.md](../../../asc-devkit/docs/api/context/Abs.md) |

#### 1.2.1 API 语义验证

| API | 数据布局 | 功能需求 | API选择 | 限制条件 | 匹配 | 文档 |
|-----|---------|---------|---------|---------|-----|------|
| Abs | 连续内存，32字节对齐起始地址 | 逐元素取绝对值 | `Abs(dst, src, count)` | 输入输出 dtype 一致，地址32字节对齐 | ✅ | [链接](../../../asc-devkit/docs/api/context/Abs.md) |
| DataCopyPad | 连续内存 | GM↔UB 数据搬运 | `DataCopyPad(dst, src, params, padParams)` | 支持非对齐数据搬运 | ✅ | - |

**验证清单**：
- [x] 1. 数据布局确认（连续内存）
- [x] 2. 功能需求明确（逐元素取绝对值）
- [x] 3. 已查阅官方文档（Abs.md）
- [x] 4. 匹配验证（Abs API 支持半精度浮点）
- [x] 5. 已记录验证过程

### 1.3 数据流

```
输入 x (Global Tensor)
    ↓ DataCopyPad
输入 x (Local Tensor - UB)
    ↓ Abs
输出 y (Local Tensor - UB)
    ↓ DataCopyPad
输出 y (Global Tensor)
```

### 1.4 核心计算步骤

**核心计算步骤**：
```
1. DataCopyPad - 从 GM 搬运数据到 UB
2. Abs - 逐元素取绝对值
3. DataCopyPad - 从 UB 搬运结果到 GM
```

**关键设计要点**：
1. **Buffer 使用**：`xLocal`（输入）、`yLocal`（输出）
2. **API 选择**：使用 Level 2 API `Abs(dst, src, count)`，简洁高效
3. **参数含义**：`count` 为实际参与计算的元素个数
4. **优化技巧**：双缓冲 + 流水线并行

**参数使用规则**：
| 参数位置 | 用有效长度 | 用对齐长度 |
|---------|-----------|-----------|
| DataCopyPad count / Abs count | ✓ | ✗ |
| UB 数据偏移 / Buffer 大小 | ✗ | ✓ |

### 1.5 内存管理(Buffer 规划)

| Buffer 名称 | 用途 | 大小计算 | TPosition |
|------------|------|---------|-----------|
| xLocalPing | 输入缓冲(ping) | 4096 * sizeof(half) = 8KB | VECIN |
| xLocalPong | 输入缓冲(pong) | 4096 * sizeof(half) = 8KB | VECIN |
| yLocalPing | 输出缓冲(ping) | 4096 * sizeof(half) = 8KB | VECOUT |
| yLocalPong | 输出缓冲(pong) | 4096 * sizeof(half) = 8KB | VECOUT |

**总 UB 使用量**: 32 KB（远小于 192KB 限制）

---

## 2. 架构设计

### 2.1 多核切分策略

| 项目 | 说明 |
|-----|------|
| 切分维度 | 按总元素数均分到各核 |
| 单核任务量 | totalElements / usedCoreNum |
| 使用的核数 | 动态获取，最大 8 核 |
| 负载均衡方式 | 均分 |

**核数计算规范**：

```cpp
// Host 侧
int64_t availableCoreNum = 8;
aclrtGetDeviceInfo(deviceId, ACL_DEV_ATTR_VECTOR_CORE_NUM, &availableCoreNum);
uint32_t usedCoreNum = (totalElements < availableCoreNum * TILE_LENGTH) 
                       ? (totalElements + TILE_LENGTH - 1) / TILE_LENGTH 
                       : (uint32_t)availableCoreNum;

// Kernel 侧
blockIdx = AscendC::GetBlockIdx();
if (blockIdx >= tiling.usedCoreNum) return;
```

### 2.2 UB 切分策略

| 项目 | 说明 |
|-----|------|
| UB 容量 | 192KB (A2/A3) |
| 单次处理数据量 | 4096 个 half 元素 = 8KB |
| 是否需要分 chunk | 是（当 singleCoreLength > 4096 时） |
| chunk 大小计算公式 | `loopCount = singleCoreLength / TILE_LENGTH` |

### 2.3 分支场景覆盖

| 分支条件 | 处理策略 |
|---------|---------|
| 数据类型 | 仅支持 float16 |
| Shape 大小 | 支持 [1,128]、[4,2048]、[32,4096] |
| 对齐情况 | 数据搬运起始地址需要32字节对齐 |
| 边界情况 | 处理非 TILE_LENGTH 整数倍的尾部数据 |

### 2.4 类别特有设计

**算子类别**: Elementwise 逐元素类

#### 2.4.1 标准逐元素处理

**适用场景**：所有 shape

**核心流程伪代码**：

```cpp
__aicore__ inline void Process() {
    AscendC::LocalMemAllocator<AscendC::Hardware::UB> ubAllocator;
    
    // 双缓冲分配
    AscendC::LocalTensor<half> xLocalPing = ubAllocator.Alloc<half, TILE_LENGTH>();
    AscendC::LocalTensor<half> xLocalPong = ubAllocator.Alloc<half, TILE_LENGTH>();
    AscendC::LocalTensor<half> yLocalPing = ubAllocator.Alloc<half, TILE_LENGTH>();
    AscendC::LocalTensor<half> yLocalPong = ubAllocator.Alloc<half, TILE_LENGTH>();
    
    // 设置事件同步标志
    AscendC::SetFlag<AscendC::HardEvent::MTE3_MTE2>(EVENT_ID0);
    AscendC::SetFlag<AscendC::HardEvent::MTE3_MTE2>(EVENT_ID1);
    
    for (uint32_t i = 0; i < loopCount; i++) {
        int32_t eventID = (i % 2 == 0) ? EVENT_ID0 : EVENT_ID1;
        AscendC::LocalTensor<half> &xLocal = (i % 2 == 0) ? xLocalPing : xLocalPong;
        AscendC::LocalTensor<half> &yLocal = (i % 2 == 0) ? yLocalPing : yLocalPong;
        
        // MTE3_MTE2 同步（双缓冲）
        AscendC::WaitFlag<AscendC::HardEvent::MTE3_MTE2>(eventID);
        
        // CopyIn: GM -> UB (use DataCopyPad for safe transfer)
        AscendC::DataCopyParams copyParams = {1, TILE_LENGTH * sizeof(half), 0, 0};
        AscendC::DataCopyPadParams padParams = {false, 0, 0, 0};
        AscendC::DataCopyPad(xLocal, xGm[i * TILE_LENGTH], copyParams, padParams);
        
        // MTE2_V 同步
        AscendC::SetFlag<AscendC::HardEvent::MTE2_V>(eventID);
        AscendC::WaitFlag<AscendC::HardEvent::MTE2_V>(eventID);
        
        // Compute: 核心计算 - 取绝对值
        AscendC::Abs(yLocal, xLocal, TILE_LENGTH);
        
        // V_MTE3 同步
        AscendC::SetFlag<AscendC::HardEvent::V_MTE3>(eventID);
        AscendC::WaitFlag<AscendC::HardEvent::V_MTE3>(eventID);
        
        // CopyOut: UB -> GM (use DataCopyPad for safe transfer)
        AscendC::DataCopyPad(yGm[i * TILE_LENGTH], yLocal, copyParams);
        
        // 设置下一次迭代的同步
        AscendC::SetFlag<AscendC::HardEvent::MTE3_MTE2>(eventID);
    }
    
    // 等待所有同步完成
    AscendC::WaitFlag<AscendC::HardEvent::MTE3_MTE2>(EVENT_ID0);
    AscendC::WaitFlag<AscendC::HardEvent::MTE3_MTE2>(EVENT_ID1);
}
```

**Buffer 需求**：

| Buffer 名称 | 用途 | 大小计算 |
|------------|------|---------|
| xLocalPing/Pong | 输入数据缓冲 | 4096 * 2B = 8KB × 2 |
| yLocalPing/Pong | 输出数据缓冲 | 4096 * 2B = 8KB × 2 |

---

## 3. NPU 优化

### 3.1 SIMD

- 使用 API：`AscendC::Abs`
- 数据宽度：每次迭代处理 128 个 half 元素（256Bytes）

### 3.2 Tiling 参数计算

| 参数 | 公式 | 说明 |
|------|------|------|
| TILE_LENGTH | 4096 | 固定 tile 大小 |
| loopCount | singleCoreLength / TILE_LENGTH | 每核循环次数 |
| usedCoreNum | min(availableCoreNum, totalElements/TILE_LENGTH) | 实际使用核数 |
| singleCoreLength | totalElements / usedCoreNum | 每核处理元素数 |

### 3.3 双缓冲

- 是否使用：是
- 缓冲区大小：每个缓冲 8KB（4096 个 half）
- 重叠策略：Ping-Pong 交替，隐藏数据搬运延迟

### 3.4 流水线

- 流水线阶段：MTE2(DataCopyPad) → V(Abs) → MTE3(DataCopyPad)
- 预期加速比：约 2x（搬运与计算重叠）

---

## 4. 实施计划

### 4.1 文件清单

#### 通用文件

| 序号 | 文件路径 | 说明 |
|------|---------|------|
| 1 | `ops/abs/docs/design.md` | 设计与实施文档（本文档） |
| 2 | `ops/abs/CMakeLists.txt` | 构建脚本 |
| 3 | `ops/abs/gen_golden.py` | Golden 数据生成脚本 |
| 4 | `ops/abs/run.sh` | 运行脚本 |

#### Kernel 文件

| 序号 | 文件路径 | 说明 |
|------|---------|------|
| 1 | `ops/abs/abs.asc` | 主入口 + 所有实现（简单算子单文件） |

### 4.2 测试计划

#### 功能测试矩阵

| 维度 | 测试值 | 覆盖场景 |
|------|-------|---------|
| Shape | [1,128] | 小 shape，单核处理 |
| Shape | [4,2048] | 中等 shape，多核处理 |
| Shape | [32,4096] | 大 shape，多核处理 |
| dtype | float16 | 半精度浮点 |

#### 测试用例

| 序号 | Shape | 元素总数 | 说明 |
|------|-------|---------|------|
| 1 | [1,128] | 128 | 最小 shape |
| 2 | [4,2048] | 8192 | 中等 shape |
| 3 | [32,4096] | 131072 | 大 shape |

#### 精度验证

- **验证方法**：与 numpy 输出对比
- **精度标准**：rtol=1e-3, atol=1e-3
- **验证项**：所有元素逐个比对

#### 边界测试

| 测试项 | 输入 | 预期输出 |
|--------|------|---------|
| 正数 | [1.0, 2.0, 3.0] | [1.0, 2.0, 3.0] |
| 负数 | [-1.0, -2.0, -3.0] | [1.0, 2.0, 3.0] |
| 零 | [0.0] | [0.0] |
| 混合 | [-2.0, 0.0, 3.0] | [2.0, 0.0, 3.0] |

### 4.3 风险评估

| 风险 | 可能性 | 影响 | 缓解措施 |
|------|--------|------|----------|
| FP16 精度损失 | 中 | 低 | 使用合理精度容差 |
| 对齐问题 | 低 | 中 | 确保起始地址32字节对齐 |

---

## 5. 确认清单

### 5.1 设计确认

- [x] 多核切分策略已确定
- [x] UB 切分策略已确定
- [x] Buffer 规划已完成
- [x] 分支场景已覆盖
- [x] 类别特有设计已完成

### 5.2 实施确认

- [x] 文件清单完整
- [x] 测试计划完整（功能 + 精度 + 边界）
- [x] 风险识别充分

---

## 6. 参考资源

- 官方示例: `asc-devkit/examples/01_simd_cpp_api/00_introduction/01_add/basic_api_memory_allocator_add/add.asc`
- API 文档: `asc-devkit/docs/api/context/Abs.md`
- 类别设计指南: 逐元素类算子设计（简单算子，无需复杂 Tiling）