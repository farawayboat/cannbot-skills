// Reference Pattern: 3-Pass Reduction Full-Load (regbase / ascend950)
// Usage: For softmax, log_softmax, rms_norm when entire row fits in UB.
//
// Prerequisite: numCol * (elemByte + 8) + RESERVED ≤ ubSize
//
// UB layout (full-load, single row):
//   xLocal:    numColAlign * elemByte     (input)
//   fp32Local: numColAlign * 4            (fp32 compute)
//   workBuf:   numColAlign * 4            (reduction work buffer)
//
// No workspace needed — all intermediate data stays in UB.

// template <typename T>
// __aicore__ void ProcessRowFullLoad(uint32_t row) {
//     uint64_t gmOffset = (uint64_t)row * numCol;
//
//     // Load entire row
//     DataCopy(xLocal, gmX[gmOffset], numColAlign);
//     PipeBarrier<PIPE_ALL>();
//
//     // Cast to fp32 if needed (skip for fp32 input — use xLocal directly)
//     // For fp32: fp32Local and xLocal can alias the same UB region
//     if constexpr (sizeof(T) < 4) {
//         Cast(fp32Local, xLocal, RoundMode::CAST_NONE, numColAlign);
//     }
//     // For fp32 input: fp32Local = xLocal (alias, no copy needed)
//     // Subsequent passes operate on fp32Local in all cases
//
//     // === Pass 1: ReduceMax ===
//     ReduceMax(maxLocal, fp32Local, workBuf, numColAlign);
//     float rowMax = maxLocal.GetValue(0);
//
//     // === Pass 2: exp(x - max) + ReduceSum (in-place, no GM roundtrip) ===
//     Adds(fp32Local, fp32Local, -rowMax, numColAlign);
//     Exp(fp32Local, fp32Local, numColAlign);
//     ReduceSum(sumLocal, fp32Local, workBuf, numColAlign);
//     float recipSum = 1.0f / sumLocal.GetValue(0);
//
//     // === Pass 3: normalize ===
//     Muls(fp32Local, fp32Local, recipSum, numColAlign);
//
//     // Cast back if needed
//     if constexpr (sizeof(T) < 4) {
//         Cast(yLocal, fp32Local, RoundMode::CAST_RINT, numColAlign);
//     }
//
//     // Store result
//     DataCopy(gmY[gmOffset], yLocal, numColAlign);
//     PipeBarrier<PIPE_ALL>();
// }

// === Differences from Non-Full-Load ===
//
// Full-Load:
//   - Single pass through memory (1 read + 1 write per row)
//   - No workspace GM allocation
//   - No PipeBarrier between passes (data stays in UB)
//   - Much simpler code
//   - TilingKey range: 201-299
//
// Non-Full-Load:
//   - Multiple passes through memory (3N reads + N writes per row, N=segments)
//   - Requires workspace GM for intermediate exp values
//   - MUST have PipeBarrier<PIPE_ALL>() between Pass 2→3
//   - More complex segment loop management
//   - TilingKey range: 101-199
