# 算子设计模板

> 在开发算子前填写此模板，可以跳过或留空任意字段，AI 会自动补充。
> 填写越完整，生成的 design.md 越符合预期，减少返工。
>
> **使用方式**：填好后在对话中说"按这个模板帮我生成 XXX 算子的 design"并附上内容。
> 也可以只填你关心的部分，其余留空。
>
> **来源标注**：如果你的决策有参考依据，可以在字段后标注 `[来源: xxx]`，AI 会在 design.md 中保留。
> 示例：`框架选择：manual_elewise [来源: 参考 add_rms_norm 的 tiling 策略]`

---

## 1. 计算流程

计算步骤：
<!-- 示例（简单算子）：
  1. 输入 x 经 Exp 计算
  2. 输出 y = exp(x)
-->
<!-- 示例（融合算子）：
  1. RmsNorm 归一化：y_norm = x / sqrt(mean(x²) + eps) * gamma
  2. MX 量化：按 block_size=32 计算 amax → scale → fp8_e4m3 编码
-->

是否融合算子：
<!-- 示例：是 — 融合 RmsNorm + MX Quantize 两步 -->
<!-- 示例：否 — 单一 Mish 激活 -->

类型提升策略：
<!-- 示例：fp16 输入 → 提升到 fp32 计算 → 结果 cast 回 fp16 输出 -->
<!-- 示例：bf16 需要单独路径，先 cast 到 fp32 再计算（bf16 不支持直接 Exp） -->
<!-- 示例：不需要类型提升，fp32 全程计算 -->

BF16 单独路径：
<!-- 示例：是 — bf16 没有硬件 Exp 支持，需先 cast fp32，用独立 TilingKey -->
<!-- 示例：否 — 所有 dtype 共用同一计算路径 -->

具体 API 选择：
<!-- 示例（regbase MicroAPI）：
  - 除法用 Mul + Reciprocal 组合（无硬件 Div 指令）
  - rsqrt 用 Rsqrt 指令（api_whitelist 确认可用）
  - reduce sum 用 WholeReduceSum
-->
<!-- 示例（membase API）：
  - 用 DataCopy 搬运 + Muls/Adds 做 scale
  - 用 Cast(ROUND) 做四舍五入取整
  - 用 vnchwconv(TransDataTo5HD) 做小通道转置
-->

---

## 2. Tiling 策略

框架选择：
<!-- 示例：manual_elewise — 算子包含 Exp + Div 两步，DAG 只支持单步 Vec::，不适用 -->
<!-- 示例：ElewiseBaseTiling — 纯 Abs 单步操作，适合 DAG 框架自动处理 -->
<!-- 示例：custom — 归一化算子需要行内 reduce，标准 elewise 框架不覆盖 -->

Full-Load 是否可行：
<!-- 示例：是 — 单行数据 K=4096，bf16 占 8KB，UB 容量 192KB，一次可载入多行 -->
<!-- 示例：否 — 单行数据 K=65536，fp32 占 256KB，超出 UB 192KB，需要行内切分 -->
<!-- 示例：需要分析 — 取决于运行时 shape，设计两套路径（TilingKey 区分） -->

TilingKey 方案：
<!-- 示例：
  101 = fp16/fp32 共用路径，中间计算类型 fp32
  102 = bf16 单独路径，需要额外 cast 步骤
-->
<!-- 示例（归一化类）：
  101 = Full-Load 模式（单行可完整载入 UB）
  102 = Split 模式（单行超过 UB，需行内切分）
  bf16 用 201/202 对应上述两种模式
-->

BlockDim：
<!-- 示例：blockDim = GetCoreNum()，每核处理 ceil(totalLength / blockDim) 个元素 -->
<!-- 示例：blockDim = min(coreNum, M)，每核处理若干行（归一化类按行分配） -->

每核数据切分逻辑：
<!-- 示例（elementwise）：
  coreLength = ceil(totalLength / blockDim)
  tileLength = UB 可容纳元素数 / 3（输入+输出+临时各一份）
  loopCount = ceil(coreLength / tileLength)
-->
<!-- 示例（归一化）：
  每核分配 ceil(M / blockDim) 行
  每行长度 K，Full-Load 时整行一次处理
  Split 时按 tileK = UB / (3 * sizeof(fp32)) 切分
-->

尾块处理策略：
<!-- 示例：tailLength = coreLength % tileLength，最后一次循环用 tailLength 作为处理长度 -->
<!-- 示例：尾块不足 32B 对齐时，向上对齐到 32B，多余元素不写回 -->

