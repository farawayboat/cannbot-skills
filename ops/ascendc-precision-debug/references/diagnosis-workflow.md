# 精度问题诊断工作流程

## 系统化调试流程

```
┌─────────────────────────────────────────────────────┐
│ 1. 问题定位：确认是精度问题还是功能错误              │
└─────────────────────────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────┐
│ 2. 误差分析：分析误差分布和模式                      │
│    - 统计误差特征（最大值、均值、分布）              │
│    - 识别误差模式（系统性/随机/边界）               │
└─────────────────────────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────┐
│ 3. 最小化复现：构造最小测试用例                      │
│    - 单个值、边界值、特殊值                          │
│    - 逐步增加复杂度                                  │
└─────────────────────────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────┐
│ 4. 中间结果检查：逐步对比每个计算步骤                │
│    - Printf 输出中间值                               │
│    - CPU vs NPU 对比                                 │
│    - 定位首个差异点                                   │
└─────────────────────────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────┐
│ 5. 根因分析：理解差异原因                            │
│    - API 精度限制？                                   │
│    - 数值稳定性问题？                                 │
│    - 实现逻辑问题？                                   │
└─────────────────────────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────┐
│ 6. 解决方案：实施针对性修复                          │
│    - 调整计算顺序                                    │
│    - 提升关键路径精度                                │
│    - 使用稳定算法变体                                │
└─────────────────────────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────┐
│ 7. 验证修复：全面测试确保解决                        │
│    - 原有问题测试用例                                │
│    - 扩展测试用例                                    │
│    - 性能影响评估                                    │
└─────────────────────────────────────────────────────┘
```

## 详细步骤说明

### 第1步：问题定位

**目标**：确认是精度问题还是功能错误

| 类型 | 特征 | 处理方向 |
|-----|------|---------|
| 功能错误 | 结果完全不对、数量级错误 | 检查公式实现、API 调用 |
| 系统性偏差 | 整体偏大/偏小、比例错误 | 检查常量、系数 |
| 精度问题 | 结果接近但有误差 | 精度调试流程 |
| 边界问题 | 特定数值范围错误 | 检查特殊值处理 |

### 第2步：误差分析

**误差模式识别**：

```python
import numpy as np

# 基础误差统计
errors = abs(pred - truth)
print(f"最大误差: {errors.max():.6f}")
print(f"平均误差: {errors.mean():.6f}")
print(f"95分位误差: {np.percentile(errors, 95):.6f}")
print(f"中位数误差: {np.median(errors):.6f}")

# 找出误差最大的样本
worst_idx = errors.argmax()
print(f"最差样本: idx={worst_idx}, pred={pred[worst_idx]}, truth={truth[worst_idx]}")

# 相对误差分析
rel_errors = abs(pred - truth) / (abs(truth) + 1e-9)
print(f"最大相对误差: {rel_errors.max():.2e}")
print(f"平均相对误差: {rel_errors.mean():.2e}")

# 误差分布分析
print(f"误差 > 1e-3 的比例: {(errors > 1e-3).sum() / len(errors) * 100:.2f}%")
print(f"误差 > 1e-4 的比例: {(errors > 1e-4).sum() / len(errors) * 100:.2f}%")
```

**误差模式判断**：
- **系统性偏差**：误差符号一致（全部正或全部负）→ 公式/常量问题
- **随机误差**：误差符号随机、分布均匀 → 数值精度问题
- **聚集误差**：特定数值范围误差大 → 边界条件/特殊值处理问题
- **稀疏大误差**：大部分正确，个别错误 → 特殊输入触发

### 第3步：最小化复现

**测试顺序**：

```python
# 1. 单元素测试（最简单）
test_input = np.array([1.5], dtype=np.float32)

# 2. 小规模对齐测试（32字节对齐 + FP32）
test_input = np.random.rand(8, 16).astype(np.float32)  # 尾轴16=8*4字节

# 3. 边界值测试
boundary_cases = {
    "零值": 0.0,
    "极小值": 1e-10,
    "小值": 1e-6,
    "正常值": 1.0,
    "大值": 1e6,
    "极大值": 1e10,
    "负值": -1.0,
    "FP16饱和": 65504.0,
}

# 4. 非对齐测试
test_input = np.random.rand(8, 17).astype(np.float32)

# 5. FP16 精度测试
test_input = np.random.rand(8, 16).astype(np.float16)
```

### 第4步：中间结果检查

参见 [binary-search-debug.md](binary-search-debug.md) 二分调试详细指南

### 第5步：根因分析

**常见根因分类**：

| 根因类型 | 典型表现 | 排查方向 |
|---------|---------|---------|
| API 精度限制 | FP16 误差明显大于 FP32 | 数据类型精度不足 |
| 数值稳定性 | 大数/小数处理不当 | 算法数值稳定性 |
| 实现逻辑 | 特定输入模式错误 | 边界条件处理 |
| 硬件约束 | 特定规模错误 | 对齐、最小元素数 |

