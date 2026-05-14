# Ascend C Kernel 直调开发指南

> 本文档是编码规范、工程配置、代码审查和 API 验证的单一参考源（Single Source of Truth）。
> 本文档**算子无关**：算子族特定的方法论（如 FlashAttention 类、Convolution 类）请查阅对应族的 methodology 文档。

---

## 1. 编码规范

### 1.1 文件与命名

**文件扩展名**：Kernel 代码文件必须为 `.asc`（不是 `.cpp`、`.cc`）。ASC 编译器只识别 `.asc` 后缀，三角括号 `<<<>>>` Kernel 启动语法也仅在 `.asc` 文件中有效。

**命名规范**：

| 类型 | 规范 | 示例 |
|-----|------|------|
| 算子名 | `{功能}_custom` | `add_custom`、`sinh_custom` |
| 类名 | 大驼峰 | `Kernel{Operator}{Branch}` |
| 函数名 | 小驼峰 | `copyIn`、`compute` |
| 变量名 | 下划线 | `row_idx`、`block_length` |
| 常量 | 全大写 | `UB_SIZE`、`BLOCK_SIZE` |

### 1.2 代码结构

参考 `/ascendc-direct-invoke-template` 的 `add_kernel/add.asc`，标准结构包含：

**代码顺序**（严格遵循）：

```
1. #include "kernel_operator.h"
2. Kernel 类定义（__aicore__ 成员函数：Init / Process / CopyIn / Compute / CopyOut）
3. 核函数入口（extern "C" __global__ __vector__ 或 __global__ __aicore__）
4. Host 端 KernelCall 封装（ACL 内存管理 + <<<>>> 调用）
5. main 函数（ACL 初始化 + Tiling 计算 + KernelCall + ACL 清理）
```

> 实现时加载 `/ascendc-direct-invoke-template`，基于 add.asc 模板修改，不要从零编写。

**关键规范**：

| 规范 | 说明 |
|------|------|
| 入口属性 | 矩阵类/矩阵向量融合类：`__global__ __aicore__`；纯向量类：`__global__ __vector__` |
| 内存管理 | `TPipe` + `TQue<VECIN/VECOUT>` |
| 双缓冲 | `BUFFER_NUM = 2` |
| 前向声明 | **禁止**，Kernel 函数必须定义在调用之前 |
| 主循环结构 | 必须遵循对应算子族 methodology 中规定的主循环结构（如有），禁止自创结构 |

### 1.3 硬件适配

**核心要求**：所有硬件参数必须动态获取，**禁止写死**。

**核数获取 API**：

| 算子类型 | Host 侧 API | 说明 |
|---------|-------------|------|
| 纯向量计算（Add/Mul/Div/Reduce 等） | `ACL_DEV_ATTR_VECTOR_CORE_NUM` | Vector Core 数量 |
| 矩阵计算（MatMul/Conv 等） | `ACL_DEV_ATTR_CUBE_CORE_NUM` | Cube Core 数量 |
| 混合计算 | `ACL_DEV_ATTR_AICORE_CORE_NUM` | AI Core 数量 |

```cpp
// Host 侧（强制）
int64_t availableCoreNum = 8;
aclrtGetDeviceInfo(deviceId, ACL_DEV_ATTR_VECTOR_CORE_NUM, &availableCoreNum);
uint32_t usedNumBlocks = (totalRows < availableCoreNum) ? totalRows : (uint32_t)availableCoreNum;

// Kernel 侧（强制）
blockIdx = AscendC::GetBlockIdx();
if (blockIdx >= tiling.usedCoreNum) return;  // 越界检查
```

**多核切分要求**：
- 数据量足以支撑多核
- 各核处理不同数据段（无重复计算）
- 核数 = min(数据量, 可用核数)
- 尾核数据量合理

**禁止模式**（违反 = 审查不通过）：

