# 任务：编写新框架，确保编译通过

## 任务概述

为算子 `${op_name}` 搭建 UT 框架，并编写第一条 UT 用例，确保框架可编译通过。

## 基础信息

| 参数 | 值 |
|------|-----|
| 中间文件存储路径 | `.opencode/cannbot_${op_name}/` |
| 算子名称 | ${op_name} |
| 目标架构 | ${arch_type} |
| SoC 版本 | ${soc_version} |
| 测试模块 | ${test_model} |
| 算子目录 | ${op_path} |
| 测试目录 | ${op_path}/tests/ut/${test_model} |

**架构与 SoC 对应关系**：

| 架构 | SoC 版本 |
|------|----------|
| arch20 | ascend310p |
| arch32 | ascend910b |
| arch35 | ascend950 |

## 工作流

### Step1 学习算子资料

**目标**：理解算子的输入输出定义、属性参数、tiling 逻辑。

**执行步骤**：

1. 阅读算子目录下的所有 md 文档（`docs/` 目录），了解算子功能和参数说明
2. 分析算子定义文件 `${op_path}/op_host/${op_name}_def.cpp`，提取：
   - 输入 Tensor 列表：名称、ParamType（REQUIRED/DYNAMIC/OPTIONAL）、DataType、Format
   - 输出 Tensor 列表：名称、ParamType、DataType、Format
   - 属性列表：名称、AttrType（REQUIRED/OPTIONAL）、类型（Int/Float/String/Bool）、默认值
3. 查看 tiling 实现文件，了解 tiling key 的计算逻辑

**输出物**：在中间文件目录下创建 `op_info.json`，记录算子的输入输出和属性定义。

### Step2 搭建编译框架

**目标**：确保测试代码可以被正确编译。

**执行步骤**：

1. 学习 UT 开发指南，了解测试框架的使用方式
2. 参考仓内同类型算子的 CMake 框架，创建测试目录下的 CMakeLists.txt
3. 编译验证 CMake 配置是否正确

### Step3 编写用例代码

**目标**：编写测试 cpp 文件，并完整地开发一条预期成功的用例。

**执行步骤**：

1. 根据 Step1 分析的算子定义，选择一条典型的成功场景
2. 完整地编写测试代码，包括：
   - 所有 REQUIRED 输入 Tensor 的 shape、dtype、format
   - 所有 REQUIRED 属性的值
   - 期望的输出 Tensor 和验证逻辑
3. 确保用例可以编译通过

### Step4 编译验证

**目标**：验证框架可编译通过，用例可正常运行。

**编译命令**：

查看 build.sh 帮助了解编译参数：
```bash
cd ${repo_path}
bash build.sh -h
```

根据 `${test_model}` 选择对应的编译参数进行编译和运行。

**验证检查项**：
- [ ] 编译通过，无语法错误
- [ ] 用例运行显示 PASS
- [ ] 如果用例 FAIL，检查参数构造是否正确

## 参考资料

**⚠️ 注意**：此模板中的相对路径在下发给子 Agent 时，主 Agent 需要将其替换为绝对路径。

**skill 资源路径**（下发时替换为绝对路径）：
- UT 开发指南：`{skill_base_path}/references/ut-guide/` 目录
- 覆盖率指南：`{skill_base_path}/references/coverage-guide/` 目录
- 示例代码模板：`{skill_base_path}/assets/csv-refactor/` 目录

**算子相关路径**（使用变量，下发时已确定）：
- 算子 README：`${op_path}/README.md`
- 算子 API 文档：`${op_path}/docs/` 目录

**仓库代码参考**（使用变量）：
- 仓内同类型算子 UT：`${repo_path}/` 下同类型算子的 `tests/ut/` 目录
- 测试框架公共代码：`${repo_path}/tests/ut/common/`

**编译相关**（使用变量）：
- build.sh 帮助：`bash ${repo_path}/build.sh -h`
- CMake 框架：`${repo_path}/tests/ut/CMakeLists.txt`
