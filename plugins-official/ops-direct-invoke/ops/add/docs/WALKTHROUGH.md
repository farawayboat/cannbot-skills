# Add 算子设计串讲

> **串讲人**：Developer（串讲模式）
> **审查对象**：DESIGN.md + PLAN.md
> **审查日期**：2026-04-18

---

## 审查结论

- [ ] 设计可直接开发（无阻塞问题）
- [x] **设计需要修改后开发（有阻塞/讨论问题）**
- [ ] 设计存在严重问题，无法开发

**总体评价**：设计结构清晰、API 选择正确、分支覆盖全面。但存在 **2 个阻塞级问题**（UB 公式 bug 和 DataCopyPad 参数缺失）和 **3 个讨论级问题**，修复后即可进入开发。

---

## 质疑清单

### 问题 1：UB 大小计算公式有 bug — `* 8` 导致结果膨胀 8 倍

- **类别**：内存规划合理性
- **严重程度**：🔴 阻塞
- **设计文档位置**：DESIGN.md §2.2 UB 切分策略
- **问题描述**：

  设计中的 UB 切分公式为：
  ```cpp
  int64_t maxElemNum = (UB_SIZE * 8) / bufferDivisor;
  ```

  其中 `UB_SIZE = 192 * 1024 = 196608`（单位：字节），`bufferDivisor = 3 * elemBytes`。

  以 FP32 为例验证：
  - `bufferDivisor = 3 * 4 = 12`
  - 按公式计算：`maxElemNum = (196608 * 8) / 12 = 131072`
  - 但设计中给出的参考值是 `maxElemNum = 16384`

  显然 `16384 = 196608 / 12`，即公式中不应乘以 8。**乘以 8 后结果膨胀了 8 倍**，会导致：
  - 计算出的 `ubFormer` 远超实际 UB 容量
  - 运行时 Buffer 分配越界，直接导致 NPU 异常或数据损坏

- **Developer 视角**：这是最基础也是最容易直接写入代码的公式。如果按公式直接实现，Host 侧 Tiling 计算就会产生错误的 `ubFormer`，Kernel 侧 `InitBuffer` 分配的 Buffer 大小会远超 UB 实际容量，编译可能通过但运行必定崩溃。

- **建议方案**：修正公式为 `maxElemNum = UB_SIZE / bufferDivisor`（去掉 `* 8`）。同时建议设计文档中添加完整验算过程，避免类似问题。

---

### 问题 2：DataCopyPad CopyIn（GM→VECIN）缺少 padParams 参数

- **类别**：伪代码可实现性
- **严重程度**：🔴 阻塞
- **设计文档位置**：DESIGN.md §2.4.1 和 §2.4.2 的 CopyIn 伪代码
- **问题描述**：

  伪代码中的 CopyIn 写法：
  ```cpp
  // §2.4.1 EleWise 直算分支
  DataCopyPad(x0Local, x0Global[offset], {1, curLen * sizeof(T), 0, 0, 0});
  ```

  但查阅官方 API 文档 `DataCopyPad(ISASI).md`，**GM→Local Memory 方向的函数原型必须提供 padParams**：
  ```cpp
  // 正确签名 — 需要 4 个参数
  template <typename T>
  __aicore__ inline void DataCopyPad(
      const LocalTensor<T>& dst,
      const GlobalTensor<T>& src,
      const DataCopyExtParams& dataCopyParams,
      const DataCopyPadExtParams<T>& padParams  // ← 缺少这个
  );
  ```

  **不存在**只有 3 个参数的 GM→VECIN 重载。三参数版本仅适用于 Local→GM（CopyOut）方向。

  同样的问题出现在 §2.4.2 FP16 升精度分支的 CopyIn 中。

- **Developer 视角**：直接按伪代码编写会导致编译错误（找不到匹配的重载），需要查 API 文档才能定位原因。增加不必要的调试时间。

- **建议方案**：CopyIn 伪代码修正为：
  ```cpp
  DataCopyPad(x0Local, x0Global[offset], {1, (uint32_t)(curLen * sizeof(T)), 0, 0, 0}, {false, 0, 0, 0});
  ```
  同时注意 `blockLen` 参数类型为 `uint32_t`（DataCopyExtParams），建议显式 cast 避免类型截断。

