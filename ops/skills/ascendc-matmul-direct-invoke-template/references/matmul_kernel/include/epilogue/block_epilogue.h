// ============================================================
// [EXTEND] Block Epilogue — AIV 侧 eltwise 融合计算
// 融合算子中由 AIV 核执行的后处理逻辑：
//   1. 等待 AIC 完成 L0C→UB 搬运（CrossCoreWaitFlag）
//   2. 加载 eltwise 伴随张量 x3 从 GM 到 UB
//   3. 执行 eltwise 计算（Add/Mul/...）
//   4. Cast 输出类型并写回 GM
//   5. 通知 AIC 消费完成（CrossCoreSetFlag）
//
// 修改清单：
// [EXTEND 1] Run() 中的计算分支 — 新增融合类型时添加 else if
// [MODIFY 1] EltwiseType/OutputType — 根据算子数据类型修改
// [PATTERN] CV 同步流程（WaitFlag → 计算 → SetFlag）
//
// 详细参考：
//   references/cv-sync-guide.md          — CV 同步机制
//   references/l0c2ub-fixpipe-guide.md   — L0C→UB 及 AIV 侧 UB 使用规范
//   references/fusion-code-snippets.md   — 验证过的代码片段
// ============================================================
#ifndef EPILOGUE_BLOCK_EPILOGUE_H
#define EPILOGUE_BLOCK_EPILOGUE_H

#include "kernel_operator.h"
#include "epilogue/fusion_types.h"

// [EXTEND] 融合算子 Epilogue 模板
// EltwiseType: eltwise 伴随张量数据类型（如 bfloat16_t）
// OutputType:  最终输出数据类型（如 bfloat16_t）
// OpType:      融合操作类型（FusionOpType 枚举）
template <typename EltwiseType, typename OutputType, FusionOpType OpType>
class BlockEpilogue {
public:
    struct Params {
        GM_ADDR eltwiseGmAddr;   // eltwise 伴随张量 GM 地址
        GM_ADDR outputGmAddr;    // 输出张量 GM 地址
        uint64_t totalElements;  // 当前 tile 的元素总数
        uint64_t gmOffset;       // 当前 tile 在 GM 中的偏移
    };

    // [PATTERN] AIV 侧 Epilogue 执行流程
    // 参数 countId: CV 同步的 Flag ID（循环分配）
    __aicore__ inline void Run(const Params& params, int16_t countId) {
        // ---- Step 1: 等待 AIC 完成 L0C→UB ----
        // [PATTERN] AIC 通过 CrossCoreSetFlag 通知数据就绪
        AscendC::CrossCoreWaitFlag<AIC_SYNC_AIV_MODE_4, PIPE_V>(
            AIC_SYNC_AIV_FLAG + countId);

        uint64_t totalElements = params.totalElements;

        // ---- Step 2: 从 UB Offset 0 读取 L0C 数据 ----
        // [PATTERN] AIC 固定将 L0C 数据搬运到 UB Offset 0
        // AIV 使用 TPosition::VECIN 访问 UB 空间
        AscendC::LocalTensor<float> cLocal(
            TPosition::VECIN, 0, static_cast<uint32_t>(totalElements));

        // ---- Step 3: 加载 x3 从 GM 到 UB ----
        uint64_t ubEltwiseOffset = totalElements * sizeof(float);
        AscendC::GlobalTensor<EltwiseType> gmX3;
        gmX3.SetGlobalBuffer(reinterpret_cast<__gm__ EltwiseType*>(params.eltwiseGmAddr),
                             totalElements);
        AscendC::LocalTensor<EltwiseType> x3Local(
            TPosition::VECIN, static_cast<uint32_t>(ubEltwiseOffset),
            static_cast<uint32_t>(totalElements));
        AscendC::DataCopy(x3Local, gmX3[params.gmOffset],
            static_cast<uint32_t>((totalElements * sizeof(EltwiseType) + 31) / 32));
        AscendC::PipeBarrier<PIPE_V>();

        // ---- Step 4: Cast x3 到 float 并执行 eltwise ----
        AscendC::LocalTensor<float> x3Float(
            TPosition::VECIN, static_cast<uint32_t>(ubEltwiseOffset),
            static_cast<uint32_t>(totalElements));
        AscendC::Cast(x3Float, x3Local, AscendC::RoundMode::CAST_NONE,
                       static_cast<uint32_t>(totalElements));
        AscendC::PipeBarrier<PIPE_V>();

        // [EXTEND] 融合计算分支 — 新增融合类型时在此添加 else if
        if constexpr (OpType == FusionOpType::ADD) {
            AscendC::Add(cLocal, cLocal, x3Float,
                         static_cast<uint32_t>(totalElements));
        } else if constexpr (OpType == FusionOpType::MUL) {
            AscendC::Mul(cLocal, cLocal, x3Float,
                         static_cast<uint32_t>(totalElements));
        }
        // [EXTEND] 新增融合类型示例：
        // else if constexpr (OpType == FusionOpType::GELU) {
        //     Add(cLocal, cLocal, x3Float, totalElements);
        //     Gelu(cLocal, cLocal, totalElements);
        // }
        AscendC::PipeBarrier<PIPE_V>();

        // ---- Step 5: Cast 到输出类型并写回 GM ----
        uint64_t ubCastOffset = ubEltwiseOffset + totalElements * sizeof(EltwiseType);
        AscendC::LocalTensor<OutputType> castOut(
            TPosition::VECIN, static_cast<uint32_t>(ubCastOffset),
            static_cast<uint32_t>(totalElements));
        AscendC::Cast(castOut, cLocal, AscendC::RoundMode::CAST_RINT,
                       static_cast<uint32_t>(totalElements));
        AscendC::PipeBarrier<PIPE_V>();

        AscendC::GlobalTensor<OutputType> gmOut;
        gmOut.SetGlobalBuffer(reinterpret_cast<__gm__ OutputType*>(params.outputGmAddr),
                              totalElements);
        AscendC::DataCopy(gmOut[params.gmOffset], castOut,
            static_cast<uint32_t>((totalElements * sizeof(OutputType) + 31) / 32));
        AscendC::PipeBarrier<PIPE_V>();

        // ---- Step 6: 通知 AIC 消费完成 ----
        // [PATTERN] AIV 完成后通知 AIC 可以继续下一 tile
        AscendC::CrossCoreSetFlag<AIC_SYNC_AIV_MODE_4, PIPE_MTE3>(
            AIV_SYNC_AIC_FLAG + countId);
    }
};

#endif // EPILOGUE_BLOCK_EPILOGUE_H
