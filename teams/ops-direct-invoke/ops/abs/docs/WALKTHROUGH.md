# Abs 算子设计串讲

---

## 审查结论

- [x] 设计可直接开发（无阻塞问题）
- [ ] 设计需要修改后开发（有阻塞/讨论问题）
- [ ] 设计存在严重问题，无法开发

**总体评价**：设计方案整体清晰、可行。API 选择正确（已通过官方文档验证），数据流合理，内存规划充裕。伪代码存在两处可扩展性缺陷（GM 偏移处理），但不影响当前特定用例（shape=[1,128], half）的开发。建议在开发前修正伪代码，使其成为可复用的模板。

---

## 审查依据

| 审查项 | 验证方法 |
|-------|---------|
| Abs API | 已查阅 `asc-devkit/docs/api/context/Abs.md`，确认签名 `Abs(dst, src, count)` 支持 half，A2 平台支持 ✅ |
| DataCopyPad API | 已查阅 `asc-devkit/docs/api/context/DataCopyPad(ISASI).md`，确认 `DataCopyParams` + `DataCopyPadParams` 签名 ✅ |
| API 变体搜索 | `ls asc-devkit/docs/api/context/ | grep -iE "^Abs"` → 结果：Abs.md, Abs-15.md, abs-1.md, AbsSub.md, AbsSub(ISASI).md。已排除 Abs-15（Reg 级，仅 950PR/DT）和 abs-1（标量），选择 Abs.md（tensor 前 n 个数据计算）✅ |
| 参考模板 | 已阅读 `asc-devkit/examples/01_simd_cpp_api/00_introduction/01_vector/basic_api_tque_add/add.asc` ✅ |

---

## 质疑清单

---

### 问题 1：伪代码 CopyIn/CopyOut 缺少 GM 多核偏移处理

- **类别**：多核策略 / 伪代码可实现性
- **严重程度**：🟡 需讨论
- **设计文档位置**：DESIGN.md §2.4 伪代码 CopyIn/CopyOut 部分

**问题描述**：

伪代码中 CopyIn 使用 `xGm`、CopyOut 使用 `yGm` 进行数据搬运，未展示多核场景下按 `blockIdx` 的偏移处理：

```cpp
// 当前伪代码（DESIGN.md §2.4）
DataCopyPad(xLocal, xGm, {1, count * sizeof(half), 0, 0}, {false, 0, 0, 0});
```

而 add_kernel 官方模板的做法是：

```cpp
// 官方模板（add.asc）
xGm.SetGlobalBuffer((__gm__ float *)x + this->blockLength * AscendC::GetBlockIdx(), this->blockLength);
// CopyIn 中按 progress 偏移
AscendC::DataCopy(xLocal, xGm[progress * this->tileLength], this->tileLength);
```

**Developer 视角**：

当开发者按照伪代码实现后，如果扩展到多核场景（如 shape=[1,8192]，需要多核并行），所有核都会从 `xGm[0]` 开始读取同一份数据，导致结果错误。虽然设计文档 §2.1 提到"动态核数"和"均分 tiles 给各核"，但伪代码未体现这一策略，开发者需要自行猜测实现方式。

**建议方案**：

伪代码 Init 中增加 `SetGlobalBuffer` 的偏移处理，CopyIn/CopyOut 中增加 progress 偏移：

```cpp
// Init 中
xGm.SetGlobalBuffer((__gm__ half*)x + blockLength * GetBlockIdx(), blockLength);
yGm.SetGlobalBuffer((__gm__ half*)y + blockLength * GetBlockIdx(), blockLength);

// CopyIn 中
DataCopyPad(xLocal, xGm[progress * tileLength], {1, count * sizeof(half), 0, 0}, {false, 0, 0, 0});

// CopyOut 中
DataCopyPad(yGm[progress * tileLength], yOut, {1, count * sizeof(half), 0, 0});
```

> **注意**：当前 shape=[1,128] 单核场景下无功能影响，但伪代码应展示正确模式以便复用。

---

### 问题 2：伪代码 Process 循环未按模板使用 progress 偏移

- **类别**：伪代码可实现性
- **严重程度**：🟡 需讨论
- **设计文档位置**：DESIGN.md §2.4 Process 循环部分