---

### 问题 3：FP16 升精度分支多用 1 个 FP32 Buffer（可用 in-place 优化）

- **类别**：内存规划合理性
- **严重程度**：🟡 需讨论
- **设计文档位置**：DESIGN.md §1.5 内存管理（FP16 升精度分支）、§2.4.2
- **问题描述**：

  设计中 FP16 升精度分支使用 **6 个 Buffer**（2 half + 3 float + 1 half out），其中 FP32 中间 Buffer 有 3 个（tmpBuf0、tmpBuf1、tmpBuf2）。

  但查阅 `api-arithmetic.md` 最佳实践：
  > `Add/Sub<float>` 在 Vector 上支持 dst 与 src 别名，故 K=2；dst 可复用 src0Fp32（in-place）。

  因此可以优化为 **5 个 Buffer**：
  ```cpp
  auto src0Fp32 = tmpBuf.Get<float>(ubFormer);  // 从 TBuf 分配
  auto src1Fp32 = src0Fp32[ubFormer];            // 紧邻偏移
  Cast(src0Fp32, x0Local, CAST_NONE, curLen);
  Cast(src1Fp32, x1Local, CAST_NONE, curLen);
  Add(src0Fp32, src0Fp32, src1Fp32, curLen);  // in-place: dst 复用 src0Fp32
  Cast(yLocal, src0Fp32, CAST_RINT, curLen);
  ```

  这样从 3 个 FP32 Buffer 减少为 2 个，**UB 总用量从 `9 * ubFormer` 降为 `7 * ubFormer`**（FP16 升精度分支）。

- **Developer 视角**：节省的 UB 空间直接转化为更大的 `ubFormer`，减少 UB 循环次数，提升性能。对于"通用"类型算子，这是有价值的优化。但需要确认 in-place 操作在 DAV_2201 架构上确实支持。

- **建议方案**：
  1. 确认 `Add<float>` 的 dst/src 别名在 Atlas A2 上是否支持
  2. 若支持，将 FP16 升精度分支改为 K=2（TBuf 分配 `2 * ubFormer * sizeof(float)`）
  3. 更新 §1.5 的 Buffer 规划表和 UB 总用量计算

---

### 问题 4：Double Buffer 未纳入 Buffer 规划

- **类别**：内存规划合理性
- **严重程度**：🟡 需讨论
- **设计文档位置**：DESIGN.md §1.5 内存管理、§2.2 UB 切分策略
- **问题描述**：

  设计文档的 Buffer 规划中 `bufferNum = 3`（直算分支），未考虑 Double Buffer。但根据最佳实践：

  > Double Buffer 由 `InitBuffer` 的 `num` 参数控制。开启后每个 TQue 占用 2 块 Buffer。

  如果为 `inQueueX0`、`inQueueX1`、`outQueueY` 都开启 Double Buffer，实际 Buffer 数量变为 `3 * 2 = 6`，总 UB 使用量翻倍。

  当前 `ubFormer` 计算基于 `bufferNum = 3`，如果实际实现中开启 Double Buffer，Buffer 实际大小需要减半才能装进 192KB UB。

  这不是一个 bug，但设计文档应明确：
  - 是否计划使用 Double Buffer？
  - 如果使用，`bufferDivisor` 应调整为 `6 * elemBytes`

- **Developer 视角**：Double Buffer 对性能影响显著（MTE2/MTE3 与 Vector 并行）。不使用 Double Buffer，搬运和计算完全串行，性能浪费约 30-50%。作为"通用"算子，应该默认开启。

- **建议方案**：
  1. 在设计中明确是否使用 Double Buffer（建议默认开启）
  2. 若开启，修正 `bufferDivisor = 6 * elemBytes`（直算分支），`ubFormer` 对应减半
  3. 更新 §1.5 的 Buffer 规划表，标注 `InitBuffer(que, 2, size)` 的 num=2

---

### 问题 5：API count 参数类型与伪代码变量类型不匹配

