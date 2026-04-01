# Ascend C Kernel 直调开发指南

> 本文档包含编码规范、代码审查检查清单、API 语义验证方法论和环境配置指南。

---

## 1. 编码规范

### 1.0 文件扩展名

⚠️ **Kernel 代码文件扩展名必须为 `.asc`**（不是 `.cpp`、`.cc`）。ASC 编译器只识别 `.asc` 后缀的文件，使用其他扩展名会导致编译链路异常。三角括号 `<<<>>>` Kernel 启动语法也仅在 `.asc` 文件中有效。

### 1.1 三条黄金法则

**1. 理解官方示例原理后实现**
- 代码结构：Kernel 函数定义 → KernelCall 函数 → main 函数
- **禁止使用前向声明**：Kernel 入口函数必须定义在调用之前
- 遵循官方命名规范：`{功能}_custom`（如 `reduce_custom`、`elementwise_custom`）
- 理解双缓冲、事件同步等优化原理后自行实现

**2. 硬件适配性法则**
- ❌ **禁止**：写死核数、UB大小、TILE_LENGTH 等硬件相关参数
- ✅ **必须**：动态获取硬件资源（AI Core 数量、UB 容量）
- ✅ **必须**：Tiling 切分大小基于实际 UB 容量计算

**3. 遇问题处理流程**
- 第一步：调用 `/ascendc-precision-debug` 进行问题定位
- 第二步：查阅本地文档和示例（Read、Grep、Glob）
- 第三步：定位问题后修复，禁止简化代码或推翻重写

### 1.2 命名规范

| 类型 | 规范 | 示例 |
|-----|------|------|
| 类名 | 大驼峰 | `Kernel{Operator}{Branch}` |
| 函数名 | 小驼峰 | `copyIn`, `compute` |
| 变量名 | 下划线 | `row_idx`, `block_length` |
| 常量 | 全大写 | `UB_SIZE`, `BLOCK_SIZE` |

### 1.3 代码结构

参考 `/ascendc-kernel-launch-template` 的 `add_kernel/add.asc`，标准结构包含：

```
1. Kernel 类定义（__aicore__ 成员函数：Init / Process / CopyIn / Compute / CopyOut）
2. 核函数入口（extern "C" __global__ __vector__ void xxx_custom(GM_ADDR x, GM_ADDR y, GM_ADDR tiling)）
3. Host 端 KernelCall 封装（ACL 内存管理 + <<<>>> 调用）
4. main 函数（ACL 初始化 + Tiling 计算 + KernelCall + ACL 清理）
```

> 实现时加载 `/ascendc-kernel-launch-template`，基于 add.asc 模板修改，不要从零编写。

### 1.4 API 黑名单

**禁止使用 DataCopy 进行 GM ↔ UB 数据搬运**

| API | 状态 | 原因 | 替代方案 |
|-----|------|------|---------|
| `DataCopy(GM, UB)` | ❌ **禁止** | 不支持非对齐数据，易导致隐蔽 bug | `DataCopyPad` |
| `DataCopy(UB, GM)` | ❌ **禁止** | 不支持非对齐数据，易导致隐蔽 bug | `DataCopyPad` |

```cpp
// ✅ 正确：统一使用 DataCopyPad
AscendC::DataCopyPad(xLocal, xGm, {rowsThisLoop, rLength, rLengthAlign, 0, 0});

// ❌ 错误：当数据长度不是 32 字节的倍数时会出错
AscendC::DataCopy(xLocal, xGm, dataLength);  // 危险！
```

### 1.5 禁止事项

- ❌ 不要在 kernel 中使用 `std::` 命名空间函数
- ❌ 不要使用动态内存分配（`new`/`malloc`）
- ❌ 不要使用递归调用
- ❌ 不要使用未初始化的变量
- ❌ 不要使用高阶封装 API（算子级封装）
- ❌ 不要写死硬件参数（核数、UB大小、TILE_LENGTH）

---

## 2. 代码审查检查清单

### 2.0 强制检查项（违反即不通过）

#### 2.0.1 Tiling 计算位置

- [ ] **Tiling 参数计算在 Host 侧完成**
  - ✅ 正确：在 `xxx_common.h` 中定义 `ComputeXxxTiling()` 函数，在 `xxx.asc` 的 `main()` 中调用
  - ❌ 错误：在 Kernel 的 `Init()` 或 `Process()` 中计算 Tiling 参数

#### 2.0.2 动态核数计算

- [ ] **根据算子类型选择正确的 API 获取设备核数**
- [ ] **根据数据量计算实际使用核数**
- [ ] **Tiling 参数包含核数信息**
- [ ] **aclrtGetDeviceInfo 在 aclrtSetDevice 后调用**

**核数获取 API 选择**：

