// Reference Pattern: Vectorized Reduction (regbase / ascend950)
// Usage: Copy and adapt for reduction operations in kernel code.
//
// Key rules:
// 1. Always use ReduceMax/ReduceSum, never scalar for-loop
// 2. Work buffer must be same size as source data
// 3. Count must be 8-aligned for fp32
// 4. Result is in dst[0] after call

// === ReduceMax Example ===
// Find maximum value in a LocalTensor
//
// Prerequisite UB allocation:
//   LocalTensor<float> srcLocal;   // source data, count elements
//   LocalTensor<float> maxLocal;   // result buffer, ≥1 element
//   LocalTensor<float> workBuf;    // work buffer, count elements
//
// Call:
//   ReduceMax(maxLocal, srcLocal, workBuf, count);
//   float maxVal = maxLocal.GetValue(0);
//
// Notes:
//   - srcLocal is NOT modified (safe to reuse)
//   - workBuf content is undefined after call
//   - count must be ≥ 8 and 8-aligned for fp32

// === ReduceSum Example ===
// Sum all elements in a LocalTensor
//
//   ReduceSum(sumLocal, srcLocal, workBuf, count);
//   float sumVal = sumLocal.GetValue(0);

// === Cross-Segment Aggregation ===
// When processing data in segments (non-full-load),
// reduce each segment then aggregate:
//
//   float globalMax = -3.4028235e+38f;  // -FLT_MAX
//   for (uint32_t seg = 0; seg < numSegments; seg++) {
//       // Load segment to UB
//       DataCopy(srcLocal, gmX[seg * segSize], segCount);
//       PipeBarrier<PIPE_ALL>();
//
//       // Vectorized reduce within segment
//       ReduceMax(maxLocal, srcLocal, workBuf, segCount);
//       float segMax = maxLocal.GetValue(0);
//
//       // Scalar aggregation across segments (OK: only numSegments values)
//       if (segMax > globalMax) globalMax = segMax;
//   }

// === Anti-Pattern (PROHIBITED) ===
// NEVER do this:
//
//   float maxVal = -3.4028235e+38f;
//   for (int j = 0; j < count; j++) {
//       float v = srcLocal.GetValue(j);  // scalar read, extremely slow
//       if (v > maxVal) maxVal = v;
//   }
