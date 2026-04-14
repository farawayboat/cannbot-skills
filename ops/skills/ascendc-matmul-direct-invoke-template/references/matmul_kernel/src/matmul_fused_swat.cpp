// ============================================================
// [EXTEND] 融合算子 Host Launcher
// 在单算子 matmul_swat.cpp 基础上扩展融合能力。
// 核心差异：
//   - Kernel 函数使用 __aicore__（无 __cube__），启用 MIX 模式
//   - BlockMmad 模板参数 EnableFusion=true
//   - 额外的 eltwise 伴随张量（x3）内存分配和 H2D 拷贝
//   - Epilogue 参数构建
//
// 修改清单：
// [MODIFY 1] AType/BType/CType/EltwiseType/OutputType 数据类型
// [MODIFY 2] eltwise 输入文件路径
// [EXTEND 1] 融合类型运行时分发（Add/Mul/...）
// [CONFIG 1] Stages 流水线级数
// [PATTERN] ACL 资源管理、Kernel Launch
//
// 本文件是 matmul_swat.cpp 的融合扩展版。
// 开发时建议先完成单算子，确认编译通过后再开发融合版本。
// ============================================================

// 注意：本文件为融合算子 Host Launcher 的结构示意。
// 完整实现需要在单算子 matmul_swat.cpp 基础上：
// 1. 将 Kernel 声明从 __cube__ 改为无 __cube__（MIX 模式）
// 2. BlockMmad 模板实例化增加 EnableFusion=true
// 3. 增加 eltwise 伴随张量的内存分配和文件读取
// 4. 构建 Epilogue 参数并传递给 Kernel
// 5. 根据融合类型（Add/Mul）选择不同的 Kernel 模板实例

// [PATTERN] 包含头文件（与单算子相同 + 融合扩展）
#include "kernel/matmul_kernel_fused.h"
#include "tiling/tiling_swat.h"
#include "tiling/tiling_data.h"
#include "epilogue/fusion_types.h"
#include "common/host_utils/acl_utils.h"
#include "common/host_utils/common_utils.h"
#include "common/host_utils/io_utils.h"

// [EXTEND] 融合 Kernel 函数声明
// 与单算子相比：无 __cube__ 标记（启用 MIX 模式），增加 eltwise GM 地址参数
//
// template <uint64_t Stages, FusionOpType OpType>
// __global__ __aicore__ void MatmulFusedKernel(
//     GM_ADDR dA, GM_ADDR dB, GM_ADDR dScaleA, GM_ADDR dScaleB,
//     GM_ADDR dEltwise,  // [EXTEND] eltwise 伴随张量
//     GM_ADDR dC,
//     const QuantMatmulTilingData tilingData)
// {
//     using BlockMmadFused = BlockMmad<..., /* EnableFusion= */ true>;
//     using FusedKernel = MatmulKernelFused<
//         ProblemShape, BlockMmadFused, BlockScheduler,
//         EltwiseType, OutputType, OpType>;
//     // ... 参数构建和调用 ...
// }

// [EXTEND] main() 中的融合类型分发
// int main(int argc, char* argv[]) {
//     // ... 参数解析（与单算子相同 + fusionType 参数）...
//     // ... Tiling 计算 + UB 容量检查 ...
//     // ... ACL 资源管理 ...
//     // ... eltwise 张量内存分配和 H2D 拷贝 ...
//
//     // [EXTEND] 融合类型运行时分发
//     if (fusionType == 0) {
//         MatmulFusedKernel<Stages, FusionOpType::ADD><<<...>>>(args);
//     } else if (fusionType == 1) {
//         MatmulFusedKernel<Stages, FusionOpType::MUL><<<...>>>(args);
//     }
//     // [EXTEND] 新增融合类型时添加 else if 分支
// }