| 算子类型 | 使用的 API | 说明 |
|---------|-----------|------|
| 纯向量计算（Add/Mul/Div/Reduce等） | `ACL_DEV_ATTR_VECTOR_CORE_NUM` | 使用 Vector Core 数量 |
| 矩阵计算（MatMul/Conv等） | `ACL_DEV_ATTR_CUBE_CORE_NUM` | 使用 Cube Core 数量 |
| 混合计算 | `ACL_DEV_ATTR_AICORE_CORE_NUM` | 使用 AI Core 数量 |

```cpp
// Host 侧（强制）
int64_t availableCoreNum = 8;
aclrtGetDeviceInfo(deviceId, ACL_DEV_ATTR_VECTOR_CORE_NUM, &availableCoreNum);
uint32_t usedNumBlocks = (totalRows < availableCoreNum) ? totalRows : (uint32_t)availableCoreNum;

// Kernel 侧（强制）
blockIdx = AscendC::GetBlockIdx();
if (blockIdx >= tiling.usedCoreNum) return;  // 越界检查
```

**常见错误**：
| 错误 | 正确做法 |
|-----|---------|
| `uint32_t numBlocks = 8;` | 动态获取：`aclrtGetDeviceInfo()` |
| 纯向量算子用 `ACL_DEV_ATTR_AICORE_CORE_NUM` | 使用 `ACL_DEV_ATTR_VECTOR_CORE_NUM` |
| 未检查 `blockIdx >= usedCoreNum` | 添加越界检查 |

#### 2.0.3 多核切分合理性

- [ ] **数据量足以支撑多核**
- [ ] **各核处理不同数据段**（无重复计算）
- [ ] **核数 = min(数据量, 可用核数)**
- [ ] **尾核数据量合理**

#### 2.0.4 数据搬运 API

- [ ] **GM↔UB 数据搬运使用 DataCopyPad**（违反即不通过）
- [ ] **不使用 GlobalTensor::SetValue/GetValue**（仅用于调试）

#### 2.0.5 CMakeLists.txt 配置

- [ ] **使用 `find_package(ASC REQUIRED)`**
- [ ] **project 包含 ASC 语言**：`project(... LANGUAGES ASC CXX)`
- [ ] **使用 `add_executable`**（而非自定义函数）
- [ ] **链接必需库**（tiling_api, register, platform, m, dl）
- [ ] **设置 NPU 架构**（`--npu-arch`）

验证命令：
```bash
python workflows/scripts/verify_cmake_config.py ops/{operator_name}/CMakeLists.txt
```

#### 2.0.6 Host 侧禁止计算型操作

- [ ] **Host 侧代码仅包含**：Tiling 参数计算、内存分配/释放、Kernel 启动（`<<<>>>`）、结果验证
- [ ] **Host 侧不存在数据变换操作**
  - ❌ Host 侧 Transpose（CPU 三重循环交换维度）
  - ❌ Host 侧 Reshape/Pad（CPU 循环重排数据）
  - ❌ Host 侧任何对输入/输出 tensor 的计算型循环
  - ✅ 所有数据变换在 Kernel 侧完成

**原因**：算子在实际部署时由框架调度，输入/输出在 Device 上，无法搬回 Host 做变换。

#### 2.0.7 流水线同步

- [ ] **DataCopy 后必须使用 EnQue/DeQue 同步**

#### 2.0.8 VECIN → VECOUT 数据流

- [ ] **最终计算结果写入 VECOUT buffer（outQueue），不能留在 VECIN buffer（inQueue）中**
  - ❌ 在 inQueue 的 xLocal 上原地计算完 → FreeTensor(xLocal) → AllocTensor(yLocal) → EnQue(yLocal)（yLocal 是空的）
  - ✅ 最后一步计算直接写入 yLocal，或 DataCopy(yLocal, xLocal) 后再 EnQue

### 2.1 API 使用正确性

- [ ] 已查阅官方 API 文档（`asc-devkit/docs/api/context/*.md`）
- [ ] 已搜索官方示例（`asc-devkit/examples/`）
- [ ] API 适用场景正确
- [ ] API 参数正确（类型、对齐要求、取值范围）
- [ ] 每个 API 调用都有参数注释（API名称、功能说明、参数说明）

### 2.2 代码一致性

- [ ] 所有分支代码风格一致
- [ ] 变量命名一致
- [ ] 文件路径与 design.md 一致
- [ ] 分支数量与设计一致

### 2.3 性能优化

- [ ] 使用了 Double Buffer（depth=2 的队列）
- [ ] Buffer 大小合理（不超过 UB 容量）
- [ ] 减少了不必要的数据拷贝
- [ ] 考虑了流水线优化（CopyIn-Compute-CopyOut）

### 2.4 内存安全

- [ ] 所有 `AllocTensor` 都有对应的 `FreeTensor`
- [ ] Queue 的 EnQue/DeQue 配对正确
- [ ] Buffer 大小计算正确（考虑对齐）
- [ ] GM 访问偏移计算正确
- [ ] UB 访问不越界

