# 算子 Skill 差异化 Profiles

读取时机：用户要创建或优化算子相关 skill 时读取。本文件用于避免所有算子 skill 套用同一模板。

## Ascend C 直调算子

适用：`<<<>>>` kernel 直调、host+device 工程、独立编译运行。

必须收集：

- 目标 SoC / 架构版本
- kernel 入口、host 入口、tiling 数据结构
- 输入输出 shape/dtype/layout 约束
- 编译命令、运行命令、精度对齐脚本

SKILL.md 重点：

- 工程结构和最小可运行路径
- kernel、tiling、host 胶水的修改边界
- 编译失败、运行失败、精度失败的分支处理
- 无 NPU 环境时只能报告 `dry_run`，不能声称验证通过

## Registry Invoke / ACLNN / GEIR 接入

适用：自定义算子注册调用、ACLNN/GEIR 接口、直调工程接入注册工程。

必须收集：

- 接口形态：ACLNN、GEIR 或两者都支持
- op_api、op_host、op_kernel、op_graph 的职责分工
- infer shape、tiling、workspace、attribute 和 dtype 约束
- UT/ST 目录约定与调用样例

SKILL.md 重点：

- 注册侧和 kernel 侧边界
- schema、infer shape、tiling、API 声明/实现的同步关系
- 生成后必须跑哪些 UT/ST 或至少给出待验证项

## PyPTO 算子

适用：PyPTO 需求理解、设计、开发、Golden 生成、精度对比。

必须收集：

- PyTorch 参考语义和目标算子意图
- 输入输出 dtype、shape、broadcast、特殊值和边界条件
- Golden 生成方式和对比阈值
- PyPTO API 限制或执行约束

SKILL.md 重点：

- 先规格化语义，再写实现
- Golden 和 kernel 检查点一致性
- 精度误差口径和失败定位路径

## Triton / TileLang / Catlass

适用：DSL 或模板框架下的算子生成、设计、开发、性能调优。

必须收集：

- 目标框架：Triton、TileLang、Catlass
- 框架版本、硬件平台、支持/不支持的 API
- 典型算子模式：elementwise、reduction、matmul、attention、sort/select 等
- 框架专属构建、运行、profiling 入口

SKILL.md 重点：

- 框架专属约束必须来自仓库内 references 或官方文档
- 不能把 Ascend C 原生 API 经验直接套到 DSL
- 每个 profile 要说明 fallback：框架不支持时是 blocked、降级还是转其他 skill

## 调试诊断型算子 Skill

适用：编译错误、运行时错误、精度错误、性能异常。

必须收集：

- 完整日志、命令、环境、代码路径和最小复现
- 错误发生阶段：编译、加载、运行、对比、profiling
- 已尝试方案和失败证据

SKILL.md 重点：

- 先定位阶段，再定位根因
- 每个诊断结论要绑定日志或代码证据
- 允许输出 `blocked`，不要在证据不足时编造修复

## 测试与验收型算子 Skill

适用：UT、ST、Golden、精度标准、用例生成、验收报告。

必须收集：

- 被测接口、输入域、dtype/shape/layout/attribute 组合
- 精度阈值、随机种子、特殊值策略
- 空 tensor、边界 shape、广播、异常输入等覆盖要求

SKILL.md 重点：

- 测试因子和用例生成规则分离
- Golden 来源必须可信
- 输出要包含执行命令、结果归档和未覆盖风险

## 性能优化型算子 Skill

适用：profiling、latency 优化、带宽/访存/并行度分析。

必须收集：

- baseline 指标和采集命令
- 目标平台、输入规模、预热/重复次数、统计口径
- profiling 文件、瓶颈假设、优化约束

SKILL.md 重点：

- 没有 baseline 不进入优化结论
- 优化前后必须同口径比较
- 精度回归和性能回归都要检查