### 第6步：解决方案

根据根因选择对应解决方案，参见 [common-traps.md](common-traps.md)

### 第7步：验证修复

**验证清单**：
- [ ] 原问题测试用例通过
- [ ] 边界值测试通过
- [ ] 多种输入规模测试通过
- [ ] FP16 和 FP32 都验证
- [ ] 性能影响可接受
- [ ] 回归测试通过

## 调试计数规则

```
调试计数器 = 0

快速方法列表（每次尝试计数器+1）：
1. 类型推导分析（新增）⭐⭐⭐
2. 版本对比分析（新增）⭐⭐
3. 误差分布分析
4. Printf 特定位置
5. 检查 FP16 精度陷阱
6. 检查 exp/log 溢出
7. 检查减法抵消
8. 检查 Reduce 精度
9. 检查除零问题
10. 检查硬件约束

当 计数器 >= 7 或 所有快速方法已尝试：
    → 切换到二分调试
```

---

## 版本对比分析法 ⭐⭐（新增）

### 适用场景
- v1版本通过，v2版本失败
- 已有工作版本，新版本失败
- 类似算子有参考实现
- 用户提示"某个版本没问题"

### 对比步骤

#### Step 1：定位差异文件

```bash
# 递归对比目录
diff -rq v1_dir/ v2_dir/ | grep "Files.*differ"

# 输出示例：
# Files v1_dir/common_def.h and v2_dir/common_def.h differ
# Files v1_dir/op_kernel/kernel.cpp and v2_dir/op_kernel/kernel.cpp differ
```

#### Step 2：对比关键代码段

```bash
# 详细对比
diff -u v1/common_def.h v2/common_def.h

# 使用 vimdiff 可视化对比
vimdiff v1/common_def.h v2/common_def.h
```

#### Step 3：分析差异影响

| 差异类型 | 影响范围 | 诊断方向 |
|---------|---------|---------|
| 模板特化差异 | 类型推导 | Priority 0 检查 |
| API调用差异 | 精度处理 | Priority 3 检查 |
| 精度阈值差异 | 验证标准 | Priority 4 检查 |
| 适配逻辑差异 | 整体计算链 | 确认是否缺失关键适配 |

#### Step 4：确认缺失逻辑

```bash
# 查找 v1 中的特殊适配
grep -rn "bfloat16_t" v1_dir/ --include="*.h" --include="*.cpp"
grep -rn "if constexpr.*bfloat16" v1_dir/ --include="*.cpp"

# 对比 v2 是否缺少相同逻辑
grep -rn "bfloat16_t" v2_dir/ --include="*.h" --include="*.cpp"
```

### 典型案例

**matmulreducescatterv2 BF16精度问题**：

```bash
# Step 1：对比 common_def.h
diff v1/common_def.h v2/common_def.h

# 发现：v2缺少 BiasType<bfloat16_t> 特化

# Step 2：检查 v1 是否有 kernel 侧适配
grep -rn "bfloat16" v1/op_kernel/ --include="*.cpp"

# 发现：v1 kernel有 BF16→FP32 转换逻辑

# Step 3：确认 v2 缺失
grep -rn "bfloat16" v2/op_kernel/ --include="*.cpp"

# 确认：v2 既缺少模板特化，也缺少 kernel 适配

# 结论：根因是模板特化缺失
```

---

## 模板特化检查流程 ⭐⭐⭐（新增）

### Step 1：识别关键模板

```bash
# 搜索所有模板定义
grep -rn "template.*struct" --include="*.h" | grep -i "bias\|dtype\|type"

# 常见模板列表：
# - BiasType
# - OffsetType  
# - ScaleType
# - DtypeTraits
# - ComputeType
```

### Step 2：检查特化完整性

```bash
# 对每个模板，检查所有支持的 dtype
for template in BiasType OffsetType ScaleType; do
    for dtype in half bfloat16_t float int8_t; do
        grep -rn "struct ${template}<${dtype}>" --include="*.h"
    done
done
```

### Step 3：分析默认定义

```cpp
// 检查默认模板定义是否合理
template <class T>
struct BiasType {
    using type = float;  // 默认为 float，可能导致 BF16 推导错误
};

// 理想做法：默认类型应与输入类型一致
template <class T>
struct BiasType {
    using type = T;  // 默认保持原类型
};
```

### Step 4：验证类型推导

```cpp
// 编译时类型检查（调试代码）
template <typename T>
void PrintTypeDeduction() {
    using ActualT = typename BiasType<T>::type;
    printf("Input: %s -> Deduced: %s\n", typeid(T).name(), typeid(ActualT).name());
}

// 调用验证
PrintTypeDeduction<half>();        // Expected: half -> half
PrintTypeDeduction<bfloat16_t>();  // Expected: bfloat16_t -> bfloat16_t
PrintTypeDeduction<float>();       // Expected: float -> float
```