| 禁止模式 | 说明 | 正确做法 |
|---------|------|---------|
| `blockDim = 8;` 或 `blockDim = 4;` | 写死核数 | `aclrtGetDeviceInfo()` 动态获取 |
| `blockIdx = 0;` 或 `blockIdx = 1;` | 写死核索引 | `AscendC::GetBlockIdx()` |
| `constexpr TILE = 4096;` 或 `#define TILE 1024` | 写死分块大小 | 根据 UB 容量动态计算 |
| 任何硬编码的 UB 大小 | 写死 UB 大小 | 动态获取 |
| 硬编码 L0A/L0B/L0C/L1 容量、AIC/AIV 核数、HBM 带宽 | 跨架构不可移植 | 通过 `PlatformAscendC::GetXxx()` 运行时查询 |
| 纯向量算子用 `ACL_DEV_ATTR_AICORE_CORE_NUM` | 核数类型错误 | 使用 `ACL_DEV_ATTR_VECTOR_CORE_NUM` |

> 所有硬件容量/核数常量必须在 Tiling 阶段查询并写入 `TilingData`，Kernel 侧从 Tiling 取值，禁止 Kernel 内部硬编码。

### 1.4 API 使用规则

**API 黑名单**（违反 = 审查不通过）：

| API | 状态 | 原因 | 替代方案 |
|-----|------|------|---------|
| `DataCopy(GM, UB)` | ❌ 禁止 | 不支持非对齐数据，易导致隐蔽 bug | `DataCopyPad` |
| `DataCopy(UB, GM)` | ❌ 禁止 | 不支持非对齐数据，易导致隐蔽 bug | `DataCopyPad` |
| `GlobalTensor::SetValue/GetValue` | ❌ 禁止（仅调试） | 效率极低 | `DataCopyPad` 批量搬运 |

```cpp
// ✅ 正确：统一使用 DataCopyPad
AscendC::DataCopyPad(xLocal, xGm, {rowsThisLoop, rLength, rLengthAlign, 0, 0});

// ❌ 错误：当数据长度不是 32 字节的倍数时会出错
AscendC::DataCopy(xLocal, xGm, dataLength);  // 危险！
```

**Host 侧禁止计算型操作**：

Host 侧代码仅包含：Tiling 参数计算、内存分配/释放、Kernel 启动（`<<<>>>`）、结果验证。

| 禁止 | 说明 |
|------|------|
| Host 侧 Transpose | CPU 三重循环交换维度 |
| Host 侧 Reshape/Pad | CPU 循环重排数据 |
| Host 侧任何对 tensor 的计算型循环 | 部署时输入/输出在 Device 上，无法搬回 Host |

**API 使用验证要求**：
- 使用任何 API 前，必须查阅 `asc-devkit/docs/api/context/{API_NAME}.md`
- 同一 API 可能存在多个变体（如 `XXX.md` / `XXX-25.md` / `XXX-91.md`），功能不同，必须用通配符列出全部变体后再确定使用哪个
- 禁止猜测 API 用法，必须查阅文档和示例
- 优先参考 `asc-devkit/docs/` 和 `asc-devkit/examples/` 中的官方资料

**Host 侧错误处理要求**（违反 = 审查不通过）：

Host 侧维度校验、shape 检查、aclrt 调用失败等错误处理，**禁止使用 `std::exit(1)` / `std::abort()`**。原因：算子打成 `.so` 集成到 PyTorch 后，`exit/abort` 会终止整个 Python 进程，无法被 `try/except` 捕获，破坏调试体验。

| 集成路径 | 错误返回方式 |
|---------|-------------|
| Standalone（直调 `int main()`） | 函数返回 `aclError`（如 `ACL_ERROR_INVALID_PARAM`），main 用 `if (...) return -1;` 退出 |
| PyTorch 集成（TORCH_LIBRARY） | 用 `TORCH_CHECK(cond, "msg");`，自动抛 `std::runtime_error` → Python 端 `RuntimeError` |

```cpp
// ❌ 错误：terminate process, PyTorch 进程被杀
if (D > 256) { std::cerr << "D too large"; std::exit(1); }

// ✅ 正确（standalone）
if (D > 256) { std::cerr << "D too large"; return ACL_ERROR_INVALID_PARAM; }

// ✅ 正确（PyTorch 集成）
TORCH_CHECK(D <= 256, "headDim D must be <= 256, got ", D);
```

### 1.5 内存与流水线