---

## 3. 内存与 Buffer

Buffer 策略：
<!-- 示例：Double Buffer — 输入输出各两份，流水隐藏搬运延迟 -->
<!-- 示例：Single Buffer — UB 紧张，只分配单份 buffer，依次处理 -->

Workspace 是否需要：
<!-- 示例：不需要 — 所有计算在 UB 内完成 -->
<!-- 示例：需要 — 多核 reduce 的中间结果需要通过 workspace 汇总 -->

各 Buffer 大小估算：
<!-- 示例（elementwise regbase）：
  输入 buffer：tileLength * sizeof(dtype)，如 8192 * 2 = 16KB (fp16)
  输出 buffer：同输入
  临时 buffer：tileLength * sizeof(float32) = 8192 * 4 = 32KB（类型提升中间结果）
  总 UB 占用：16 + 16 + 32 = 64KB，UB 容量 192KB，富余
-->
<!-- 示例（归一化 membase）：
  inQue_ (VECIN)：tileN * C * sizeof(half) * 2（Double Buffer）
  outQue_ (VECOUT)：tileN * C * sizeof(uint8) * 2
  tmpBuf (VECCALC)：tileN * 16 * sizeof(half)（vnchwconv 输出）
-->

临时 Buffer 用途：
<!-- 示例：
  tmpBuf1：fp16→fp32 cast 中间结果
  tmpBuf2：reduce sum 的局部累加器
  tmpBuf3：rsqrt 输出
-->

对齐要求：
<!-- 示例：DataCopy 要求源/目的地址 32 字节对齐，tileLength 需向上对齐到 32/sizeof(dtype) -->

UB 队列与 Buffer 分配：
<!-- 示例（regbase — 推荐：TPipe + TQue + TBuf 混合）：
  TPipe pipe;
  TQue<QuePosition::VECIN, 2> inQue_;      // depth=2，GM→UB 输入双缓冲
  TQue<QuePosition::VECOUT, 2> outQue_;    // depth=2，UB→GM 输出双缓冲
  TBuf<TPosition::VECCALC> workBuf_;       // VEC 中间计算 buffer
  
  Init 中分配：
  pipe.InitBuffer(inQue_, 2, tileLength * sizeof(half));
  pipe.InitBuffer(outQue_, 2, tileLength * sizeof(half));
  pipe.InitBuffer(workBuf_, tileLength * sizeof(float));  // 类型提升中间结果
  
  注意：regbase 禁止使用 LocalMemAllocator（过时的简化模式）
  例外：若单次搬运无双缓冲收益，可用 TBuf + DataCopy，但必须说明理由
-->
<!-- 示例（membase — 使用 TPipe + TQue + TBuf）：
  TPipe pipe;
  TQue<QuePosition::VECIN, 2> inQue_;     // depth=2 双缓冲
  TQue<QuePosition::VECOUT, 2> outQue_;   // depth=2 双缓冲
  TBuf<TPosition::VECCALC> tmpBuf;        // 中间计算 buffer
  
  Init 中分配：
  pipe.InitBuffer(inQue_, DOUBLE_BUFFER, tileLength * sizeof(half));
  pipe.InitBuffer(outQue_, DOUBLE_BUFFER, tileLength * sizeof(uint8));
  pipe.InitBuffer(tmpBuf, tileLength * 16 * sizeof(half));
  
  生命周期：inQue_.AllocTensor → 计算 → FreeTensor；outQue_ 同理
-->

__VEC_SCOPE__ 与 MicroAPI 设计：
<!-- 示例（regbase — 核心计算模式）：
  auto inLocal = inQue_.DeQue<half>();
  auto outLocal = outQue_.AllocTensor<half>();

  __VEC_SCOPE__ {
      RegTensor<float> vregIn, vregOut, vregTmp;
      RegTensor<half> vregHalf;
      MaskReg mask;
      
      uint16_t loopNum = CeilDiv(count, VL);  // VL = VECTOR_REG_WIDTH / sizeof(float)
      uint32_t sreg = count;
      
      for (uint16_t i = 0; i < loopNum; i++) {
          mask = UpdateMask<float>(sreg);
          DataCopy<half, LoadDist::DIST_UNPACK_B16>(vregHalf, inAddr + i*VL);
          Cast<float, half, CAST_B16_TO_B32>(vregIn, vregHalf, mask);
          // ... 计算 ...
          Muls(vregOut, vregIn, scalar, mask);
          Cast<half, float, CAST_B32_TO_B16>(vregHalf, vregOut, mask);
          DataCopy<half, StoreDist::DIST_PACK_B32>(outAddr + i*VL, vregHalf, mask);
          sreg -= VL;
      }
  }

  outQue_.EnQue(outLocal);
  inQue_.FreeTensor(inLocal);
