# Iteration 1 Integration Report - AddRmsNormCustom

**Date**: 2026-03-27
**Operator**: AddRmsNormCustom (renamed from AddRmsNorm to avoid CANN 9.0.0 built-in conflict)
**Iteration**: 1 (Skeleton)

**Status**: ✅通过

**验证摘要**:
| 验证项 | 结果 | 详情 |
|-------|------|------|
| UT验证 | 通过 | 通过率: 100% (14/14) |
| ST验证 | 通过 | 通过率: 100% (8/8) |
| 前序回归 | 不适用 | - |

**关键指标**:
- UT 总用例数: 14, 通过: 14, 失败: 0
- ST 总用例数: 8, 通过: 8, 失败: 0
- ST 通过率: 100%

## 重命名总结

算子从 `AddRmsNorm` 重命名为 `AddRmsNormCustom`，修改内容包括：
- 算子类型注册名: `AddRmsNorm` -> `AddRmsNormCustom`
- aclnn 接口: `aclnnAddRmsNorm*` -> `aclnnAddRmsNormCustom*`
- L0 API: `l0op::AddRmsNorm` -> `l0op::AddRmsNormCustom`
- Kernel 函数名: `add_rms_norm` -> `add_rms_norm_custom`
- ASCENDC_TPL_ARGS_DECL: `AddRmsNorm` -> `AddRmsNormCustom`
- CMakeLists OP_TYPE: `AddRmsNorm` -> `AddRmsNormCustom`
- 所有 UT/ST 中的算子名称引用

文件名和目录名保持不变（`add_rms_norm`）。

## UT验证详情

14个UT测试全部通过，包括：
- InferShape测试: 4/4 通过 (2D/3D/大shape/1D)
- Tiling测试: 10/10 通过 (小shape/3D/单行/多核/非均匀/chunk/1D/workspace/epsilon/非对齐)

## ST验证详情 (NPU Real模式)

| 用例 | 结果 | 详情 |
|------|------|------|
| L0-001-fp16-2D-basic | PASS | 512 elements, y+x match |
| L0-005-fp16-2D-subnormal-gamma | PASS | 512 elements, y+x match |
| L0-006-fp16-3D-large-values | PASS | 512 elements, y+x match |
| L0-012-fp16-2D-large-x2 | PASS | 512 elements, y+x match |
| L0-013-fp16-3D-mixed-sign | PASS | 384 elements, y+x match |
| L0-017-fp16-2D-neg-x2 | PASS | 512 elements, y+x match |
| L0-boundary-fp16-hidden1 | PASS | 8 elements, y+x match |
| L0-boundary-fp16-3D-small | PASS | 32 elements, y+x match |

## 边界用例修复记录 (2026-03-27)

### 修复的问题

**根因**: 当 hiddenSize 未对齐到 32 字节时（如 hiddenSize=1 或 4，fp16 需对齐到 16 元素），DataCopyPad 默认以 isPad=false 填充 padding 区域，使用的是第一个元素的值而非零。这导致：

1. **ReduceSum 累加了非零 padding**: 例如 hiddenSize=1 时，ReduceSum 处理 8 个 float 元素（1 个有效 + 7 个 padding），padding 值等于首元素，导致 sum(x^2) 被放大 8 倍，RMS 值错误，最终 y 输出精度不达标。

2. **MTE3 同步缺失**: chunked 模式 Pass 1 写入 gmXOut 后，Pass 2 读取 gmXOut 之间缺少 PIPE_ALL 同步屏障，存在数据未写完即被读取的风险。

### 修复措施

1. **DataCopyPad 零填充**: 所有 CopyIn 的 DataCopyPad 调用从 `{false, 0, 0, 0}` 改为 `{true, 0, 0, 0}`，确保 padding 区域填零。
2. **ReduceSum 使用实际 count**: ReduceSum 的 count 参数从对齐后的 floatAligned 改为实际的 hiddenSize/curChunkSz，符合 API 最佳实践（Level 2 ReduceSum 无对齐要求）。
3. **Pass 间同步屏障**: 在 chunked 模式 Pass 1 和 Pass 2 之间添加 `PipeBarrier<PIPE_ALL>()`，确保 MTE3 写入完成后再通过 MTE2 读取。

### 修改的文件

| 文件 | 修改说明 |
|------|---------|
| `op_kernel/arch32/add_rms_norm.h` | DataCopyPad 零填充、ReduceSum 实际 count、Pass 间同步屏障 |

## 历史修改文件清单

| 文件 | 修改类型 | 说明 |
|------|---------|------|
| `op_host/add_rms_norm_def.cpp` | 修改 | 类名 + OP_ADD 重命名 |
| `op_host/add_rms_norm_infershape.cpp` | 修改 | IMPL_OP_INFERSHAPE 重命名 |
| `op_host/arch32/add_rms_norm_tiling.cpp` | 修改 | IMPL_OP_OPTILING 重命名 + PlatformInfo fallback |
| `op_kernel/add_rms_norm_arch32.cpp` | 修改 | kernel 函数名重命名 |
| `op_kernel/arch32/add_rms_norm_tiling_key.h` | 修改 | ASCENDC_TPL_ARGS_DECL 重命名 |
| `op_kernel/CMakeLists.txt` | 修改 | OP_TYPE 重命名 |
| `op_api/aclnn_add_rms_norm.h` | 修改 | aclnn 函数声明重命名 |
| `op_api/aclnn_add_rms_norm.cpp` | 修改 | aclnn 函数实现重命名 |
| `op_api/add_rms_norm.h` | 修改 | L0 API 声明重命名 |
| `op_api/add_rms_norm.cpp` | 修改 | L0 API 实现重命名 |
| `tests/st/test_aclnn_add_rms_norm.cpp` | 修改 | aclnn 调用名重命名 + header include 更新 |
| `tests/st/CMakeLists.txt` | 修改 | header 搜索名更新 |
| `tests/ut/op_host/test_add_rms_norm_infershape.cpp` | 修改 | 算子名字符串重命名 |
| `tests/ut/op_host/test_add_rms_norm_tiling.cpp` | 修改 | 算子名字符串重命名 |