**流水线同步**（违反 = 审查不通过）：
- DataCopy 后必须使用 EnQue/DeQue 同步
- 跨核（AIC↔AIV）GM 可见性必须使用对应的跨核同步原语（如 `CrossCoreSetFlag/WaitFlag`），`PipeBarrier<PIPE_ALL>` 不跨核
- 同核内跨硬件单元的事件依赖必须使用对应 `HardEvent`（如 Mmad↔Fixpipe 之间），不可仅依赖 `PipeBarrier`

**VECIN → VECOUT 数据流**（违反 = 审查不通过）：
- 最终计算结果必须写入 VECOUT buffer（outQueue），不能留在 VECIN buffer（inQueue）中
- ❌ 在 inQueue 的 xLocal 上原地计算完 → FreeTensor(xLocal) → AllocTensor(yLocal) → EnQue(yLocal)（yLocal 是空的）
- ✅ 最后一步计算直接写入 yLocal，或 DataCopy(yLocal, xLocal) 后再 EnQue

**内存安全**：
- 所有 `AllocTensor` 都有对应的 `FreeTensor`
- Queue 的 EnQue/DeQue 配对正确
- Buffer 大小计算正确（考虑对齐）
- GM 访问偏移计算正确
- UB 访问不越界
- `Duplicate` 等批量填值 API 的起始地址和长度必须满足 32B 对齐

### 1.6 精度与数值稳定性

- 使用稳定的数学公式
- 处理数值溢出（exp、reduce 等）
- FP16/BF16 场景使用混合精度（如需要）
- 处理空 tensor、单元素 tensor
- 处理非对齐场景
- 多核切分的尾核处理正确
- 无除零风险

### 1.7 禁止事项

- ❌ 不要在 kernel 中使用 `std::` 命名空间函数
- ❌ 不要使用动态内存分配（`new`/`malloc`）
- ❌ 不要使用递归调用
- ❌ 不要使用未初始化的变量

---

## 2. 工程配置

### 2.1 CMakeLists.txt 配置

**强制要求**（违反 = 审查不通过）：

- 使用 `find_package(ASC REQUIRED)`
- project 包含 ASC 语言：`project(... LANGUAGES ASC CXX)`
- 使用 `add_executable`（而非自定义函数）
- 链接必需库（tiling_api, register, platform, m, dl）
- 设置 NPU 架构（`--npu-arch`）

**多 target 编译**（条件性功能场景）：
- 当算子需要支持多种条件性功能组合（如多种 dtype、可选特性 on/off）时，必须按"用户需求的所有 dtype/branch 组合"在 CMakeLists.txt 中定义独立 target，每个 target 通过编译宏区分
- 判断标准见 §1.5 与对应算子族 methodology：改动会引入/删除 TBuf 成员或改变 L1/L0C slot 数 → 必须按编译宏分离独立 target

验证命令：
```bash
python workflows/scripts/verify_cmake_config.py operators/{operator_name}/CMakeLists.txt
```

### 2.2 Tiling 计算位置

**强制要求**：Tiling 参数计算在 Host 侧完成。

- ✅ 正确：在 `xxx_common.h` 中定义 `ComputeXxxTiling()` 函数，在 `xxx.asc` 的 `main()` 中调用
- ❌ 错误：在 Kernel 的 `Init()` 或 `Process()` 中计算 Tiling 参数

### 2.3 环境配置

**关键环境变量**：

正确名称：`ASCEND_HOME_PATH`（不是 ASCEND_HOME）

```bash
# ✅ 正确
export ASCEND_HOME_PATH=/home/developer/Ascend/cann

# ❌ 错误
export ASCEND_HOME=/home/developer/Ascend/cann
```

**优先级顺序**：
1. `$ENV{ASCEND_HOME_PATH}` (环境变量)
2. `$ENV{HOME}/Ascend/cann` (默认路径)
3. `/usr/local/Ascend/cann` (备用默认)

**编译器**：`bisheng`，位于 `$ASCEND_HOME_PATH/aarch64-linux/ccec_compiler/bin/bisheng`，CMake 通过 `find_package(ASC)` 自动发现。