-->

同步设计：
<!-- 示例（regbase）：
  regbase 优先依赖 TQue 的 EnQue/DeQue 做 MTE↔VEC 同步。
  __VEC_SCOPE__ 块内由 framework 自动编排流水。
  只有跨 __VEC_SCOPE__ 复用同一块 TBuf/UB 中间量时，才使用 PipeBarrier<PIPE_V>()。
  多核之间无需额外同步（每核独立处理自己的行）。
-->
<!-- 示例（membase）：
  TQue 的 EnQue/DeQue 自动同步 MTE2 → VEC → MTE3。
  多阶段计算（如 Pass1 累加 → Pass2 归一化）之间需手动 PipeBarrier<PIPE_ALL>()。
-->

---

## 4. 性能策略

<!-- 本节适用于归约/归一化类算子。简单 elementwise 可跳过。 -->

归约策略：
<!-- 示例：向量化二分折叠 ReduceSum — 使用 WholeReduceSum 硬件指令 -->
<!-- 示例：禁止 for 循环 + GetValue() 标量逐元素归约（性能极差） -->

Full-Load vs Split 模式：
<!-- 示例：
  Full-Load：单行 K * sizeof(fp32) <= UB * 0.6 时，整行载入 UB 一次处理
  Split：超出时按 tileK 切分，多次循环处理一行
  通过 TilingKey 区分（host 端根据 shape 动态选择）
-->

UB 预算：
<!-- 示例：
  UB 总容量 192KB
  保留 10% 给系统 = 可用 ~172KB
  每行需要：input(K*4B) + output(K*4B) + tmp(K*4B) = 12K 字节
  Full-Load 上限：K <= 172KB / 12 ≈ 14336
-->

尾部对齐：
<!-- 示例：行长 K 不是 8 的倍数时，向上对齐到 8，多余位置填 0（不影响 reduce 结果需要减去填充值） -->

Workspace vs Recompute：
<!-- 示例：不需要 Workspace — 每行独立归一化，无跨行依赖 -->
<!-- 示例：需要 Workspace — 全局 reduce 需要多核汇总，Workspace 大小 = blockDim * sizeof(fp32) -->

---

## 5. 数值格式

<!-- 本节适用于精度敏感算子（FP8/MXFP8/量化等）。标准算子可跳过。 -->

数据格式描述：
<!-- 示例：输出为 mxfp8 E4M3 格式，per-block 动态量化，block_size=32 -->
<!-- 示例：输入 bf16，内部 fp32 计算，输出 fp16 -->

量化/反量化方向：
<!-- 示例：正向量化 — fp32 → mxfp8_e4m3 + scale -->
<!-- 示例：反向量化 — mxfp8 + scale → bf16 -->

位级格式说明：
<!-- 示例（E4M3）：
  1 bit sign + 4 bit exponent + 3 bit mantissa
  指数偏移 = 7，值域 [-448, 448]
  特殊值：±0（全零位）、NaN（0x7F/0xFF），无 Inf
-->

关键常量及推导：
<!-- 示例：
  MXFP8_E4M3_MAX = 448.0 = (1 + 7/8) * 2^(15-7) = 1.875 * 128
  E8M0_BIAS = 127（IEEE 754 fp32 指数偏移）
  BLOCK_SIZE = 32（每 32 个元素共享一个 scale）
-->

端到端数值示例：
<!-- 示例：
  输入 block: [1.5, -0.7, 3.2, ...]（32 个 fp32 值）
  amax = max(|values|) = 3.2
  scale = amax / 448.0 = 0.00714...
  量化: 1.5 / scale = 210.08 → round → 210 → E4M3 编码
-->

---

## 6. 其他偏好

<!-- 上面各节未覆盖的任意设计约束或偏好，自由填写 -->
<!-- 示例：
  - 希望 kernel 代码尽量简单，牺牲少量性能换取可读性
  - 不需要支持 int8 dtype，只做浮点
  - 参考 celu_v2 的实现风格
-->