- **类别**：伪代码可实现性
- **严重程度**：🟡 需讨论
- **设计文档位置**：DESIGN.md §2.4.1 / §2.4.2 伪代码
- **问题描述**：

  | API | count 参数类型 | 伪代码中 curLen 类型 | 风险 |
  |-----|---------------|--------------------|----|
  | `Add` | `const int32_t&` | `int64_t` | 大 shape 隐式截断 |
  | `Cast` | `const uint32_t` | `int64_t` | 同上 |
  | `DataCopyPad blockLen` | `uint32_t` | `int64_t` 计算表达式 | 同上 |

  当 `curLen` 超过 `INT32_MAX`（约 21 亿）时，`Add` 会接收到截断后的值。虽然单个 tile 的 `curLen` 通常不会超过 `int32_t` 范围（ubFormer 最大约 16384），但作为防御性编程，应显式 `static_cast<int32_t>(curLen)`。

  同理，`curLen * sizeof(T)` 的结果作为 `blockLen` 时，类型为 `int64_t`，需要显式转换为 `uint32_t`。

- **Developer 视角**：编译时编译器可能发出 warning（implicit truncation），容易混淆为真正的错误。显式 cast 既消除 warning，又表达开发者知晓类型变化。

- **建议方案**：伪代码中添加显式类型转换：
  ```cpp
  DataCopyPad(x0Local, x0Global[offset], {1, static_cast<uint32_t>(curLen * sizeof(T)), 0, 0, 0}, ...);
  Add(yLocal, x0Local, x1Local, static_cast<int32_t>(curLen));
  Cast(x0Fp32, x0Local, RoundMode::CAST_NONE, static_cast<uint32_t>(curLen));
  ```

---

### 问题 6：float→half Cast 的 RoundMode 建议 CAST_ROUND

- **类别**：精度风险
- **严重程度**：🟢 建议
- **设计文档位置**：DESIGN.md §1.2 API 映射、§2.4.2 伪代码
- **问题描述**：

  设计中 float→half 使用 `CAST_RINT`（四舍六入五成双），而 `api-arithmetic.md` 最佳实践推荐使用 `CAST_ROUND`（四舍五入）。

  | RoundMode | 策略 | 说明 |
  |-----------|------|------|
  | `CAST_RINT` | 四舍六入五成双 | IEEE 754 标准默认，统计无偏 |
  | `CAST_ROUND` | 四舍五入 | 直觉友好，最佳实践推荐 |

  两者在 Atlas A2 上均受支持（查看 Cast.md 表 4：float→half 支持 `CAST_RINT/CAST_FLOOR/CAST_CEIL/CAST_ROUND/CAST_TRUNC/CAST_ODD/CAST_NONE`），选择任一都是合法的。`CAST_RINT` 在统计意义上更无偏，但 `CAST_ROUND` 更符合通用算子预期。

- **Developer 视角**：只要精度验证通过，两者差异可忽略。此条为建议级别。

- **建议方案**：保持 `CAST_RINT` 也可接受，但建议与最佳实践保持一致，统一使用 `CAST_ROUND`。

---

### 问题 7：FP16 默认应升精度（而非"可选"）

- **类别**：精度风险
- **严重程度**：🟢 建议
- **设计文档位置**：DESIGN.md §2.3 分支场景覆盖、§4.2 精度策略
- **问题描述**：

  设计中将 FP16 升精度列为"可选"（精度敏感场景才启用），但 `api-arithmetic.md` 最佳实践的默认策略为：

  > spec 未明确"输入同量级"时一律升 FP32。通用算子调用方分布未知。

  Add 算子的 spec（两个输入张量逐元素相加）未声明输入同量级，按照最佳实践应默认升精度。

  PLAN.md 中的决策记录（#1）也体现了这一点："默认使用直算路径；升精度路径作为可选优化"。这与最佳实践的建议相反。

- **Developer 视角**：如果默认直算且 FP16 精度验证通过（`MARE < 2^-10`），直算路径可以接受。但如果测试中发现极端值（如 65504 + 0.0625）精度不达标，需要回退到升精度路径。建议先实现直算路径做精度测试，根据结果决定是否默认升精度。