**构建流程**：
```bash
mkdir build && cd build
cmake ..
make
```

**自动化验证脚本**：
```bash
bash workflows/scripts/init_operator_project.sh {operator_name}
bash workflows/scripts/verify_environment.sh {operator_name}
python workflows/scripts/verify_cmake_config.py operators/{operator_name}/CMakeLists.txt
```

---

## 3. 代码审查检查清单

### 3.1 审查通过标准

**必须满足**：
- ✅ §1 编码规范中所有"违反 = 审查不通过"项全部通过
- ✅ §2 工程配置中所有强制要求全部通过
- ✅ 总体检查勾选率 ≥ 90%
- ✅ 无明显的性能问题
- ✅ 无潜在的内存安全问题
- ✅ 自检发现的问题已当场修复（不得标记为"已知问题"跳过）

**Reviewer 提出修复建议时**，如涉及具体 API 调用，必须查阅 API 文档确认函数签名和语义，在建议中附上文档来源。禁止凭记忆推荐 API。

### 3.2 检查项

- [ ] API 使用：已查阅官方文档，参数正确（类型、对齐、取值范围）
- [ ] API 注释：每个 API 调用都有参数注释（API 名称、功能说明、参数说明）
- [ ] 代码一致性：所有分支代码风格一致、变量命名一致、文件路径与 DESIGN.md 一致
- [ ] 性能优化：使用了 Double Buffer、Buffer 大小合理、减少不必要的数据拷贝、流水线优化
- [ ] 分支数量与设计一致
- [ ] 主循环结构符合对应算子族 methodology 的约束（如有）

---

## 4. API 语义验证方法论

### 核心原则

任何 API 调用前，必须回答 3 个问题：

```
问题 1：数据布局是什么？
    ├─ 内存如何排列？（连续 / 带 stride / 矩阵 / 多维）
    ├─ 是否对齐？（32 字节对齐 / 无对齐）
    └─ 输入输出格式？（标量 / 向量 / 矩阵）

问题 2：需要什么操作？
    ├─ 操作类型？（reduce / broadcast / elementwise / copy）
    ├─ 操作维度？
    └─ 特殊要求？（数值稳定 / 高精度）

问题 3：API 能实现吗？
    ├─ 查阅官方文档了吗？
    ├─ 列出全部变体（含 -25 / -91 等后缀）了吗？
    ├─ API 适用场景对吗？
    ├─ 满足 API 限制吗？
    └─ 有更好的选择吗？
```

**验证公式**：`正确使用 = (数据布局 ∈ API 支持范围) AND (满足所有限制条件) AND (无更好选择)`

### 验证步骤

1. **查阅官方文档**：`asc-devkit/docs/api/context/{API_NAME}.md`，并用通配符列出所有变体
2. **确认数据布局**：内存排列、对齐状态、维度信息
3. **验证匹配性**：数据布局与 API 能力匹配、限制条件满足
4. **确认选择**：无更好的 API 选择
5. **记录结果**：在设计文档中记录验证过程（API 名 + 文档相对路径 + 关键字段值）

### 常见错误模式

| 场景 | ❌ 错误 API | ✅ 正确 API | 错误原因 |
|------|-----------|-----------|---------|
| Reduce（带 stride） | `ReduceMax(dst, src, tmp, count)` | `ReduceMax<T, Pattern::RA>(...)` | Level 2 只能处理连续数据 |
| GM ↔ UB 搬运 | `DataCopy(dst, src, size)` | `DataCopyPad(dst, src, padParams)` | DataCopy 无法处理非对齐 |
| GM 单元素访问 | `xGm.SetValue/GetValue(idx, val)` | `DataCopyPad` 批量搬运 | SetValue/GetValue 效率极低 |
| 标量广播 | `Duplicate + Sub` | `Adds(dst, src, -scalar, count)` | 性能低，浪费 buffer |

---

## 5. 参考资源

