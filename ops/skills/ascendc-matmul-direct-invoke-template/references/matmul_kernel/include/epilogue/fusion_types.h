// ============================================================
// [EXTEND] 融合类型枚举
// 定义 matmul 支持的 eltwise 融合操作类型。
// 新增融合类型时，在枚举中添加新值，并在 block_epilogue.h 中
// 添加对应的计算分支。
//
// 修改清单：
// [EXTEND 1] FusionOpType 枚举 — 新增融合类型
// ============================================================
#ifndef EPILOGUE_FUSION_TYPES_H
#define EPILOGUE_FUSION_TYPES_H

#include <cstdint>

// [EXTEND] 融合操作类型
// 新增融合类型时在此添加枚举值，并同步更新 block_epilogue.h 的计算分支
enum class FusionOpType : uint8_t {
    ADD  = 0,   // C = matmul(A, B) + x3
    MUL  = 1,   // C = matmul(A, B) * x3
    // [EXTEND] 新增融合类型示例：
    // GELU = 2, // C = gelu(matmul(A, B) + x3)
    // RELU = 3, // C = relu(matmul(A, B) + x3)
};

// CV 同步常量（AIC ↔ AIV 核间同步）
// 详见 references/cv-sync-guide.md
constexpr uint16_t AIC_SYNC_AIV_MODE_4 = 4;
constexpr int16_t  AIC_SYNC_AIV_FLAG   = 8;   // AIC → AIV: L0C 数据就绪
constexpr int16_t  AIV_SYNC_AIC_FLAG   = 5;   // AIV → AIC: UB 已消费
constexpr int16_t  COUNT_ID_MAX        = 15;
constexpr int16_t  COUNT_FLAG          = 3;    // Flag ID 循环周期

#endif // EPILOGUE_FUSION_TYPES_H
