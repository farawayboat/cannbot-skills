# 代码审查 Prompt 模板

**目录**：
- [使用时机](#使用时机)
- [单分支代码审查](#单分支代码审查)
- [⚠️ 反模式警示](#️-反模式警示必须检查)
- [⚠️ 强制检查点](#️-强制检查点)

---

## 使用时机

**每个分支代码编写完成后，编译之前，必须使用此模板进行代码审查。**

**详细流程和强制要求**：参见 [phase2-implementation.md](phase2-implementation.md) 中的"反模式警示"和"编译前检查"。

**⚠️ API 验证清单**：统一参考 [api-verification-checklist.md](api-verification-checklist.md)，所有 API 使用验证都遵循该清单。

**⚠️ 双 Agent 讨论机制**：如果有分歧，必须遵循 [agent-discussion-mechanism.md](agent-discussion-mechanism.md)！

---

## ⚠️ 反模式警示（必须检查）

### ❌ 反模式 1：Tiling 计算在 Kernel 中

```cpp
// ❌ 错误：在 Kernel Init() 中计算 Tiling 参数
__aicore__ inline void Init(..., uint32_t totalRows, uint32_t rLength) {
    // 浪费计算资源（每个 core 都要算一次）
    uint32_t ubPerRow = ((rLength * sizeof(T) + 31) / 32) * 32;
    uint32_t availableUB = 192 * 1024 - 32 - 4096;
    rowsPerLoop = availableUB / (2 * ubPerRow);  // ⛔️ 错误！
}
```

**后果**：
- ❌ 每个 core 重复计算一次（浪费计算资源）
- ❌ 性能下降（计算开销）
- ❌ 代码冗余（每个分支都要写一遍）

**✅ 正确做法**：

```cpp
// ✅ 正确：在 common.h 中定义 Host 侧计算函数
inline void ComputeXxxTiling(XxxTilingData& tiling, ...) {
    tiling.rowsPerLoop = ...;  // Host 侧计算一次
}

// ✅ 正确：在 xxx.asc 的 main() 中调用
int32_t main() {
    XxxTilingData tiling;
    ComputeXxxTiling(tiling, totalRows, rLength);  // Host 侧计算
    KernelCall(..., (uint8_t*)&tiling);
}

// ✅ 正确：在 Kernel 中直接使用
__aicore__ inline void Init(..., const XxxTilingData& tiling) {
    rowsPerLoop = tiling.rowsPerLoop;  // 直接赋值
}
```

**优势**：
- ✅ 只计算一次（Host 侧）
- ✅ 性能最优（无重复计算）
- ✅ 代码简洁（Kernel 只负责执行）

**⚠️ 违反此要求的代码将无法通过审查！**

---

### ❌ 反模式 2：API 参数凭记忆

- ❌ 错误：凭记忆写 API 参数
- ✅ 正确：查阅官方文档 `asc-devkit/docs/api/context/`

### ❌ 反模式 3：未参考示例就实现复杂逻辑

- ❌ 错误：自己设计复杂实现
- ✅ 正确：参考 `asc-devkit/examples/` 中的示例

---

## ⚠️ 强制检查点

**审查时必须勾选以下检查点，任何一项未通过直接判定为"不通过"**：

### 1. 数据搬运 API（最高优先级）

- [ ] **GM → UB 使用 DataCopyPad**
  - ❌ 使用 DataCopy（无法处理非对齐）→ ✅ 使用 DataCopyPad
  - ❌ 手动循环搬运（效率低）→ ✅ 使用 DataCopyPad
  
- [ ] **UB → GM 使用 DataCopyPad**
  - ❌ 使用 DataCopy → ✅ 使用 DataCopyPad
  - ❌ 手动循环搬运 → ✅ 使用 DataCopyPad

- [ ] **DataCopyPad 参数正确**
  - 有效长度（rLength）vs 对齐长度（rLengthAlign）区分清楚
  - 参数顺序正确：`{rows, rLength, rLengthAlign, 0, 0}`（AR 模板）
  - 多维参数正确：`{rLength, a0TileLen, a0Length, rLengthAlign, a0TileLen}`（ARA 模板）

**示例**：
```cpp
// ✅ 正确：CopyIn（GM → UB）
AscendC::DataCopyPad(xLocal, xGm[tiling.startIdx], 
    {rowsThisLoop, tiling.rLength, tiling.rLengthAlign, 0, 0});

// ✅ 正确：CopyOut（UB → GM）
AscendC::DataCopyPad(yGm[tiling.startIdx], yLocal,
    {rowsThisLoop, tiling.rLength, tiling.rLengthAlign, 0, 0});

// ❌ 错误：使用 DataCopy
AscendC::DataCopy(xLocal, xGm[...], size);  // ⛔️ 无法处理非对齐
```

### 2. Tiling 计算位置（最高优先级）

- [ ] Tiling 参数计算在 Host 侧完成
- [ ] Kernel Init() 中只做赋值，不做计算
- [ ] 使用 `ComputeXxxTiling()` 函数

### 3. 分支判断位置（最高优先级）

- [ ] 分支判断逻辑在 Host 侧完成
- [ ] Kernel 中**无** if/switch 分支判断
- [ ] 使用 `DetermineBranch()` 函数

### 4. 禁止事项

- [ ] **无 `std::` 命名空间函数**（kernel 中禁止）
  - ❌ `std::min/std::max` → ✅ `(a < b) ? a : b` 或 `AscendC::Min/Max`
  - ❌ `std::abs` → ✅ `AscendC::Abs`
  - ❌ `std::sqrt` → ✅ `AscendC::Sqrt`
  - ❌ `std::pow` → ✅ `AscendC::Power`
  - ❌ `std::exp/std::log` → ✅ `AscendC::Exp/Log`
  - ❌ `std::sin/std::cos/std::tan` → ✅ `AscendC::Sin/Cos/Tan`
  - ❌ `std::floor/std::ceil/std::round` → ✅ `AscendC::Floor/Ceil/Round`

- [ ] **无动态内存分配**（禁止 `new`/`malloc`/`free`）

- [ ] **无递归调用**

- [ ] **无未初始化的变量**

### 5. API 注释规范 ⚠️ **强制检查**

- [ ] **每个 API 调用都有参数注释**
  - ✅ 包含 API 名称
  - ✅ 包含功能说明
  - ✅ 包含参数说明（逐个解释）
  - ✅ 包含关键标注（有效长度 vs 对齐长度等）

**示例**：
```cpp
// ✅ 正确：完整的 API 注释
// API: DataCopyPad
// 功能: 从 GM 加载数据到 UB(CopyIn)
// 参数:
//   - dst: xLocal - 目标地址(UB)
//   - src: xGm[startIdx] - 源地址(GM)
//   - padParams: {rowsThisLoop, rLength, rLengthAlign, 0, 0}
//     - rowsThisLoop: 处理的行数
//     - rLength: 有效数据长度(非对齐)
//     - rLengthAlign: 对齐后长度(UB 存储)
AscendC::DataCopyPad(xLocal, xGm[tiling.startIdx], 
    {rowsThisLoop, tiling.rLength, tiling.rLengthAlign, 0, 0});

// ❌ 错误：缺少注释
AscendC::DataCopyPad(xLocal, xGm[tiling.startIdx], 
    {rowsThisLoop, tiling.rLength, tiling.rLengthAlign, 0, 0});  // ⛔️
```

### 6. API 使用验证（参考 api-verification-checklist.md）

- [ ] **API 文档已查阅**：所有使用的 API 都查阅了官方文档
- [ ] **参数已验证**：参数数量、类型、顺序正确
- [ ] **限制已确认**：满足 API 的所有限制条件（对齐、类型等）
- [ ] **示例已参考**：参考了至少一个官方示例

### 7. 内存安全

- [ ] **AllocTensor/FreeTensor 配对**：所有路径都有配对
- [ ] **EnQue/DeQue 配对**：Queue 操作正确
- [ ] **无 Buffer 泄漏**：检查所有分支路径

### 8. Reduce API 语义验证（针对归约类算子）

**对于归约类算子，必须执行以下检查**：

- [ ] **数据布局确认**：已在设计文档中明确数据布局（AR: 连续 / ARA: 带 stride）
- [ ] **API 选择正确**：
  - AR 模板（A0=1）：使用 Level 2 API
  - ARA 模板（A0>1）：使用 Pattern API
- [ ] **对齐要求确认**：满足 API 的对齐要求

**⚠️ 违反强制检查点的代码将无法通过审查！**

---

## 单分支代码审查

**使用场景**：审查单个分支的代码实现

**Prompt 模板**：

```
你是一位 Ascend C 算子代码审查专家。请审查 {算子名} 算子的 {分支名} 分支代码实现。

**审查文档**：
- 设计文档：`cannbot_generated/{算子名}/docs/design.md`
- 代码文件：
  - `cannbot_generated/{算子名}/{算子名}.asc` - 主入口
  - `cannbot_generated/{算子名}/{算子名}_{分支}.h` - {分支名}分支实现

**审查维度（10分制）**：

1. **设计文档一致性**（2分）
   - 代码是否完全按照设计文档实现？
   - Buffer 规划是否一致？
   - Tiling 参数计算是否一致？
   - 分支判断逻辑是否一致？

2. **编码规范**（1分）
   - 是否遵循 Ascend C 编码规范？
   - 命名是否清晰？
   - **每个 API 调用是否有参数注释？** ⚠️ **强制检查**
   - 代码结构是否清晰？

3. **API 正确性**（2分）⚠️ **重点**
   - **API 是否用错**：
     - 参数类型是否正确？
     - 参数顺序是否正确？
     - 调用方式是否正确？
   - **API 功能是否符合算子功能**：
     - 选择的 API 是否能实现预期功能？
     - 是否避免了禁用的 API？
   - **强制验证**：
     - 查阅官方 API 文档
     - 参数类型验证
     - 参考官方示例
   - **常见 API 错误**：
     - Reduce API：Level 2 vs Pattern 接口选择
     - Cast API：参数数量和类型
     - DataCopyPad：参数构造
     - 算术 API：Adds/Muls vs Duplicate+Sub/Div

4. **编译环境兼容性**（2分）
   - **禁止使用 std:: 计算函数**
   - **禁止使用不存在的类型**
   - **命名空间正确**

5. **性能优化**（2分）
   - 是否使用了最佳实践（Adds/Muls 优化）？
   - Buffer 使用是否高效？
   - 是否有不必要的内存拷贝？
   - 是否考虑了流水线优化？

6. **完整性**（0.5分）
   - 是否支持设计文档中的所有数据类型？
   - 是否处理了边界条件？
   - 是否考虑了非对齐情况？

7. **可维护性**（0.5分）
   - 代码是否易于理解？
   - 是否易于扩展？
   - 错误处理是否充分？

**审查要求**：
1. 阅读完整的设计文档和代码
2. 对照设计文档逐项检查
3. **重点检查 API 使用是否正确**（参考 [api-verification-checklist.md](api-verification-checklist.md)）
4. **⚠️ 逐项检查强制检查点**（见上方"⚠️ 强制检查点"章节）
5. 识别潜在问题和风险
6. 给出每个维度的得分和总分
7. **⚠️ 如果任何强制检查项未通过，直接判定为"不通过"（即使总分 >= 8.5）**
8. 如果总分 < 8.5，列出必须修改的问题
9. **⚠️ 如果与 Implementation Agent 有分歧，启动双 Agent 讨论**（参见 [agent-discussion-mechanism.md](agent-discussion-mechanism.md)）

**输出格式**：
```
## 代码审查结果

### ⚠️ 强制检查项（必须全部通过）

| 检查项 | 状态 |
|-------|------|
| 数据搬运 API（DataCopyPad） | ✅/❌ |
| Tiling 计算位置（Host 侧） | ✅/❌ |
| 分支判断位置（Host 侧） | ✅/❌ |
| 禁止事项（std::、动态内存等） | ✅/❌ |
| API 注释规范 | ✅/❌ |
| API 使用验证 | ✅/❌ |
| 内存安全 | ✅/❌ |
| Reduce API 语义验证（如适用） | ✅/❌ |

**强制检查结论**：✅ 全部通过 / ❌ 存在未通过项

**⚠️ 如果任何强制检查项未通过，直接判定为"不通过"，无需继续评分！**

---

### 维度得分
1. 设计文档一致性：X/2
2. 编码规范：X/1
3. API 正确性：X/2
4. 编译环境兼容性：X/2
5. 性能优化：X/2
6. 完整性：X/0.5
7. 可维护性：X/0.5

**总分：X/10**

### 主要优点
- ...

### 需要改进的问题

**必须修改**（影响正确性）：
1. {问题描述}
   - 位置：{文件}:{行号}
   - 原因：{说明}
   - 修复：{建议}

**建议改进**（影响性能/可维护性）：
1. {问题描述}
   - 建议：{说明}

### 准出判定
[ ] 通过（强制检查项全部通过 且 总分 >= 8.5）
[ ] 不通过（强制检查项未通过 或 总分 < 8.5，需要修改）
```

请开始审查。
```
