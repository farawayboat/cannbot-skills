# UT 生成完整流程

> 本文件由 SKILL.md 引用，包含 Phase UT-0 至 UT-7 的详细操作指南。

**适用场景**：算子 tests/ut/ 目录下不存在 test_*.cpp 文件，需要从零创建 UT。

**目标**：从零创建 UT，覆盖率达到 80%+。

---

## 目录

- [Phase UT-0: 信息收集](#phase-ut-0-信息收集)
- [Phase UT-1: 加载仓库适配器](#phase-ut-1-加载仓库适配器)
- [Phase UT-2: 检测算子源码结构](#phase-ut-2-检测算子源码结构)
- [Phase UT-3: op_host UT 编写](#phase-ut-3-op_host-ut-编写p0-优先)
- [Phase UT-4: op_api UT 编写](#phase-ut-4-op_api-ut-编写p1-按需)
- [Phase UT-5: op_kernel UT 编写](#phase-ut-5-op_kernel-ut-编写p2-按需)
- [Phase UT-6: 覆盖率验证](#phase-ut-6-覆盖率验证)
- [Phase UT-7: 生成最终报告](#phase-ut-7-生成最终报告)

---

## Phase UT-0: 信息收集

**目标**：收集算子基本信息，确定输出路径

**具体操作**：

1. 确认算子仓类型（ops-math/ops-nn/ops-transformer/ops-cv）
2. 确认算子名称
3. 确认 SoC 版本
4. 确认支持的 dtype 和 format

**命令示例**：

```bash
# 检查算子目录结构
ls -la <repo>/<category>/<op>/

# 检查源码支持的dtype
grep -rn "DT_FLOAT\|DT_INT\|DT_FLOAT16" <repo>/<category>/<op>/op_host/

# 检查源码支持的format
grep -rn "FORMAT_ND\|FORMAT_NCHW\|FORMAT_NHWC" <repo>/<category>/<op>/op_host/
```

**输出交付件**：

| 信息项 | 值 |
|--------|---|
| 算子仓类型 | ops-math / ops-nn / ops-transformer / ops-cv |
| 算子名称 | 如：abs, add, softmax |
| SoC 版本列表 | 如：ascend910b, ascend910_93 |
| 支持的 dtype 列表 | 如：FLOAT16, FLOAT, INT32 |
| 支持的 format 列表 | 如：ND, NCHW, NHWC |

**校验检查清单**：

- [ ] 算子仓类型已确认
- [ ] 算子名称已确认
- [ ] SoC 版本已确认
- [ ] dtype 列表已确认
- [ ] format 列表已确认

---

## Phase UT-1: 加载仓库适配器

**目标**：加载对应仓库的适配器，了解目录结构和编译命令

**具体操作**：

1. 根据算子仓类型加载对应适配器文件
2. 确认 UT 目录结构模式
3. 确认编译命令模板

**适配器文件映射表**：

| 算子仓 | 适配器文件 |
|--------|-----------|
| ops-math | [ops-math.md](../repo-adapters/ops-math.md) |
| ops-nn | [ops-nn.md](../repo-adapters/ops-nn.md) |
| ops-transformer | [ops-transformer.md](../repo-adapters/ops-transformer.md) |
| ops-cv | [ops-cv.md](../repo-adapters/ops-cv.md) |

**输出交付件**：

- UT 目录结构模式
- 编译命令模板
- 支持的层级列表（op_host/op_api/op_kernel）

**校验检查清单**：

- [ ] 仓库适配器已加载
- [ ] UT 目录结构已确认
- [ ] 编译命令已确认

---

## Phase UT-2: 检测算子源码结构

**目标**：确认算子支持的层级，决定 UT 编写优先级

**具体操作**：

1. 检查 op_host/ 目录是否存在
2. 检查 op_api/ 目录是否存在
3. 检查 op_kernel/ 或 op_kernel_aicpu/ 目录是否存在

**命令示例**：

```bash
# 检查各层级目录
ls -la <repo>/<category>/<op>/op_host/ 2>/dev/null && echo "op_host: EXISTS" || echo "op_host: NOT FOUND"
ls -la <repo>/<category>/<op>/op_api/ 2>/dev/null && echo "op_api: EXISTS" || echo "op_api: NOT FOUND"
ls -la <repo>/<category>/<op>/op_kernel/ 2>/dev/null && echo "op_kernel: EXISTS" || echo "op_kernel: NOT FOUND"
ls -la <repo>/<category>/<op>/op_kernel_aicpu/ 2>/dev/null && echo "op_kernel_aicpu: EXISTS" || echo "op_kernel_aicpu: NOT FOUND"
```

**输出交付件**：

层级支持矩阵表：

| 层级名称 | 是否存在 | 优先级 | 是否需要创建 UT |
|----------|----------|--------|-----------------|
| op_host | 是/否 | P0 | 存在则必须创建 |
| op_api | 是/否 | P1 | 存在则按需创建 |
| op_kernel | 是/否 | P2 | 存在则按需创建 |
| op_kernel_aicpu | 是/否 | P2 | 与 op_kernel 互斥 |

**层级优先级说明**：

| 优先级 | 层级 | 创建条件 |
|--------|------|----------|
| P0 | op_host | 存在 op_host/ 目录则必须创建 |
| P1 | op_api | 存在 op_api/ 目录则按需创建 |
| P2 | op_kernel | 存在 op_kernel/ 或 op_kernel_aicpu/ 则按需创建 |

**层级互斥关系**：

| 关系 | 说明 |
|------|------|
| op_kernel ⟷ op_kernel_aicpu | 互斥，同一算子只存在一种 |

**校验检查清单**：

- [ ] op_host 支持情况已确认
- [ ] op_api 支持情况已确认
- [ ] op_kernel 支持情况已确认
- [ ] 层级优先级已确定

---

## Phase UT-3: op_host UT 编写（P0 优先）

**目标**：完成 op_host 层 Tiling 和 InferShape 测试

**前置条件**：
- Phase UT-0 ~ UT-2 已完成
- 算子存在 op_host/ 目录

> **详细指南**：[op-host-ut-generator.md](op-host-ut-generator.md)

### Step 3.1: 检测 CompileInfo 类型

不同算子的 CompileInfo 类型和命名空间不同，编写 Tiling 测试前必须先检测类型。

> **详细方法**：参见 [op-host-ut-generator.md](op-host-ut-generator.md) 的"前置：检测 CompileInfo 类型"章节，包含检测命令、类型对照表和使用示例。

**输出交付件**：

- CompileInfo 类型
- 命名空间
- 头文件路径

**校验检查清单**：

- [ ] CompileInfo 类型已检测
- [ ] 命名空间已确认
- [ ] 头文件已确认

### Step 3.2: 分析算子属性

**具体操作**：

1. 查看 op_host 源码中的 GetAttr 调用
2. 确认需要的 NodeAttrs

**命令示例**：

```bash
grep -rn "GetAttr\|GetAttrValue" <repo>/<category>/<op>/op_host/
```

**输出交付件**：

算子属性列表：

| 属性名 | 类型 | 默认值 | 是否必须 |
|--------|------|--------|----------|
| ... | ... | ... | 是/否 |

**校验检查清单**：

- [ ] 算子属性已分析
- [ ] 属性类型已确认

### Step 3.3: 编写 Tiling 测试

**具体操作**：

1. 创建 tests/ut/op_host/ 目录
2. 创建 CMakeLists.txt
3. 创建 test_<op>_tiling.cpp

**测试用例编写顺序**（TDD）：

1. **失败场景**（最先编写）
   - 不支持的 dtype
   - 空 tensor
   - 无效参数

2. **成功场景**（在失败场景之后）
   - 各 dtype 组合
   - 各 format 组合

**关键要点**：

- **必须配置 NodeAttrs**：查看源码中的 `GetAttr` 调用确定需要的属性
- **必须配置 NodeInputTd**：设置正确的 dtype 和 format
- 详细代码示例见 [op-host-ut-generator.md](op-host-ut-generator.md)

**输出交付件**：

- `tests/ut/op_host/CMakeLists.txt`
- `tests/ut/op_host/test_<op>_tiling.cpp`

**校验检查清单**：

- [ ] NodeAttrs 已配置
- [ ] NodeInputTd 已配置
- [ ] 失败场景用例已编写
- [ ] 成功场景用例已编写

### Step 3.4: 编写 InferShape 测试

**具体操作**：

1. 创建 test_<op>_infershape.cpp
2. 配置输入输出 shape
3. 配置属性（如有）

**关键要点**：

- 配置输入输出 shape
- 如有属性要求，必须配置 NodeAttrs
- 详细代码示例见 [op-host-ut-generator.md](op-host-ut-generator.md)

**输出交付件**：

- `tests/ut/op_host/test_<op>_infershape.cpp`

**校验检查清单**：

- [ ] NodeAttrs 已配置（如有属性）
- [ ] 输入 shape 已配置
- [ ] 输出 shape 预期已配置

### Step 3.5: 编译验证

**具体操作**：运行编译命令验证 UT 代码正确性

**命令示例**：

```bash
cd <repo> && bash build.sh -u --ophost --ops='<op_name>' --soc='<soc_version>'
```

**输出交付件**：

- 编译日志
- 编译结果（成功/失败）

**校验检查清单**：

- [ ] 编译通过
- [ ] 无警告错误

---

## Phase UT-4: op_api UT 编写（P1 按需）

**目标**：完成 op_api 层参数校验测试

**前置条件**：
- Phase UT-3 已完成或算子不存在 op_host
- 算子存在 op_api/ 目录

> **详细指南**：[op-api-ut-generator.md](op-api-ut-generator.md)

### Step 4.1: 确认接口支持

**具体操作**：检查是否存在 aclnn_<op>.h 头文件

**命令示例**：

```bash
find <repo> -name "aclnn_<op>*.h" 2>/dev/null
```

**输出交付件**：

- 接口支持状态

**校验检查清单**：

- [ ] 接口支持已确认

### Step 4.2: 编写测试用例

**具体操作**：

1. 创建 tests/ut/op_api/ 目录
2. 创建 CMakeLists.txt
3. 创建 test_aclnn_<op>.cpp

**测试用例编写顺序**（TDD）：

1. **异常用例**（最先编写）
   - nullptr 测试
   - 无效 dtype 测试
   - shape 不匹配测试
   - 超过 8 维测试

2. **正常用例**（在异常用例之后）
   - 所有支持的 dtype
   - 所有支持的 format

3. **边界用例**
   - 空 tensor
   - 0 维 tensor

**关键要点**：

- 使用 TensorDesc 和 OP_API_UT 宏构造测试
- 异常用例优先（nullptr、无效dtype、shape不匹配）
- 详细代码示例见 [op-api-ut-generator.md](op-api-ut-generator.md)

**输出交付件**：

- `tests/ut/op_api/CMakeLists.txt`
- `tests/ut/op_api/test_aclnn_<op>.cpp`

**校验检查清单**：

- [ ] nullptr 测试已编写
- [ ] 无效 dtype 测试已编写
- [ ] shape 不匹配测试已编写
- [ ] 正常用例已覆盖所有 dtype

### Step 4.3: 编译验证

**输出交付件**：

- 编译日志
- 编译结果

**校验检查清单**：

- [ ] 编译通过

---

## Phase UT-5: op_kernel UT 编写（P2 按需）

**目标**：完成 Kernel 层计算逻辑测试

**前置条件**：
- Phase UT-3 已完成
- 算子存在 op_kernel/ 或 op_kernel_aicpu/ 目录

> **详细指南**：[op-kernel-ut-generator.md](op-kernel-ut-generator.md)

### Step 5.1: 确认 Kernel 类型

**具体操作**：检查目录名称判断 Kernel 类型

| 目录 | Kernel 类型 | 测试框架 |
|------|------------|---------|
| op_kernel/ | AscendC Kernel | tikicpulib + ICPU_RUN_KF |
| op_kernel_aicpu/ | AICPU Kernel | NodeDefBuilder + RUN_KERNEL |

> **注意**：`op_kernel/` 和 `op_kernel_aicpu/` 是互斥的，同一算子只会存在其中一种。

**输出交付件**：

- Kernel 类型

**校验检查清单**：

- [ ] Kernel 类型已确认

### Step 5.2: 编写测试用例

**AscendC Kernel**：

1. 创建 tests/ut/op_kernel/ 目录
2. 编写 test_<op>.cpp
3. 配置 Tiling 参数（手动或自动获取）
4. 执行 Kernel 验证

**AscendC Kernel 关键要点**：

- 使用 tikicpulib + ICPU_RUN_KF 执行 Kernel
- Tiling 参数可手动设置或通过 ExecuteTiling 自动获取
- 详细代码示例见 [op-kernel-ut-generator.md](op-kernel-ut-generator.md)

**AICPU Kernel**：

1. 创建 tests/ut/op_kernel_aicpu/ 目录
2. 编写 test_<op>.cpp
3. 使用 NodeDefBuilder 构造输入
4. 验证计算结果

**AICPU Kernel 关键要点**：

- 使用 NodeDefBuilder + RUN_KERNEL 执行
- 详细代码示例见 [op-kernel-ut-generator.md](op-kernel-ut-generator.md)

**输出交付件**：

- `tests/ut/op_kernel/CMakeLists.txt` 或 `tests/ut/op_kernel_aicpu/CMakeLists.txt`
- `test_<op>.cpp`

**校验检查清单**：

- [ ] 测试用例已编写
- [ ] Tiling 参数已配置（AscendC）
- [ ] 计算结果验证已配置

### Step 5.3: 编译验证

**校验检查清单**：

- [ ] 编译通过

---

## Phase UT-6: 覆盖率验证

**目标**：验证 UT 覆盖率是否达标

**前置条件**：
- 所有层级 UT 已编写完成
- 编译通过

### Step 6.1: 获取覆盖率报告

**具体操作**：

1. 使用 --cov 参数编译
2. 生成覆盖率报告
3. 判断覆盖率类型（全局 vs 单算子）

**命令示例**：

```bash
cd <repo> && bash build.sh -u --ophost --ops='<op>' --soc='<soc>' --cov
```

**输出交付件**：

- 覆盖率报告文件

### Step 6.2: 提取单算子覆盖率（如需要）

**具体操作**：如果覆盖率是全局的，使用 lcov --extract 提取单算子覆盖率

**命令示例**：

```bash
lcov --extract coverage.info "*/<category>/<op>/*" -o <op>_cov.info
lcov --summary <op>_cov.info
```

**输出交付件**：

- 单算子覆盖率报告

> **详细说明**：[覆盖率提取指南](../coverage-enhancement/coverage-extraction-guide.md)

### Step 6.3: 验证覆盖率达标

**验证标准**：

| 指标 | 要求 | 说明 |
|------|------|------|
| 行覆盖率 | >= 80% | 必须 |
| 函数覆盖率 | >= 80% | 必须 |
| 分支覆盖率 | >= 80% | 推荐，非必须 |

**输出交付件**：

- 覆盖率达标状态

**校验检查清单**：

- [ ] 覆盖率类型已判断
- [ ] 单算子覆盖率已提取（如需要）
- [ ] 行覆盖率 >= 80%
- [ ] 函数覆盖率 >= 80%
- [ ] 覆盖率不达标时已跳转覆盖率增强流程

---

## Phase UT-7: 生成最终报告

**目标**：生成 UT 生成总结报告

**具体操作**：使用 ut-summary-template.md 模板生成报告

**输出交付件**：

UT 生成总结报告，包含：

| 项目 | 内容 |
|------|------|
| 生成的 UT 文件路径 | 各层级测试文件路径列表 |
| 各层支持情况 | op_host/op_api/op_kernel 支持状态 |
| 覆盖率结果 | 行覆盖率、函数覆盖率、分支覆盖率 |
| 遇到的问题 | 问题描述及解决方案 |

> **模板文件**：[ut-summary-template.md](ut-summary-template.md)

**校验检查清单**：

- [ ] UT 文件路径已记录
- [ ] 各层支持情况已记录
- [ ] 覆盖率结果已记录
- [ ] 问题及解决方案已记录

---

## 最终验证

- [ ] 编译通过
- [ ] 所有测试用例通过
- [ ] 覆盖率达标（行覆盖率 ≥ 80% 且 函数覆盖率 ≥ 80%）
- [ ] 最终报告生成完成