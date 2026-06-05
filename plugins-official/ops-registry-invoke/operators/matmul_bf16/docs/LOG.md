# matmul_bf16 开发日志

## 基本信息
| 项目 | 内容 |
|------|------|
| **算子名称** | matmul_bf16 |
| **开发开始时间** | 2026-06-05 00:00 |
| **最后更新时间** | 2026-06-05 00:00 |
| **算子目录** | operators/matmul_bf16 |
| **开发分支** | operators/matmul_bf16 |
| **目标芯片** | ascend950 (dav-3510) |
| **用户原始需求** | 基于blaze的matmul算子，输入和输出的数据类型都是bfloat16，无bias。NPU架构3510，Ascend950，CANN版本9.0.0 |

## 环境信息
| 项目 | 内容 |
|------|------|
| **芯片类型** | ascend950 (dav-3510) |
| **CANN 版本** | cann-9.0.0 |
| **ASCEND_HOME_PATH** | /home/y00949561/Ascend/cann-9.0.0 |
| **ASCEND_OPP_PATH** | /home/y00949561/Ascend/cann-9.0.0/opp |
| **NPU 架构** | dav-3510 |
| **自定义算子包** | abs_custom, add_custom_opp |
| **CANN 工具** | msprof, cannsim 可用 |

## 当前开发状态
| 项目 | 状态 |
|------|------|
| **当前阶段** | 第一阶段-设计 |
| **当前子阶段** | 1.2 需求分析 |
| **当前迭代** | 不适用 |
| **当前任务** | 需求分析完成，准备进入 spec 生成 |

## 开发进度跟踪

### 四阶段进度
| 阶段 | 状态 | 开始时间 | 完成时间 | 备注 |
|------|------|----------|----------|------|
| 第一阶段：设计 | 🔄 进行中 | 2026-06-05 | - | |
| ├─ 1.1 开发准备 | ✅ 已完成 | 2026-06-05 | 2026-06-05 | 环境检查通过 |
| ├─ 1.2 需求分析 | ✅ 已完成 | 2026-06-05 | 2026-06-05 | REQUIREMENTS.md + aclnnMatmulBf16.md |
| ├─ 1.2.5 spec 生成 | ⬜ 未开始 | - | - | L0 数学契约 + 9-stage 校验 |
| ├─ 1.2.5R spec 自审 | ⬜ 未开始 | - | - | 13 条 SPEC-* 条款评审（自动） |
| ├─ 1.3 方案设计 | ⬜ 未开始 | - | - | 含迭代规划 |
| └─ 1.4 测试设计 | ⬜ 未开始 | - | - | |
| 第二阶段：开发 | ⬜ 未开始 | - | - | 双轨道并行 |
| └─ 迭代一/二/三（双轨道并行） | ⬜ 未开始 | - | - | 见下方迭代详情 |
| 第三阶段：验收 | ⬜ 未开始 | - | - | |
| ├─ 3.1 最终精度验收 | ⬜ 未开始 | - | - | |
| └─ 3.2 性能达标验收 | ⬜ 未开始 | - | - | 可选，根据需求决定 |
| 第四阶段：上库 | ⬜ 未开始 | - | - | |
| ├─ 4.1 文档与示例 | ⬜ 未开始 | - | - | |
| ├─ 4.2 代码检视 | ⬜ 未开始 | - | - | |
| └─ 4.3 开发总结 | ⬜ 未开始 | - | - | |

### 第二阶段迭代进度（双轨道并行）
| 迭代 | 状态 | 开始时间 | 完成时间 | A1-Main + A1-P | A2 | B | 汇合验证 |
|------|------|----------|----------|----------------|-----|-----|---------|
| 迭代一：骨架搭建 | ⬜ 未开始 | - | - | ⬜ | ⬜ | ⬜ | ⬜ |
| 迭代二：策略完善 | ⬜ 未开始 | - | - | ⬜ | ⬜ | ⬜ | ⬜ |
| 迭代三：规格完整 | ⬜ 未开始 | - | - | ⬜ (无A1-P) | ⬜ | ⬜ | ⬜ |

## 交付件记录

- 需求文档：`operators/matmul_bf16/docs/REQUIREMENTS.md`
- L0 数学契约：`operators/matmul_bf16/docs/spec.yaml`
- spec 自审报告：`operators/matmul_bf16/docs/SPEC_REVIEW.md`
- 详细设计：`operators/matmul_bf16/docs/DESIGN.md`
- 方案评审报告：`operators/matmul_bf16/docs/DESIGN_REVIEW.md`
- 测试设计：`operators/matmul_bf16/docs/TEST.md`
- ST测试代码：`operators/matmul_bf16/tests/`
- UT测试代码：`operators/matmul_bf16/tests/ut/`

## 开发记录

### 2026-06-05
**当前阶段**：第一阶段-设计
**当前任务**：1.1 开发准备

#### 完成的工作
- 创建算子目录 operators/matmul_bf16，含 docs/ 和 issues/ 子目录
- 执行 CANN 环境检查：CANN 9.0.0 OK，NPU架构 dav-3510 OK
- 完成 1.2 需求分析：输出 REQUIREMENTS.md 和 aclnnMatmulBf16.md

#### 关键决策
- 算子命名：matmul_bf16（snake_case风格，描述算子功能和数据类型）
- Blaze 路径：纯 AIC 模板，NO_FULL_LOAD_MODE 默认 mode
- 精度标准：bf16 浮点计算类社区标准（MERE < 2^-7, MARE < 10×2^-7）
- 支持 transA/transB 属性（默认 false）
- L0C 累加精度 fp32，Fixpipe cast 输出 bf16

#### 下一步计划
- 进入 1.2.5 spec 生成阶段，生成 spec.yaml 并跑 9-stage 校验