| 资源类型 | 路径 | 说明 |
|---------|------|------|
| API 文档 | `asc-devkit/docs/api/context/` | 约 1022 个 API 文档 |
| 高性能模板 | `find "$ASC_DEVKIT_DIR"/examples/ -path "*/01_add/basic_api_memory_allocator_add"` | 双缓冲+流水线 |
| 各类示例 | `find "$ASC_DEVKIT_DIR"/examples/ -type d -name "00_introduction"` | 加法、减法、多输入等 |
| 调试示例 | `find "$ASC_DEVKIT_DIR"/examples/ -name "printf.asc"` | printf 调试方法 |
| 设计模板 | `workflows/templates/design-template.md` | 设计文档模板（Architect 用） |
| 工程模板 | `/ascendc-direct-invoke-template` skill | Kernel 直调工程模板（Developer 用） |
| 算子族方法论 | 见本文 §8 路径表 | 各算子族方法论，算子开发前必读对应族 |

---

## 6. 性能调优通用流程纪律

> 本节是**算子无关**的性能调优流程纪律。算子族特定的性能优化路线请查阅对应族的 methodology（路径表见 §8）。

### 6.1 全场景采集

- 任何一次性能改动（改 Tiling / 改 Buffer 布局 / 改流水深度 / 改 Buffer 规划）之后，**必须重跑 PLAN.md §测试用例 中的全部回归场景**
- 禁止"只测改动相关场景"——某些 Buffer 布局变更会静默影响其它场景
- 产出 `docs/perf/round_NNN/perf_diff.csv`，任一场景 Task Duration 回退 > 3% 视为 regression，必须修复

### 6.2 编译宏分离 vs 运行期分支

- **条件性功能**（dtype 分支、可选特性 on/off、布局变体）：当其改动会引入/删除 TBuf 成员或改变片上 buffer slot 数时，**必须**通过编译宏分离独立二进制 target
- **参数化 Tiling**（数值参数）：可运行期传入
- **判断标准**：改动会引入/删除 TBuf 成员或改变 L1/L0C/UB slot 数 → 必须编译宏分离
- 为什么：TBuf 成员存在性本身可能影响编译器 UB 布局，即使运行期跳过 InitBuffer 也不能避免布局漂移
- 按"用户需求的所有 dtype/branch 组合"在 CMakeLists.txt 中定义完整二进制集

### 6.3 多指标联合验收

- 单一性能指标（如 MTE2 ratio 提升）不能作为合入依据
- 必须多项联合验收：核心吞吐指标提升、Task Duration 提升、关键 WAIT cycle 不显著退化、Scalar pipe ratio 不显著退化
- 任一退化 → 回滚

### 6.4 Round 快照 + baseline 不漂移

- Phase 起点（第一次达标通过的版本）必须 **git tag**（如 `<op>-v1-baseline`）或落到 `docs/perf/round_000/` 作为永久基准
- 每轮 `perf_diff.csv` 的 baseline 列始终指 `round_000`，**不是**"上一轮"
- 每轮 `docs/perf/round_NNN/` 独立目录，含 `{perf.csv, perf_diff.csv, summary.txt, change.md}`
- 任一轮 regression → `git reset --hard <tag>` 能回到已知 PASS 状态

### 6.5 Prototype 可行性优先

- 任何**预期开发时间 > 30 分钟**的性能优化，必须先做 prototype 可行性验证
- Prototype ≤ 30 分钟：只改最核心的 3-5 行代码（可以是 hack 版本），上板跑 1 个场景看 Task Duration
- Task Duration 提升 > 5% → 进入全量实现；≤ 5% 或回退 → 放弃
- 反例：不要先实现完整流水交错 + 事件同步（数小时）再上板测是否有效

---

## 7. 报告量化字段模板

> 所有 Developer 状态报告、修复报告、性能报告必须含量化字段，禁止"已完成 / 基本通过"模糊措辞。

### 7.1 量化字段定义

| 字段 | 必填 | 含义 | 示例 |
|------|------|------|------|
| `max_diff` | ✅ | 本轮精度最大 abs error | `1.2e-3 (atol=2e-3, PASS)` |
| `Task Duration` | ✅（NPU 可用时） | 本轮上板耗时，含 baseline 对比 | `38.2 ms (baseline 42.1 ms, -9.3%)` |
| `pass/total` | ✅ | 测试用例通过数/总数 | `6/6` |
| `run_log_tail` | ✅ | 末 30 行运行日志片段 | `bash run.sh 2>&1 \| tail -30` 的输出 |
| `deviation_from_methodology` | ✅ | 偏离 methodology 模板的地方及理由 | "无" 或列出偏离项 |

