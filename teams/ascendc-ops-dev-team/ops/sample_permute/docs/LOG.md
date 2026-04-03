# sample_permute 算子开发日志

## 基本信息
- 算子名称: sample_permute
- 创建日期: 2026-04-03
- 目标芯片: Ascend910B

## 用户需求
开发一个新算子 sample_permute
input: x, bf16/fp32, kernel合轴为2维度 [m,n]
output: y, uint8
计算公式:
  x_transpose = x.transpose(1, 0)  // [m,n] → [n,m]
  x_transpose = max(x_transpose, -1)
  x_transpose = min(x_transpose, 1) * 0.5 + 0.5
  x_transpose = x_transpose * 255
  x_transpose = round(x_transpose)
  x_out = x_transpose.to(uint8)
新算子做2维的transpose + elementwise一系列操作

## 当前开发状态
- 当前阶段: 阶段一 - 需求与设计
- 当前步骤: 1.1 开发准备

## 开发记录
### 2026-04-03 开发准备
- 创建算子目录结构
- 记录用户原始需求
