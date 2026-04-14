// ============================================================
// [EXTEND] 融合 Kernel 层 — MIX 模式（AIC + AIV 混合执行）
// 与单算子 matmul_kernel.h 的核心差异：
//   - Kernel 标记: __global__ __aicore__（无 __cube__，启用 MIX 模式）
//   - AIC 执行 matmul + L0C→UB，AIV 执行 eltwise epilogue
//   - 通过 ASCEND_IS_AIC / ASCEND_IS_AIV 显式分发
//
// 修改清单：
// [EXTEND 1] Epilogue 模板参数 — 新增融合类型时调整
// [MODIFY 1] EltwiseType/OutputType — 根据数据类型修改
// [PATTERN] AIC/AIV 分发模式
// [PATTERN] BlockMmad<EnableFusion=true> 实例化
//
// 详细参考：
//   references/cv-sync-guide.md          — CV 同步时序
//   references/l0c2ub-fixpipe-guide.md   — L0C→UB 路径
// ============================================================
#ifndef MATMUL_KERNEL_FUSED_H
#define MATMUL_KERNEL_FUSED_H

#include "kernel/matmul_kernel.h"
#include "epilogue/block_epilogue.h"
#include "epilogue/fusion_types.h"

// [EXTEND] 融合 Kernel 模板
// 在单算子 Kernel 基础上增加 Epilogue 层
// ProblemShape, BlockMmad, BlockScheduler: 复用单算子定义
// EltwiseType:  eltwise 伴随张量类型
// OutputType:   最终输出类型
// OpType:       融合操作类型
template <class ProblemShape, class BlockMmad, class BlockScheduler,
          typename EltwiseType, typename OutputType, FusionOpType OpType>
class MatmulKernelFused {
public:
    using Epilogue = BlockEpilogue<EltwiseType, OutputType, OpType>;

    // [PATTERN] 融合 Kernel 参数 — 包含单算子参数 + Epilogue 参数
    struct Params {
        typename ProblemShape::Shape problemShape;
        typename BlockMmad::Params mmadParams;
        typename Epilogue::Params epilogueParams;
        // 其他参数按需扩展
    };

    // [PATTERN] AIC/AIV 分发入口
    __aicore__ inline void operator()(const Params& params) {
        if ASCEND_IS_AIV {
            RunAIV(params);   // AIV: 执行 Epilogue（eltwise 融合）
        } else {
            RunAIC(params);   // AIC: 执行 Matmul + L0C→UB
        }
    }

private:
    // [PATTERN] AIC 侧：复用单算子的 matmul 计算逻辑
    // BlockMmad 通过 EnableFusion=true 切换 L0C 输出到 UB
    __aicore__ inline void RunAIC(const Params& params) {
        // AIC 侧逻辑与单算子类似，但 BlockMmad 实例化时
        // EnableFusion=true，L0C 结果输出到 UB 而非 GM
        // 具体实现参见 block_mmad_swat.h 中的 [EXTEND] 标注
    }

    // [PATTERN] AIV 侧：执行 Epilogue
    __aicore__ inline void RunAIV(const Params& params) {
        Epilogue epilogueOp;
        // AIV 按 tile 顺序执行 epilogue
        // countId 与 AIC 侧同步，通过 CV Flag 配对
        int16_t countId = 0;
        // epilogueOp.Run(params.epilogueParams, countId);
    }
};

#endif // MATMUL_KERNEL_FUSED_H