- **建议方案**：保持当前开发计划不变（先 FP16 直算 → 测试 → 按需升精度），但在 PLAN.md 中补充"如果 FP16 直算精度不达标，自动回退到升精度路径"的退避策略。

---

## 审查总结

| 严重程度 | 数量 | 编号 |
|---------|------|------|
| 🔴 阻塞 | 2 | #1 UB 公式 bug, #2 DataCopyPad 参数缺失 |
| 🟡 需讨论 | 3 | #3 Buffer 优化, #4 Double Buffer, #5 类型转换 |
| 🟢 建议 | 2 | #6 RoundMode, #7 FP16 默认升精度 |

**前置条件**：阻塞问题 #1 和 #2 修复后即可进入开发阶段。

---

### Architect 回应

#### 问题 1：UB 大小计算公式有 bug — `* 8` 导致结果膨胀 8 倍
- **回应**：已修改
- **理由**：Developer 分析完全正确。`UB_SIZE = 196608`（单位：字节），`bufferDivisor = 3 * elemBytes`（单位：字节）。`UB_SIZE / bufferDivisor` 直接得到元素数（如 FP32: `196608 / 12 = 16384`），与参考值表一致。公式中 `* 8` 是错误的，会导致计算出的 `ubFormer` 膨胀 8 倍，运行时必定 UB 越界。
- **文档依据**：`ascendc-tiling-design/references/elewise/tiling.md` §二 UB 切分；DESIGN.md 自身参考值表 `maxElemNum = 16384` 反推验证
- **DESIGN.md 变更**：§2.2 UB 切分策略中直算分支和升精度分支的 `maxElemNum` 公式均去掉 `* 8`

#### 问题 2：DataCopyPad CopyIn（GM→VECIN）缺少 padParams 参数
- **回应**：已修改
- **理由**：Developer 分析完全正确。查阅 `DataCopyPad(ISASI).md` 官方 API 文档，GM→Local Memory 方向的函数原型为 4 参数版本：`DataCopyPad(dst, src, dataCopyParams, padParams)`。不存在 3 参数的 GM→VECIN 重载。CopyOut（VECOUT→GM）方向才是 3 参数版本。伪代码中所有 CopyIn 均需补充 `{false, 0, 0, 0}` 的 padParams。
- **文档依据**：`asc-devkit/docs/api/context/DataCopyPad(ISASI).md` — 函数原型"通路：Global Memory→Local Memory"章节，所有签名均含 `padParams` 参数；`ascendc-api-best-practices/references/api-datacopy.md` 场景4 完整示例
- **DESIGN.md 变更**：§2.4.1 和 §2.4.2 中所有 CopyIn 伪代码补充第 4 参数 `{false, 0, 0, 0}`

#### 问题 3：FP16 升精度分支多用 1 个 FP32 Buffer（可用 in-place 优化）
- **回应**：已修改
- **理由**：Developer 分析正确。`api-arithmetic.md` 场景3 明确指出：`Add/Sub<float>` 在 Vector 上支持 dst 与 src 别名，因此 K=2 份 FP32 即可（dst 复用 src0Fp32）。标准范式为 `Add(src0Fp32, src0Fp32, src1Fp32, count)`。优化后 UB 总用量从 `9 * ubFormer` 降为 `7 * ubFormer`，`ubFormer` 从 10880 提升至 14016，直接减少 UB 循环次数。
- **文档依据**：`ascendc-api-best-practices/references/api-arithmetic.md` §场景3 "标准范式"和 "API 别名约束决定 K" 说明
- **DESIGN.md 变更**：
  - §1.5 FP16 升精度 Buffer 规划表：从 6 个 Buffer 改为 5 个（K=3→K=2），总 UB 从 `9 * ubFormer` 改为 `7 * ubFormer`
  - §1.4 分支差异对比表：UB Buffer 数从 6 改为 5
  - §2.4.2 FP16 升精度伪代码：改为 TBuf 连续分配 `2 * ubFormer * sizeof(float)`，Add 使用 in-place 写法
  - §2.2 升精度分支公式：`bufferDivisor` 从 18 改为 14，`ubFormer` 从 10880 改为 14016
  - §1.3 数据流图：更新为 in-place 模式

