# CANNBot 产品特性路标 (RoadMap)

> 本文档记录 CANNBot 各业务模块的功能规划与时间节点，用于代码仓库公开查阅。

## 时间维度说明
- **2026年Q1**: 已完成/
- **2026年Q2**: 开发中
- **2026年Q3**: 规划中
- **2026年Q4**: 规划中
- **未来**: 长期规划

## 算子

| 模块分类 | 2026年Q1 | 2026年Q2 | 2026年Q3 | 2026年Q4 | 未来规划 |
|----------|----------|----------|----------|----------|----------|
| Vector算子 | - | 1、支持 aclnn 场景。<br>2、支持 SIMT 算子。<br>3、支持 broadcast，reduce算子。 | TODO | TODO | TODO |
| Conv卷积算子 | - | - | - | - | - |
| Matmul算子 | - | 1、支持 matmul + elementwise 的后融合。<br>2、支持 matmul 算子的调优。 | TODO | TODO | TODO |
| MC2算子 | - | TODO | TODO | TODO | TODO |
| FA算子 | - | TODO | TODO | TODO | TODO |

## 开发生态

| 模块分类 | 2026年Q1 | 2026年Q2 | 2026年Q3 | 2026年Q4 | 未来规划 |
|----------|----------|----------|----------|----------|----------|
| Ascend C | 支持研发12大场景的Skills<br>ascendc-api-best-practices  <br>ascendc-code-review  <br>ascendc-docs-search  <br>ascendc-env-check  <br>ascendc-kernel-develop-workflow  <br>ascendc-npu-arch  <br>ascendc-precision-debug  <br>ascendc-runtime-debug  <br>ascendc-st-design  <br>ascendc-task-focus  <br>ascendc-tiling-design  <br>ascendc-ut-develop | TODO | TODO | TODO | TODO |
| PyPTO | - | pypto-api-explore：PyPTO API 探索与文档查阅。<br>pypto-golden-generate，Golden 数据生成与验证。<br>pypto-intent-understand：用户需求解析与规格生成。<br>pypto-op-design：算子方案设计。<br>pypto-op-develop：算子开发实现。<br>pypto-op-perf-tune：性能分析与调优<br>pypto-precision-debug：精度问题定位与调试。<br>pypto-precision-compare：精度对比验证op-analyst: 算子分析。 | TODO | TODO | TODO |
| TileLang | - | tilelang-api-best-practices：新增TileLang-ascend API最佳实践。<br><br>tilelang-expert-to-developer：TileLang-ascend 编程模式选择。<br><br>tilelang-op-design：TileLang-ascend 算子方案设计<br><br>tilelang-op-developer：TileLang-ascend 算子代码开发。<br><br>tilelang-review：TileLang-ascend 代码检视。 | TODO | TODO | TODO |

## 模型

| 模块分类 | 2026年Q1 | 2026年Q2 | 2026年Q3 | 2026年Q4 | 未来规划 |
|----------|----------|----------|----------|----------|----------|
| 模型设计 | - | - | - | - | - |
| 模型优化 | - | - | - | - | - |
| 模型迁移 | - | - | - | - | - |

## 芯片

| 模块分类 | 2026年Q1 | 2026年Q2 | 2026年Q3 | 2026年Q4 | 未来规划 |
|----------|----------|----------|----------|----------|----------|
| 芯片设计 | - | - | - | - | - |

## 组网规划

| 模块分类 | 2026年Q1 | 2026年Q2 | 2026年Q3 | 2026年Q4 | 未来规划 |
|----------|----------|----------|----------|----------|----------|
| 组网规划 | - | - | - | - | - |

## 分割线，以下是待讨论

| 模块分类 | 2026年Q1 | 2026年Q2 | 2026年Q3 | 2026年Q4 | 未来规划 |
|----------|----------|----------|----------|----------|----------|
| 分割线，以下是待讨论 | - | - | - | - | - |

## 工具

| 模块分类 | 2026年Q1 | 2026年Q2 | 2026年Q3 | 2026年Q4 | 未来规划 |
|----------|----------|----------|----------|----------|----------|
| 量化 | - | - | - | - | - |
| Profiling | - | - | - | - | - |

## 备注说明
1. **TODO**: 表示该功能已列入规划，具体需求细节正在确认中
2. **功能描述**: 每个季度的功能点按优先级排序，1、2、3...表示实施顺序
3. **更新频率**: 本RoadMap每季度更新一次，如有调整将及时同步
4. **反馈渠道**: 如有功能需求或建议，可通过代码仓库Issue提交

## 版本记录
| 版本 | 更新时间 | 更新内容 |
|------|----------|----------|
| v1.0 | 2026年Q2 | 初始版本，发布各模块基础规划 |
