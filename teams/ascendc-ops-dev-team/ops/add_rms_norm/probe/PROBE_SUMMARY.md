# 穿刺汇总报告

## 迭代一

### 总体状态：通过

| 任务 | TilingKey | 状态 | 说明 |
|------|-----------|------|------|
| probe_fp16_chunk | D_T_X=fp16, NEED_CHUNK=1 | 条件通过 | x 100% 正确，y 99% 通过（1-ULP fp16 边界差异） |

### 关键发现

1. **双趟算法可行**：Pass1(Add+累加sum(x^2)) -> 标量计算invRms -> Pass2(归一化+缩放) 在 NPU 上验证通过
2. **ReduceSum 兼容性**：在 `<<<>>>` 直调 + `LocalMemAllocator` 模式下不可用，主线需用 `TPipe` + `TQue`
3. **同步机制**：直调模式需用 `SetFlag/WaitFlag<HardEvent>` 而非 `PipeBarrier`
4. **Kernel 属性**：直调用 `__vector__`，标准算子框架用 `__aicore__`

### 对主线代码的指导

- 主线代码使用标准算子框架（TPipe），ReduceSum 应可正常工作
- chunk 循环逻辑已验证，可直接复用
- chunkSize 2048-4096 在 UB 预算内可行

---

## 迭代二

### 总体状态：通过

| 任务 | TilingKey | 状态 | 说明 |
|------|-----------|------|------|
| probe_bf16 | D_T_X=bf16, NEED_CHUNK=1 | 通过 | x/y 100% 通过 (2-ULP bf16 tolerance), strict 84-90% |
| probe_fp32 | D_T_X=fp32, NEED_CHUNK=1 | 通过 | y max_diff=1.91e-6, x bit-exact (atol=0.0001, rtol=0.0001) |

### 关键发现

1. **bf16 向量 Add 不支持**：arch32 (Ascend910B) 的 `AscendC::Add` 不支持 `bfloat16_t` 操作数，编译报错 "the 1st parameter maybe need a type '__ubuf__ half *'"。必须先 Cast bf16->fp32 再做 Add，与 fp16（支持直接 Add）不同
2. **bf16 Cast 路径正确**：`Cast(fp32, bf16, CAST_NONE)` 和 `Cast(bf16, fp32, CAST_ROUND)` 在 NPU 上工作正确
3. **bf16 精度特征**：8 位尾数，1 ULP@1.0 = 0.0078125。NPU CAST_ROUND 与 numpy 的 bf16 rounding 有 1-2 ULP 差异，属正常现象
4. **fp32 无需 Cast**：所有计算直接在 fp32 完成，代码路径比 fp16/bf16 更简单
5. **Reciprocal 精度陷阱**：AscendC `Reciprocal` API 使用 Newton-Raphson 近似，fp32 下相对误差约 1e-3，不满足 fp32 精度要求。解决方案：Sqrt 后在 scalar 端计算 `1.0f / rms`
6. **Buffer 布局更简单**：fp32 路径无需 Cast 中间 buffer，UB 占用更少
7. **Chunk 逻辑完全复用**：两趟算法与 fp16_chunk 一致，仅调整 Cast 步骤

### 对主线代码的指导

- **bf16 路径需要额外 fp32 buffer**：bf16 不能直接 Add，需要 x1Fp32 + x2Fp32 两个额外 buffer 用于 Cast 后的 Add
- 主线 `Add(x1Buf, x1Buf, x2Buf, ...)` 对 T=bfloat16_t 会编译失败，需加 `if constexpr (std::is_same_v<T, bfloat16_t>)` 分支
- fp32 模板分支跳过所有 Cast 操作（`if constexpr (needCast == false)`）
- 建议所有 dtype 路径使用 scalar `1.0f / rms` 替代 `Reciprocal` API，避免精度问题
- bf16 精度标准建议：atol=0.02, rtol=0.02（2-ULP tolerance），严格标准 atol=0.001 低于 1 ULP
