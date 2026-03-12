# API 使用验证清单（通用版）

**目录**：
- [强制要求](#️-强制要求)
- [1. 通用 API 验证流程](#1-通用-api-验证流程)
- [2. 常见 API 错误模式](#2-常见-api-错误模式)
- [3. API 分类验证要点](#3-api-分类验证要点)
- [4. 审查输出格式](#4-审查输出格式通用版)
- [5. 参考资源](#5-参考资源)
- [6. 检查清单](#6-检查清单)
- [7. 常见问题 FAQ](#7-常见问题-faq)

---

## ⚠️ 强制要求

**在代码审查和编译之前，必须完成以下验证步骤！**

**适用范围**：所有 Ascend C API（Reduce、Copy、Compute、Cast 等）

**核心原则**：**API 参数语义必须与数据布局匹配，禁止凭直觉或记忆选择参数**

**⚠️ 高风险场景**：
1. **Reduce Pattern API**：Pattern 参数（RA/AR）必须与数据布局匹配
2. **BinaryRepeatParams**：stride 参数必须与广播需求匹配
3. **DataCopyPad**：blockLen vs alignedLen 必须区分清楚
4. **Cast**：RoundMode 必须根据转换方向选择

**⚠️ 强制验证步骤**：
1. [ ] 识别关键 API（带复杂参数的 API）
2. [ ] 明确数据布局（维度顺序、含义）
3. [ ] 查阅官方文档（参数语义）
4. [ ] 对照数据布局验证参数
5. [ ] 在设计文档中记录验证结果

---

## 1. 通用 API 验证流程

### 步骤 1：理解数据布局

**必须回答的问题**：
- 数据在内存中如何排列？（维度、顺序、对齐）
- 输入输出 Shape 是什么？
- 需要执行什么操作？（归约、转换、计算）

**示例**：
```cpp
// AR 模板：逐行处理
// 数据布局：[A1, R] - 每行连续
// 操作：沿每行归约 → 输出标量

// ARA 模板：跨行处理  
// 数据布局：[R, A0] - 每列不连续
// 操作：沿 R 维度归约 → 输出向量 [A0]
```

### 步骤 2：查阅官方文档 ⚠️ 强制

**必须查阅**：
1. **API 文档**：`asc-devkit/docs/api/context/{API名称}.md`
2. **确认内容**：
   - 函数签名（参数类型、顺序、数量）
   - 使用限制（对齐要求、数据类型支持）
   - 性能建议

**示例**：
```cpp
// 查阅：asc-devkit/docs/api/context/ReduceMax.md

// Level 2 接口：逐行处理，无对齐要求
void ReduceMax(const LocalTensor<T>& dst, 
               const LocalTensor<T>& src,
               const LocalTensor<T>& sharedTmpBuffer,
               const uint32_t count,
               bool calIndex = false);

// Pattern 接口：批量处理，需要32字节对齐
void ReduceMax(const LocalTensor<T>& dst,
               const LocalTensor<T>& src,
               const LocalTensor<T>& sharedTmpBuffer,
               const uint32_t shape[2],
               bool isInit = false);
```

### 步骤 3：参考官方示例

**查找方法**：
```bash
# 查找 API 使用示例
grep -r "ReduceMax" asc-devkit/examples/ --include="*.asc" | head -10

# 查找特定 Pattern 示例
grep -r "Pattern::" asc-devkit/examples/ --include="*.asc" | head -10
```

**对比内容**：
- 官方示例如何使用该 API？
- 参数如何传递？
- 有什么注意事项？

### 步骤 4：对比验证

**检查清单**：
- [ ] 数据布局是否匹配？
- [ ] API 参数类型是否正确？
- [ ] 是否满足使用限制（对齐、类型等）？
- [ ] 是否有更优的 API 选择？

---

## 2. 常见 API 错误模式

### 错误 1：凭记忆使用 API

**错误示例**：
```cpp
// ❌ 凭记忆写参数，缺少 RoundMode
Cast<float, half>(dst, src, count);

// ✅ 查阅文档后，确认需要 RoundMode
Cast<float, half>(dst, src, RoundMode::CAST_NONE, count);
```

**防护措施**：
- 使用任何 API 前，**必须**查阅官方文档
- 确认参数数量、类型、顺序

### 错误 2：忽略对齐要求

**错误示例**：
```cpp
// ❌ Pattern 接口要求 32 字节对齐，但 rLength=13 不对齐
uint32_t srcShape[] = {1, rLength};  // 13，非对齐
AscendC::ReduceMax<T, Pattern::Reduce::AR>(..., srcShape, true);

// ✅ 使用 Level 2 接口（无对齐要求）
AscendC::ReduceMax<T>(dst, src, tmp, rLength, false);

// ✅ 或先对齐数据
uint32_t alignedLen = ((rLength * sizeof(T) + 31) / 32) * 32 / sizeof(T);
```

**防护措施**：
- 查阅 API 文档中的"使用限制"章节
- 检查数据是否满足对齐要求

### 错误 3：类型不匹配

**错误示例**：
```cpp
// ❌ tmpBuffer 类型与 dst/src 不匹配
AscendC::LocalTensor<uint8_t> tmpBuffer = tmpBuf.Get<uint8_t>();
AscendC::ReduceMax<float>(dst, src, tmpBuffer, count);

// ✅ tmpBuffer 类型必须匹配
AscendC::LocalTensor<T> reduceTmpLocal = reduceBuf.Get<T>();
AscendC::ReduceMax<T>(dst, src, reduceTmpLocal, count);
```

**防护措施**：
- 检查所有 buffer 的类型声明
- 模板参数 T 必须一致

### 错误 4：参数顺序错误

**错误示例**：
```cpp
// ❌ DataCopyPad 参数顺序错误
AscendC::DataCopyPad(dst, src, padParams, copyParams);

// ✅ 查阅文档确认正确顺序
AscendC::DataCopyPad(dst, src, copyParams, padParams);
```

**防护措施**：
- 不确定时查阅文档
- 参考官方示例

---

## 3. API 分类验证要点

### Reduce 类 API

**验证要点**：
- [ ] 接口选择：Level 2（逐行） vs Pattern（批量）
- [ ] 对齐要求：Pattern 接口需要 32 字节对齐
- [ ] tmpBuffer 类型：必须与 dst/src 相同
- [ ] Pattern 选择（如果使用）：根据数据布局判断

### Copy 类 API

**验证要点**：
- [ ] 参数顺序：`DataCopyPad(dst, src, copyParams, padParams)`
- [ ] stride 计算：blockLen 单位是字节还是元素
- [ ] 对齐处理：是否需要 padding

### Compute 类 API（Add/Mul/Sub/Div/Exp/Log 等）

**验证要点**：
- [ ] 参数数量：是否有 repeatTimes 和 BinaryRepeatParams
- [ ] 广播操作：如何设置 stride 参数
- [ ] mask 计算：如何计算有效元素数量

### Cast 类 API

**验证要点**：
- [ ] 参数数量：必须包含 RoundMode
- [ ] RoundMode 选择：根据转换方向选择合适的模式
- [ ] 类型支持：确认源类型和目标类型是否支持

---

## 4. 审查输出格式（通用版）

**在代码审查报告中，必须包含**：

```markdown
### ⚠️ API 使用验证

**API 名称**：{API_NAME}

**验证步骤**：
1. **数据布局**：
   - 输入：{描述输入数据布局}
   - 输出：{描述输出数据布局}
   - 操作：{描述需要执行的操作}

2. **文档查阅**：
   - 文档路径：`asc-devkit/docs/api/context/{API_NAME}.md`
   - 函数签名：{列出函数签名}
   - 使用限制：{列出限制条件}

3. **示例对比**：
   - 参考示例：`asc-devkit/examples/xxx/example.asc`
   - 对比结果：{描述与示例的异同}

4. **验证结果**：
   - [ ] 数据布局匹配
   - [ ] 参数类型正确
   - [ ] 满足使用限制
   - [ ] 无更优选择

**结论**：✅ 正确 / ❌ 需要修改
```

---

## 5. 参考资源

| 资源类型 | 路径 | 说明 |
|---------|------|------|
| API 文档 | `asc-devkit/docs/api/context/` | 所有 API 的官方文档 |
| 官方示例 | `asc-devkit/examples/` | 官方示例代码 |
| 设计指南 | `.opencode/skills/ascendc-api-best-practices/references/` | API 最佳实践 |
| 算子设计 | `.opencode/skills/ascendc-operator-kernel-design/references/` | 算子设计指南 |

---

## 6. 检查清单

**在提交代码前，必须确认**：

- [ ] **文档查阅**：所有使用的 API 都已查阅官方文档
- [ ] **参数验证**：参数数量、类型、顺序与文档一致
- [ ] **限制检查**：满足 API 的所有使用限制（对齐、类型等）
- [ ] **示例对比**：参考了至少一个官方示例
- [ ] **注释记录**：复杂或容易误解的地方添加了注释

---

## 7. 常见问题 FAQ

**Q1：不确定 API 用法怎么办？**
- A：**必须**查阅官方文档，参考官方示例，禁止凭记忆或猜测

**Q2：文档和示例不一致怎么办？**
- A：优先遵循文档，记录差异，后续向官方反馈

**Q3：没有找到相关示例怎么办？**
- A：扩大搜索范围，查阅类似 API 的示例，或咨询官方