**问题描述**：

伪代码 Process 函数传递 `count` 给 CopyIn/Compute/CopyOut，但未传递 tile 索引（progress）：

```cpp
// 当前伪代码
for (uint32_t i = 0; i < tileNum; i++) {
    uint32_t count = (i == tileNum - 1) ? tailTileElementNum : TILE_LENGTH;
    CopyIn(count);
    Compute(count);
    CopyOut(count);
}
```

官方模板传递的是 `progress`（tile 索引），函数内部根据 progress 计算 GM 偏移：

```cpp
// 官方模板
int32_t loopCount = this->tileNum * BUFFER_NUM;
for (int32_t i = 0; i < loopCount; i++) {
    CopyIn(i);    // progress = i
    Compute(i);
    CopyOut(i);
}
```

**Developer 视角**：

当数据量超过单 tile 时（如 shape=[1,8192]，tileLength=128，需要 64 个 tile），当前伪代码无法知道每个 tile 应从 GM 的哪个位置读取数据。需要同时传入 progress 和 count 两个参数。

**建议方案**：

修改伪代码，传递 progress 参数：

```cpp
for (int32_t i = 0; i < loopCount; i++) {
    CopyIn(i);
    Compute(i);
    CopyOut(i);
}

// CopyIn 中根据 progress 计算 count
void CopyIn(int32_t progress) {
    uint32_t count = (progress == loopCount - 1) ? tailLength : tileLength;
    LocalTensor<half> xLocal = inQueueX.AllocTensor<half>();
    DataCopyPad(xLocal, xGm[progress * tileLength], {1, count * sizeof(half), 0, 0}, {false, 0, 0, 0});
    inQueueX.EnQue(xLocal);
}
```

---

### 问题 3：Double Buffer 在单 tile 场景下无实际收益

- **类别**：内存规划
- **严重程度**：🟢 建议
- **设计文档位置**：DESIGN.md §1.5 Buffer 规划、§2.4 伪代码

**问题描述**：

设计规划了 Double Buffer（depth=2），inQueueX 和 outQueueY 各 2 块 buffer，总共 1KB。但在当前场景下：
- totalLength = 128，TILE_LENGTH = 128，tileNum = 1
- Process 循环仅执行 1 次
- Double Buffer 需要至少 2 次迭代才能体现 MTE2/Vector 重叠

Double Buffer 在单 tile 场景下仅多占用 512B UB（从 512B → 1024B），但无法实现搬运与计算的并行。

**Developer 视角**：

这不是功能问题（UB 总量仅 1KB，远低于 192KB 限制）。但如果未来扩展到大 shape，Double Buffer 会生效。保留 Double Buffer 设计是合理的，建议在伪代码中注释说明当前场景下无收益，但为扩展性保留。

**建议方案**：

无需修改。在代码中添加注释说明即可：

```cpp
// Double Buffer: 当前 128 元素单 tile 无实际并行收益，
// 但保留 depth=2 设计以支持未来大 shape 扩展
pipe->InitBuffer(inQueueX, 2, TILE_LENGTH * sizeof(half));
```

---

### 问题 4：Abs count 参数存在 uint32_t → int32_t 隐式转换

- **类别**：伪代码可实现性
- **严重程度**：🟢 建议
- **设计文档位置**：DESIGN.md §2.4 Compute 部分

**问题描述**：

伪代码中 `count` 为 `uint32_t` 类型，但 `Abs` API 的 count 参数类型为 `const int32_t&`：

```cpp
// API 签名（Abs.md）
template <typename T>
__aicore__ inline void Abs(const LocalTensor<T>& dst, const LocalTensor<T>& src, const int32_t& count);

// 伪代码
uint32_t count = ...;
Abs(yLocal, xIn, count);  // uint32_t → int32_t 隐式转换
```

**Developer 视角**：

当前 count 最大值为 128，隐式转换安全。但应遵循 API 签名使用 `int32_t` 类型，避免编译器警告或未来扩展时的潜在问题。

**建议方案**：

将 count 声明为 `int32_t`，或在使用 Abs 时显式转换：

