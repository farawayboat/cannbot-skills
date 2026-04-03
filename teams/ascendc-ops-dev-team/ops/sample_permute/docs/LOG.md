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
- 当前阶段: 阶段二 - 迭代开发
- 当前步骤: 迭代一主线开发（fp32, NEED_CHUNK=0）已完成

## 开发记录
### 2026-04-03 开发准备
- 创建算子目录结构
- 记录用户原始需求

### 2026-04-03 需求分析
- 完成需求分析文档 REQUIREMENTS.md
- 完成 aclnn API 接口文档 aclnnSamplePermuteCustom.md
- 算子分类：Elementwise + Transpose 类（Level 3）
- 支持数据类型：float32、bfloat16 输入，uint8 输出
- 精度要求：uint8 输出绝对误差 <= 1
- 预计开发周期：3-5 天

### 2026-04-03 迭代一主线开发
- TilingKey: D_T_X=fp32, NEED_CHUNK=0（全载模式）
- 创建文件清单（共 11 个文件）：
  - `op_kernel/arch32/sample_permute_tiling_data.h` - TilingData 结构体（m, n, rowsPerCore, tailRows, chunkSize, chunkNum, tailChunkSize）
  - `op_kernel/arch32/sample_permute_tiling_key.h` - TilingKey 模板声明（迭代一仅注册 fp32+NEED_CHUNK=0）
  - `op_kernel/arch32/sample_permute.h` - Kernel 核心实现（ProcessFullLoad: stride读列 -> clamp -> scale -> round -> cast uint8 -> 写行）
  - `op_kernel/sample_permute_arch32.cpp` - Kernel 入口（REGISTER_TILING_DEFAULT + GET_TILING_DATA_WITH_STRUCT）
  - `op_host/sample_permute_def.cpp` - OpDef 注册（Input x: FLOAT/BF16, Output y: UINT8, ascend910b）
  - `op_host/sample_permute_infershape.cpp` - Shape 推导（[m,n] -> [n,m], 必须 2D）
  - `op_host/arch32/sample_permute_tiling.cpp` - Tiling 实现（多核按 n 分配，UB 按 m 方向切分判定）
  - `op_api/sample_permute.h` + `op_api/sample_permute.cpp` - L0 API
  - `op_api/aclnn_sample_permute.h` + `op_api/aclnn_sample_permute.cpp` - L2 API
  - `CMakeLists.txt` - 构建配置
- ProcessChunked() 留空桩，待迭代二实现
- 代码风格严格参考 add_rms_norm