#### 问题 4：Double Buffer 未纳入 Buffer 规划
- **回应**：保留原设计
- **理由**：当前设计为 v1 基线版本，使用 `num=1`（无 Double Buffer）是合理的起点。Double Buffer 虽能显著提升性能（MTE2/MTE3 与 Vector 并行），但会带来额外复杂度：buffer 数量翻倍、UB 单次处理量减半、调试难度增加。v1 先确保功能正确和精度达标，Double Buffer 作为后续性能优化项。`api-buffer.md` 明确 Double Buffer 由 `InitBuffer(que, 2, size)` 的 `num` 参数控制，实现时只需修改 `num` 参数和 `bufferDivisor`，无需重新设计架构。
- **文档依据**：`ascendc-api-best-practices/references/api-buffer.md` §Double Buffer 流水线并行 — "单循环 + `InitBuffer(que, 2, size)` 自动管理"
- **DESIGN.md 变更**：无变更。PLAN.md 中记录为后续优化项。

#### 问题 5：API count 参数类型与伪代码变量类型不匹配
- **回应**：部分修改
- **理由**：Developer 的分析有道理。`Add` 的 `count` 参数类型为 `const int32_t&`，`Cast` 为 `uint32_t`，`DataCopyPad` 的 `blockLen` 为 `uint32_t`，而伪代码中 `curLen` 为 `int64_t`。虽然单 tile 的 `curLen` 不会超过 `int32_t` 范围（ubFormer 最大约 32768），但显式 cast 能消除编译器 warning 并明确意图。采纳建议，在伪代码中添加 `static_cast`。
- **文档依据**：`asc-devkit/docs/api/context/Add.md` — count 参数类型 `const int32_t&`；`DataCopyPad(ISASI).md` — blockLen 类型 `uint32_t`
- **DESIGN.md 变更**：§2.4.1 和 §2.4.2 伪代码中所有 count/blockLen 参数添加 `static_cast` 显式类型转换

#### 问题 6：float→half Cast 的 RoundMode 建议 CAST_ROUND
- **回应**：已修改
- **理由**：采纳建议。`api-precision.md` 和 `api-arithmetic.md` 最佳实践均推荐 float→half 使用 `CAST_ROUND`（四舍五入），与通用算子直觉一致。`CAST_RINT`（四舍六入五成双）在统计意义上更无偏，但对通用 Add 算子而言 `CAST_ROUND` 更符合预期。Atlas A2 两种 RoundMode 均支持。
- **文档依据**：`ascendc-api-best-practices/references/api-precision.md` §Cast RoundMode 选择 — "float→half: `CAST_ROUND`"；`ascendc-api-best-practices/references/api-arithmetic.md` §场景3 标准范式
- **DESIGN.md 变更**：§1.2 API 映射表、§1.2.1 API 语义验证表、§2.4.2 伪代码中 `CAST_RINT` 全部改为 `CAST_ROUND`

#### 问题 7：FP16 默认应升精度（而非"可选"）
- **回应**：保留原设计（附带补充）
- **理由**：`api-arithmetic.md` 的默认策略确实建议 spec 未明确"输入同量级"时一律升 FP32。Add 算子的 spec 未声明输入同量级，按最佳实践应默认升精度。但当前开发策略（先 FP16 直算 → 精度测试 → 按需升精度）是务实的：如果 FP16 直算已通过精度验证（MARE < 2^-10），直算路径性能更优（少 3 条指令）。两阶段策略不矛盾——先验证，不达标再升级。支持 Developer 的补充建议：在 PLAN.md 中记录退避策略。
- **文档依据**：`ascendc-api-best-practices/references/api-arithmetic.md` §默认策略 — "spec 未明确'输入同量级'时一律升 FP32"
- **DESIGN.md 变更**：无变更。PLAN.md 中补充退避策略记录。

---

### 回应统计
- 接受 4 项（#1 UB 公式 bug, #2 DataCopyPad 参数缺失, #3 Buffer in-place 优化, #6 RoundMode）
- 保留原设计 2 项（#4 Double Buffer, #7 FP16 默认升精度）
- 部分修改 1 项（#5 类型转换）