```cpp
int32_t count = (i == loopCount - 1) ? static_cast<int32_t>(tailLength) : static_cast<int32_t>(tileLength);
Abs(yLocal, xIn, count);
```

---

### 问题 5：缺少 Tiling 结构体定义的伪代码

- **类别**：伪代码可实现性
- **严重程度**：🟢 建议
- **设计文档位置**：DESIGN.md §2.4

**问题描述**：

伪代码展示了 Kernel 类（Init/Process/CopyIn/Compute/CopyOut），但缺少：
1. `AbsTilingData` 结构体定义（Host 与 Kernel 之间的 Tiling 传递）
2. Host 侧 Tiling 计算逻辑（如何确定 blockNum、tileNum、tileLength）
3. Kernel 入口函数 `abs_custom<<<>>>` 的调用签名

PLAN.md §4 Phase 1 提到"修改 Tiling 结构体：AddTilingData → AbsTilingData"，但 DESIGN.md 伪代码中未体现。

**Developer 视角**：

Tiling 结构体是 Host 和 Kernel 的数据契约。如果伪代码不定义清楚，开发者需要自行决定字段（totalLength、tileNum、tileLength 等），可能出现 Host 计算与 Kernel 使用不一致的问题。

**建议方案**：

在 §2.4 补充 Tiling 结构体定义和 Host 侧计算逻辑：

```cpp
struct AbsTilingData {
    uint32_t totalLength;   // 总元素数
    uint32_t tileLength;    // 单 tile 元素数
    uint32_t tileNum;       // 每核 tile 数（× BUFFER_NUM = 总循环次数）
};
```

---

### 问题 6：伪代码 Process 循环次数计算与官方模板不一致

- **类别**：伪代码可实现性
- **严重程度**：🟢 建议
- **设计文档位置**：DESIGN.md §2.4 Process 部分

**问题描述**：

设计伪代码使用 `tileNum` 作为循环次数，而官方模板使用 `tileNum * BUFFER_NUM`：

```cpp
// 设计伪代码
for (uint32_t i = 0; i < tileNum; i++) { ... }

// 官方模板（add.asc）
int32_t loopCount = this->tileNum * BUFFER_NUM;  // BUFFER_NUM = 2
for (int32_t i = 0; i < loopCount; i++) { ... }
```

对应地，官方模板的 tileLength 计算也除以了 BUFFER_NUM：
```cpp
this->tileLength = this->blockLength / tileNum / BUFFER_NUM;
```

这意味着 Double Buffer 模式下，每次处理的数据块更小，循环次数翻倍，从而实现 ping-pong 交替。

**Developer 视角**：

两种方式在功能上等价（总处理数据量相同），但粒度不同：
- **模板方式**（`tileNum * BUFFER_NUM` 次循环）：每次处理 tileLength 个元素，Double Buffer 自动轮转两次 tileNum
- **设计方式**（`tileNum` 次循环）：每次处理 `tileLength = blockLength / tileNum` 个元素（未除以 BUFFER_NUM）

对于当前 128 元素场景无差异（循环 1 次）。但开发者如果参照模板实现，可能会困惑于循环次数的差异。

**建议方案**：

选择其中一种方式并在伪代码中注释说明。如果按设计方式（不乘 BUFFER_NUM），则 InitBuffer 中的 buffer 大小应为 `blockLength / tileNum * sizeof(half)`，而非 `blockLength / tileNum / BUFFER_NUM * sizeof(half)`。当前设计伪代码中 `TILE_LENGTH = 128 = totalLength`，因此无实际影响。

---

## API 验证详细记录

### Abs API 验证

| 验证项 | 结果 |
|-------|------|
| API 文件 | `asc-devkit/docs/api/context/Abs.md` ✅ 存在 |
| 所有变体 | `Abs.md`（tensor 前 n 个，A2/A3 支持 half ✅）, `Abs-15.md`（Reg 级，仅 950PR/DT ❌ 不适用）, `abs-1.md`（标量 ❌ 不适用） |
| 函数签名 | `Abs(const LocalTensor<T>& dst, const LocalTensor<T>& src, const int32_t& count)` ✅ |
| 数据类型支持 | Atlas A2 支持 `half`、`float` ✅ |
| 对齐要求 | dst/src 起始地址需 32B 对齐；128 × 2B = 256B = 32B × 8 ✅ |
| TPosition 支持 | dst: VECIN/VECCALC/VECOUT；src: VECIN/VECCALC/VECOUT ✅ |

