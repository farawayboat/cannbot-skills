# 阶段一：需求分析与方案设计

## 1. 理解需求

- 设计算子原型（输入、输出、数据类型）
- 明确数学公式（如：sinh(x) = (e^x - e^(-x)) / 2）

## 2. 查询 NPU 架构特性

**调用 `/ascendc-npu-arch`**：
- 确认目标芯片型号和架构代际
- 了解架构特定优化（如 arch35 的特殊处理）
- 确定架构条件编译选项

## 3. 获取详细设计指导

**调用 `/ascendc-operator-kernel-design`**：
- 获取该类算子的详细设计方法论（如 Reduction 类有特定的 Tiling 模板）
- 了解 Tiling 多核切分、UB 切分、内存管理策略
- 获取流水线优化等性能优化指导

## 4. 确认 API 用法

**调用 `/ascendc-api-best-practices`**：
- 查阅 DataCopy/DataCopyPad 数据搬运最佳实践
- 确认 Cast 精度转换正确用法
- 了解 TBuf/TQue 缓冲区管理规范
- 掌握流水线同步方法

## 5. API 可行性验证

- 将公式拆解为 Ascend C API 的组合
- 查阅文档验证 API 存在性和数据类型支持
- 本地文档不足时调用 `/ascendc-docs-search`

## 6. 全局聚合操作识别

**判断标准**：公式中有 Σ 或 max/min 覆盖整行/整列

**示例**：
- LayerNorm：需要先计算全局 mean 和 variance
- Softmax：需要先计算全局 max 和 sum

**解决方案**：设计多遍遍历
1. 第一遍：计算全局聚合值
2. 第二遍：使用聚合值进行归一化

## 7. 精度需求评估

**询问用户**：
- "该算子对精度要求如何？是否需要在中间计算过程中使用 FP32 提升精度？"

**精度敏感算子特征**：

| 特征 | 示例 | 建议 |
|-----|------|------|
| 累加类操作 | Reduce/Sum/Mean | 使用 FP32 累加器 |
| exp/log 操作 | Softmax/LogSoftmax | 设计数值稳定算法 |
| 归一化操作 | LayerNorm/BatchNorm | 中间值用 FP32 |
| 除法操作 | Div/Normalize | 添加除零保护 |

详见 `/ascendc-precision-debug` 的精度专题部分

## 检查清单

- [ ] 数学公式明确
- [ ] 已通过 `/ascendc-npu-arch` 确认目标芯片架构
- [ ] 已通过 `/ascendc-operator-kernel-design` 获取详细设计指导
- [ ] 已通过 `/ascendc-api-best-practices` 确认 API 用法
- [ ] 已拆解为 API 组合
- [ ] 已验证所有 API 存在
- [ ] 已确认数据类型支持
- [ ] 已识别全局聚合操作并设计正确实现方案
- [ ] 已评估精度需求
- [ ] 已明确精度验证标准
- [ ] 已设计内存访问和并行化方案