### 7.2 状态报告模板（Developer 每轮提交必填）

```markdown
## 本轮状态报告

**量化字段**：
- max_diff: 1.2e-3 (atol=2e-3, PASS)
- Task Duration: 38.2 ms (baseline 42.1 ms, -9.3%)
- pass/total: 6/6

**run 日志末 30 行**：
```
[paste last 30 lines of `bash run.sh` output]
```

**偏离 methodology 的地方**：
- 无 / 或列出偏离项 + 理由
```

### 7.3 修复报告附加字段

每条声称「已修复」的问题，必须附：
- **问题编号**：对应 REVIEW.md 中的扣分项编号
- **修复内容**：改了哪个文件的第几行，改成了什么
- **run 日志证据**：修复后的运行日志片段（仅编译通过不算修复）
- **精度/性能对比**：修复前 max_diff / Task Duration vs 修复后

### 7.4 偏离 methodology 模板说明字段

如果实施偏离了对应算子族 methodology 模板，必须在报告中说明：

| 字段 | 说明 |
|------|------|
| 偏离位置 | 偏离的文件与函数 |
| 偏离原因 | 为什么不用 methodology 模板默认实现 |
| 等价验证 | max_diff / Task Duration vs 标准实现对比 |
| 是否计划回归 | 是 / 否 + 时间表 |

### 7.5 修复循环根因重评估

> 适用于所有算子。教训形态：修复循环 Round 1→2→3 都在打补丁（改一个字段 / 加一个 Event Flag / 调一个 stride），每轮都 FAIL，根因往往不是单点 bug 而是结构性错误（主循环结构、UB 布局、跨核同步范式等），需要重写而非补丁。

**Round 1**：按 REVIEW.md 指向的问题直接修复。**REVIEW 中明确建议的修复方案**（标注「建议方案」/「下一步建议」/「Recommendation」/「推荐」的）**必须作为首选尝试**，仅在首选方案当轮内附实验失败日志（编译失败 / 运行崩溃 / 精度回归）才能切换 Developer 自选方案。反模式：Reviewer 已给出明确建议方案，Developer 改去试别的"看起来更轻量"的补丁 → 浪费一轮。

**Round 2 行动前必须回答**：
- 这个问题是不是 Round 1 修复的"同一个"问题？如果是，说明在治标 → 升级到根因分析，不要直接动手打下一个补丁
- 报告首段必须写明："本次是治本 / 治标"，如选治标需说明为什么仍选治标

**Round 3 FAIL 后破例门禁**：
- (a) 是否该重写主结构而非继续打补丁？参考算子族对应 methodology（结构性错误无法靠补丁修复）；如是 → 允许破例
- (b) 是否有根因性的约束（算子族 methodology 的关键点）未被识别？如是 → 允许破例
- 如 (a) 或 (b) 为是：允许"破例重写"（不算新的修复循环轮次），但必须以"重写主循环 / 重写 UB 布局 / 重写 Service 类"为单独任务 commit
- 如 (a)(b) 均为否：正常 3 轮门禁生效，上报用户

---

## 8. 与算子族方法论的衔接

本文档（development-guide.md）只覆盖**算子无关**的通用规则。算子族特定的内容（如主循环结构约定、特定 API 的关键点、UB/L1 规划范式）在对应族的 methodology 文档：

| 算子族 | 入口 / methodology |
|--------|-----------------|
| FlashAttention 类（FA / GQA / MHA / MLA / FlashDecoding） | `/ascendc-tiling-design` → `references/flashattention/`：`patterns.md`（Tiling 设计 + 子族选型）→ `methodology.md`（K1-K36 约束 + §模板 0-7 + §5 反模式索引）→ `cube_matmul_pattern.md`（Cube wiring）→ `skeleton_guide.md`（工程骨架，沿用 `/ascendc-direct-invoke-template` 的 A/B 分支布局，FA 类无独立工程模板）|
| Reduction 类 | `/ascendc-tiling-design` → `references/reduction/` |
| Elementwise 类 | `/ascendc-tiling-design` → `references/elewise/` |
| Broadcast 类 | `/ascendc-tiling-design` → `references/broadcast/` |
| 其他 | 参见 `/ascendc-tiling-design` 入口路由表 |