### DataCopyPad API 验证

| 验证项 | 结果 |
|-------|------|
| API 文件 | `asc-devkit/docs/api/context/DataCopyPad(ISASI).md` ✅ 存在 |
| CopyIn 签名 | `DataCopyPad(LocalTensor, GlobalTensor, DataCopyParams, DataCopyPadParams)` ✅ |
| CopyOut 签名 | `DataCopyPad(GlobalTensor, LocalTensor, DataCopyParams)` ✅ |
| DataCopyParams | `{blockCount(uint16_t), blockLen(uint16_t), srcStride(uint16_t), dstStride(uint16_t)}` ✅ |
| DataCopyPadParams | `{isPad(bool), leftPadding, rightPadding, paddingValue(uint64_t)}` ✅ |
| Atlas A2 支持 | GM→VECIN/VECOUT, VECIN/VECOUT→GM ✅ |

### API 选择合理性

| 数学操作 | 设计选择 | 验证结论 |
|---------|---------|---------|
| 逐元素 abs | `Abs(dst, src, count)` | ✅ 正确，最简单的 tensor 前 n 个数据计算接口 |
| GM→UB 搬运 | `DataCopyPad` + `DataCopyParams` | ✅ 正确，符合最佳实践 |
| UB→GM 搬运 | `DataCopyPad` + `DataCopyParams` | ✅ 正确，符合最佳实践 |

---

## 审查维度总结

| 序号 | 审查维度 | 结论 | 详情 |
|------|---------|------|------|
| 1 | API 可行性 | ✅ 通过 | Abs、DataCopyPad 签名和参数均正确，A2 平台支持 half |
| 2 | 内存规划合理性 | ✅ 通过 | 总 UB 1KB，远低于 192KB；Double Buffer 对单 tile 无收益但不影响功能 |
| 3 | 多核策略可行性 | 🟡 需讨论 | 伪代码未体现 GM 多核偏移和 tile 偏移（当前单核单 tile 不影响） |
| 4 | 伪代码可实现性 | 🟡 需讨论 | 缺少 GM 偏移、Tiling 结构体定义、循环计数与模板不一致 |
| 5 | 精度风险 | ✅ 通过 | FP16 abs 为位级操作（清除符号位），无精度损失 |

---

## 建议优先级

| 优先级 | 问题编号 | 建议 |
|--------|---------|------|
| P2（开发前建议修正） | #1, #2 | 补充伪代码中的 GM 偏移处理（SetGlobalBuffer + progress 偏移） |
| P3（开发时可处理） | #5 | 补充 AbsTilingData 结构体定义 |
| P4（可选优化） | #3, #4, #6 | 注释说明、类型对齐、循环计数统一 |

---

### Architect 回应

#### 问题 1：伪代码 CopyIn/CopyOut 缺少 GM 多核偏移处理
- **回应**：已修改
- **理由**：Developer 质疑合理。官方模板 `add.asc` 第 41-43 行明确使用 `SetGlobalBuffer((__gm__ float *)x + this->blockLength * AscendC::GetBlockIdx(), this->blockLength)` 实现多核偏移，第 63 行使用 `xGm[progress * this->tileLength]` 实现 tile 级偏移。原伪代码缺少此模式，不利于复用。
- **文档依据**：`asc-devkit/examples/01_simd_cpp_api/00_introduction/01_vector/basic_api_tque_add/add.asc` L41-43, L63, L81
- **DESIGN.md 变更**：§2.4 伪代码 Init 中增加 `SetGlobalBuffer + GetBlockIdx()` 偏移，CopyIn/CopyOut 中增加 `progress * tileLength` 偏移