### 2.5 精度与数值稳定性

- [ ] 使用了稳定的数学公式
- [ ] 处理了数值溢出（exp、reduce 等）
- [ ] FP16 场景使用了混合精度（如需要）

### 2.6 错误处理

- [ ] 处理了空 tensor
- [ ] 处理了单元素 tensor
- [ ] 处理了非对齐场景
- [ ] 多核切分的尾核处理正确
- [ ] 无除零风险

### 审查通过标准

**必须满足**：
- ✅ 所有强制项（2.0 节）全部通过
- ✅ 总体勾选率 ≥ 90%
- ✅ 无明显的性能问题
- ✅ 无潜在的内存安全问题
- ✅ 自检发现的问题已当场修复（不得标记为"已知问题"跳过）

**Reviewer 提出修复建议时**，如涉及具体 API 调用，必须查阅 API 文档确认函数签名和语义，在建议中附上文档来源。禁止凭记忆推荐 API。

---

## 3. API 语义验证方法论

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
    ├─ API 适用场景对吗？
    ├─ 满足 API 限制吗？
    └─ 有更好的选择吗？
```

**验证公式**：`正确使用 = (数据布局 ∈ API 支持范围) AND (满足所有限制条件) AND (无更好选择)`

### 验证步骤

1. **查阅官方文档**：`asc-devkit/docs/api/context/{API_NAME}.md`
2. **确认数据布局**：内存排列、对齐状态、维度信息
3. **验证匹配性**：数据布局与 API 能力匹配、限制条件满足
4. **确认选择**：无更好的 API 选择
5. **记录结果**：在设计文档中记录验证过程

### 常见错误模式

| 场景 | ❌ 错误 API | ✅ 正确 API | 错误原因 |
|------|-----------|-----------|---------|
| Reduce（带 stride） | `ReduceMax(dst, src, tmp, count)` | `ReduceMax<T, Pattern::RA>(...)` | Level 2 只能处理连续数据 |
| GM ↔ UB 搬运 | `DataCopy(dst, src, size)` | `DataCopyPad(dst, src, padParams)` | DataCopy 无法处理非对齐 |
| GM 单元素访问 | `xGm.SetValue/GetValue(idx, val)` | `DataCopyPad` 批量搬运 | SetValue/GetValue 效率极低 |
| 标量广播 | `Duplicate + Sub` | `Adds(dst, src, -scalar, count)` | 性能低，浪费 buffer |

---

## 4. 环境配置指南

### 4.1 关键环境变量

**正确名称**：`ASCEND_HOME_PATH`（不是 ASCEND_HOME）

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

### 4.2 环境检查清单

```bash
# 1. 检查 CANN 安装位置
ls -la /home/developer/Ascend/cann
ls -la $HOME/Ascend/latest

# 2. 验证编译器
$ASCEND_HOME_PATH/aarch64-linux/ccec_compiler/bin/bisheng --version

# 3. 检查头文件
ls $ASCEND_HOME_PATH/include/kernel_operator.h

# 4. 检查库文件
ls $ASCEND_HOME_PATH/lib64/libregister.so
ls $ASCEND_HOME_PATH/lib64/libascendcl.so

# 5. 设置环境变量
export ASCEND_HOME_PATH=/home/developer/Ascend/cann
# 或
source $ASCEND_HOME_PATH/bin/set_env.sh
```

### 4.3 编译器说明

- **编译器名称**：`bisheng`（不是 tikcc、bangc）
- **位置**：`$ASCEND_HOME_PATH/aarch64-linux/ccec_compiler/bin/bisheng`
- CMake 通过 `find_package(ASC)` 自动发现编译器

### 4.4 构建流程

```bash
# 标准 cmake 流程
mkdir build && cd build
cmake ..
make
```

### 4.5 自动化环境验证

```bash
# 初始化项目
bash workflows/scripts/init_operator_project.sh {operator_name}

# 验证环境
bash workflows/scripts/verify_environment.sh {operator_name}

# 验证 CMake 配置
python workflows/scripts/verify_cmake_config.py ops/{operator_name}/CMakeLists.txt
```

---

## 参考资源

| 资源类型 | 路径 | 说明 |
|---------|------|------|
| API 文档 | `asc-devkit/docs/api/context/` | 约 1022 个 API 文档 |
| 高性能模板 | `asc-devkit/examples/00_introduction/01_add/basic_api_memory_allocator_add/` | 双缓冲+流水线 |
| 各类示例 | `asc-devkit/examples/00_introduction/` | 加法、减法、多输入等 |
| 调试示例 | `asc-devkit/examples/01_utilities/00_printf/printf.asc` | printf 调试方法 |
| 设计模板 | `workflows/templates/design-template.md` | 设计文档模板（Architect 用） |
| 工程模板 | `/ascendc-kernel-launch-template` skill | Kernel 直调工程模板（Developer 用） |