Architect 在设计阶段必须加载对应族的 methodology；Developer 在开发前必须按对应族 methodology 的"开发起点"章节起步；Reviewer 在审查时必须对照对应族 methodology 的关键点逐项核对。

---

## 9. kernel 架构偏离管控（算子无关通用规则）

> 教训形态：Developer 遇到 kernel 运行时错误（查找失败、hang、输出全零）的早期调试困难，会倾向于把根因归到「kernel 架构类型不兼容」，并自行重写或拆分 kernel；事后复盘绝大多数根因其实是 ACL 初始化、跨核同步原语参数、API 版本差异，重写带来的结构性缺陷反而显著拖慢交付。

### 9.1 参考示例基线验证

对于 methodology 指定了具体 kernel 类型（如 `__mix__` / `__vector__` / `__cube__`）和编程模型（如 TPipe / 静态 Tensor）的算子族，**必须**先在 asc-devkit 中编译运行同 kernel 类型的参考示例，确认基础模式在当前 CANN 版本下可用。各族的推荐参考示例列在对应 methodology 的「开发起点」章节。

### 9.2 架构偏离的识别与处置

当 Developer 遇到 kernel 运行时错误时，**禁止**将根因归于 kernel 架构类型。常见误判链：kernel 查找失败 → 误判架构不兼容 → 换 kernel 类型 → 新架构引入更多问题。

**架构变更的唯二合理理由**：
1. API 文档明确声明该 API 不支持当前 kernel 类型
2. 在当前 CANN 版本下，同 kernel 类型的**所有**参考示例均编译/运行失败

**变更流程**：Developer 在报告中声明阻塞证据 → CANNBot 验证 → 退回 Step 2 Architect 评估替代架构。Developer 不得自行实施架构变更。

各算子族的常见误判症状与正确诊断表、已验证架构模板等专属内容，见对应族 methodology。

### 9.3 dtype 相关编译错误反模式速查

**典型误判链**：Cube/Vector API 的 dtype 模板参数编译错 → 错误归因为 "builtin 不支持该 dtype" / "DAV-XXXX 芯片不兼容" → 试图换 kernel 类型或换芯片 target → 浪费迭代轮次。

**真根因**：99% 的 dtype 相关编译错误是**模板参数 / 函数签名同型约束未满足**，与芯片架构、builtin 实现无关。优先按下表排查：

| 症状 | 优先排查 | 反模式 |
|------|---------|--------|
| Mmad 编译失败（bf16/int8 路径） | `Mmad.md` 表 4 dtype 矩阵：fm 与 filter 必须**同 dtype**（同列），dst 由 fm 决定 | 归因为 "builtin 拒绝 bf16 ptr" |
| Cast 编译失败或运行精度异常 | `Cast.md` 平台支持矩阵：A2/A3 不支持 half↔bf16 直转，需经 float 中转 | 归因为 "硬件不支持转换" |
| SoftmaxFlashV2 编译失败（dtype mismatch） | `SoftmaxFlashV2.md` 重载列表（共 6 个）：选 dtype mismatch + sharedTmpBuffer 重载 | 在错误重载上调参数 |

**诊断纪律**：
1. 编译错信息含 `template parameter deduction failed` / `no matching function` / `invalid operand types` → 先查 API 文档 dtype 矩阵，不要先怀疑 builtin
2. 改 typedef（`P_T` / `KV_T` / `OUT_T`）前先用 grep 找到该 typedef 的所有使用点，确保 API 调用链上的 dtype 模板参数与 typedef 一致传播
3. 错误归因为 "架构不兼容" 之前，必须先在 `asc-devkit/docs/api/context/` 查到该 API + 该 dtype 组合**明确不支持**的文档证据，否则继续按 9.2 流程