#### 问题 2：伪代码 Process 循环未按模板使用 progress 偏移
- **回应**：已修改
- **理由**：与问题 1 联动。官方模板 `add.asc` 第 51-55 行传递 progress 参数，CopyIn/Compute/CopyOut 均接收 `int32_t progress` 用于计算 GM 偏移。统一修改为传递 progress 参数。
- **文档依据**：`asc-devkit/examples/01_simd_cpp_api/00_introduction/01_vector/basic_api_tque_add/add.asc` L50-83
- **DESIGN.md 变更**：§2.4 Process 循环改为传递 progress 索引，CopyIn/Compute/CopyOut 签名统一为 `void Xxx(int32_t progress)`

#### 问题 3：Double Buffer 在单 tile 场景下无实际收益
- **回应**：保留原设计
- **理由**：Developer 自身也认为"保留 Double Buffer 设计是合理的"。额外开销仅 256B（从 256B → 512B），远低于 192KB UB 限制。保留 Double Buffer 为未来大 shape 扩展提供流水并行能力。已在伪代码中添加注释说明当前场景无实际收益。
- **文档依据**：`asc-devkit/examples/01_simd_cpp_api/00_introduction/01_vector/basic_api_tque_add/add.asc` L25（`BUFFER_NUM = 2`）
- **DESIGN.md 变更**：伪代码 Init 中已添加 Double Buffer 收益说明注释

#### 问题 4：Abs count 参数存在 uint32_t → int32_t 隐式转换
- **回应**：已修改
- **理由**：Abs API 签名为 `Abs(const LocalTensor<T>& dst, const LocalTensor<T>& src, const int32_t& count)`（`asc-devkit/docs/api/context/Abs.md`），count 参数类型为 `const int32_t&`。伪代码应与 API 签名一致，避免隐式转换。
- **文档依据**：`asc-devkit/docs/api/context/Abs.md` 函数原型第 25 行
- **DESIGN.md 变更**：§2.4 伪代码中循环变量和 progress 参数统一为 `int32_t` 类型，与 Abs API 签名一致

#### 问题 5：缺少 Tiling 结构体定义的伪代码
- **回应**：已修改
- **理由**：Tiling 结构体是 Host 与 Kernel 的数据契约，必须在设计文档中明确定义。官方模板 `add.asc` 第 27-31 行定义了 `AddCustomTilingData { totalLength, tileNum }`。补充 `AbsTilingData` 结构体、Kernel 入口签名和 Host 侧计算逻辑。
- **文档依据**：`asc-devkit/examples/01_simd_cpp_api/00_introduction/01_vector/basic_api_tque_add/add.asc` L27-31, L97
- **DESIGN.md 变更**：§2.4 新增 Tiling 结构体定义（`AbsTilingData { totalLength, tileNum }`）、Kernel 入口函数签名、Host 侧 Tiling 计算逻辑说明

#### 问题 6：伪代码 Process 循环次数计算与官方模板不一致
- **回应**：已修改
- **理由**：官方模板 `add.asc` 第 50 行使用 `loopCount = tileNum * BUFFER_NUM`，第 40 行 `tileLength = blockLength / tileNum / BUFFER_NUM`。这是 Double Buffer 的标准用法：将每个 tile 再均分到 2 个 buffer，循环次数翻倍，实现 ping-pong 交替。原伪代码未除以 BUFFER_NUM，导致每次迭代处理的数据量偏大，无法正确利用 Double Buffer 的轮转机制。
- **文档依据**：`asc-devkit/examples/01_simd_cpp_api/00_introduction/01_vector/basic_api_tque_add/add.asc` L40, L50
- **DESIGN.md 变更**：§2.4 伪代码改为 `loopCount = tileNum * BUFFER_NUM`，`tileLength = blockLength / tileNum / BUFFER_NUM`。Buffer 大小相应调整（64 × 2B × 2 = 256B per queue，总计 512B）。§1.5、§2.1、§2.2、§2.3 同步更新数值

### 回应统计
- 接受 5 项（#1, #2, #4, #5, #6），保留 1 项（#3），部分修改 0 项
- DESIGN.md 已更新：§1.4 核心步骤描述、§1.5 Buffer 规划、§2.1 多核切分、§2.2 UB 切分、§2.3 分支场景、§2.4 完整伪代码重写（新增 Tiling 结构体、多核偏移、progress 参数、类型安全、循环计数统一）
