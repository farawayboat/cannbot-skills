# CANN 算子仓库扫描助手

本仓库提供 Ascend C 算子仓库的自动化扫描与分析能力，帮助检测文档质量、UT 缺失、链接有效性等问题。

## 目录结构

```
repository_scan/
├── ops-math/           # 数学运算算子仓库
├── ops-nn/             # 神经网络算子仓库
├── ops-transformer/    # Transformer 算子仓库
├── ops-cv/            # 计算机视觉算子仓库
├── reports/            # 扫描报告存放目录
│   ├── scan_reports/   # 文档质量扫描报告
│   └── ut_reports/     # UT 缺失扫描报告
└── .opencode/          # OpenCode 配置与技能
    ├── skills/         # 技能模块
│   ├── repo-docs-scan/           # 仓库文档扫描
│   ├── op-doc-completeness/      # 算子文档完备性
│   ├── cmake-scan/               # CMake 配置问题扫描
│   ├── ut-analysis-guide/        # UT 缺失分析
│   ├── ut-test-report/           # UT 测试执行与报告
│   ├── examples-analysis-guide/  # examples 缺失分析
│   ├── examples-test-report/     # examples 测试执行与报告
│   ├── gitcode-issue-creator/    # GitCode Issue 创建
│   ├── link-checker/             # 断链检查
│   └── skill-creator/            # Skill 创建指导
    └── commands/       # 快捷命令
```

## 快速使用

需要先拉取对应代码仓后再执行扫描，扫描报告会报错到reports/里，创建的issue会保存到issues/里，如果需要直接提交issue需要非guide权限，否则需要手动复制到web提交。

### 1. 仓库文档质量扫描

扫描算子仓库的文档正确性、易理解性、规范性：

```opencode
/repo-docs-scan ops-transformer
/repo-docs-scan ops-nn --scope normative    # 仅检查链接
/repo-docs-scan ops-math --skip-exec        # 快速扫描模式-静态检查，跳过命令执行验证
```

**扫描维度**：
- 资料正确性（21项）：环境部署、QUICKSTART、源码下载、算子调用（编译/运行）、算子开发（AI Core/AI CPU 全流程）、调试定位、性能调优、仿真工具、examples目录检查、项目目录结构、贡献指南、算子列表验证
- 资料易理解性（7项）：大纲脉络逻辑、Latest News、版本配套、章节完整性、算子开发附录、仿真工具说明、基本概念
- 资料规范性（3项）：安全声明、许可证、链接直达性

**输出报告**：`reports/scan_reports/{repo}_scan_report_{date}.md`

### 2. UT 缺失扫描

扫描算子仓库的 UT 测试覆盖情况：

```opencode
/ut-analysis-guide ops-nn
/ut-analysis-guide ops-transformer
```

**检测类型**：
- `_infershape` UT：shape 推导测试
- `_tiling` UT：tiling 参数测试
- `op_kernel` UT：kernel 实现测试
- `op_api` UT：aclnn 接口测试

**输出报告**：`reports/{repo}_ut_missing_report.md`

### 3. UT 测试执行与报告生成

执行全量 UT 测试（op_host/op_api/op_kernel），记录测试结果并生成报告：

```opencode
/ut-test-report ops-cv
/ut-test-report ops-nn
```

**测试类型**：
- `op_host_ut`：tiling 参数推导 + infershape shape 推导
- `op_api_ut`：aclnn 接口调用测试
- `op_kernel_ut`：AscendC kernel 实现（需 NPU）
- `aicpu_op_kernel_ut`：AICPU kernel 实现

**报告内容**：
- 问题汇总（阻塞/非阻塞、已解决/未解决）
- 问题详情记录（执行命令、问题描述、解决方案/修复建议）
- 测试统计结果（测试套件表格、总体统计）
- 被跳过/未执行的测试说明

**输出报告**：`reports/{repo}_ut_test_report_{date}.md`

### 4. 算子文档完备性扫描

扫描每个算子的 README.md 和 aclnn API 文档完备性：

```opencode
/op-doc-completeness ops-cv
/op-doc-completeness ops-nn
```

**检查内容**：
- README.md 是否缺失
- aclnn API 文档是否缺失（根据 ACLNNTYPE 判断）
- 不应存在的占位文档

**判断规则**：
| ACLNNTYPE | op_api/aclnn_xxx | 是否需要aclnn文档 |
|-----------|-----------------|------------------|
| `aclnn`/`aclnn_inner` | - | ✅ 需要 |
| `aclnn_exclude` | 有 | ✅ 需要 |
| `aclnn_exclude` | 无 | ❌ 无需 |

**输出报告**：`reports/{repo}_doc_completeness_report.md`

### 5. Examples 缺失扫描

扫描算子仓库的 examples 测试用例缺失情况：

```opencode
/examples-analysis-guide ops-math
/examples-analysis-guide ops-nn --smart    # 智能分析模式
```

**检查内容**：
- examples 目录是否存在
- 是否有调用接口（aclnn 或 op_graph proto）
- 是否有 kernel 实现

**判断规则**：
| 场景 | 是否需要 examples |
|-----|-----------------|
| 无调用接口 | ❌ 不需要 |
| 仅 aclnn 接口（无 kernel） | ❌ 不需要 |
| 有 kernel + 有调用接口 | ✅ 需要 |

**输出报告**：`reports/{repo}_examples_missing_report.md`

### 6. Examples 测试执行与报告生成

执行全量 examples 测试（test_aclnn_*.cpp/test_geir_*.cpp），记录测试结果并生成报告：

```opencode
/examples-test-report ops-cv                         # 全量测试（默认），自动判断 simulator
/examples-test-report ops-cv --mode eager            # 仅 eager 测试
/examples-test-report ops-cv --mode graph            # 仅 graph 测试
/examples-test-report ops-cv --simulator --soc=ascend950  # simulator 模式
/examples-test-report ops-nn --mode eager --simulator --soc=ascend910b
/examples-test-report ops-math skip-sim              # 跳过 simulator，只测支持当前 NPU
```

**参数说明**：
| 参数 | 说明 | 示例 |
|------|------|------|
| `repo` | 仓库名称（必填） | ops-cv, ops-math, ops-nn, ops-transformer |
| `--mode {type}` | 测试模式（默认 all） | eager, graph |
| `--simulator` | 使用 simulator 仿真 | 需配合 --soc |
| `--soc={version}` | 仿真芯片型号 | ascend950, ascend910b, ascend310p |
| `skip-sim` | 跳过 simulator 测试 | 只测支持当前 NPU 的算子 |

**测试模式**：
| 模式 | 测试范围 | simulator |
|------|---------|:---:|
| all（默认） | eager + graph | ✅ 自动判断 |
| eager | 仅 ACLNN | ✅ 支持 simulator |
| graph | 仅 GEIR | ❌ 不支持 simulator |

**模式行为**：
| 命令模式 | 当前 NPU 支持 | 不支持 | simulator |
|---------|:---:|:---:|:---:|
| 默认 | 直接测试 | 自动 simulator | ✅ 自动 |
| --simulator --soc=X | 强制 simulator | 跳过 | ✅ 强制 |
| skip-sim | 直接测试 | **跳过** | ❌ 禁用 |

**测试类型**：
- `eager`：ACLNN API 调用测试（test_aclnn_*.cpp）✅ 支持 simulator
- `graph`：GEIR 图引擎调用测试（test_geir_*.cpp）❌ **不支持 simulator**

**报告内容**：
- 测试执行状态（成功/失败/部分成功）
- 测试统计结果（总数/成功/失败/跳过）
- 问题详情记录（失败算子的详细信息）
- 分类统计表格

**输出报告**：`reports/examples-test-report/{repo}_examples_test_report_{date}.md`

> **注意**：执行前必须 source CANN 环境变量：`source ${ASCEND_HOME_PATH}/bin/setenv.bash`

### 7. CMake 配置问题扫描

扫描算子仓库的 CMake 配置问题：

```opencode
/cmake-scan ops-nn                     # 扫描指定仓库
/cmake-scan ops-transformer --scan optype  # 仅扫描 OPTYPE 问题
/cmake-scan all --scan ut              # 仅扫描 UT 配置问题
```

**检测问题类型**（9种）：
| 问题类型 | 说明 |
|---------|------|
| OPTYPE 与目录名不一致 | OPTYPE 参数值与算子目录名不匹配 |
| 函数不存在 | 使用未定义的函数（如 `add_modules_llt_sources`） |
| 变量不存在 | 使用不存在的变量（如 `${OPTEST_NAME}`） |
| 参数名错误 | 函数参数名与仓库定义不一致 |
| if 语句语法错误 | 变量未用引号包裹导致空值语法错误 |
| 目标名称冲突 | 多个算子共享相同的 CMake 目标名称 |
| 缺少源文件错误 | 测试模块未正确添加源文件 |
| 条件判断缺失 | 缺少 OP_HOST_UT 条件导致单独运行失败 |
| 第三方依赖错误 | FetchContent 解压失败 |

**输出报告**：`reports/cmake_issues_report.md`

## 技能模块

| 技能 | 触发场景 | 功能 |
|-----|---------|------|
| `repo-docs-scan` | 文档质量评估 | 扫描文档正确性、易理解性、规范性 |
| `op-doc-completeness` | 算子文档完备性 | 检查 README.md 和 aclnn API 文档是否缺失 |
| `cmake-scan` | CMake 配置问题检测 | 扫描 OPTYPE、UT 配置、目标冲突等 9 种问题 |
| `ut-analysis-guide` | UT 缺失分析 | 分析算子 UT 类型需求，识别缺失情况 |
| `ut-test-report` | UT 测试执行与报告 | 执行全量 UT 测试，生成标准化测试报告 |
| `examples-analysis-guide` | examples 缺失分析 | 分析算子 examples 需求 |
| `examples-test-report` | examples 测试执行与报告 | 执行全量 examples 测试，生成测试报告 |
| `gitcode-issue-creator` | Issue 创建 | 自动往 GitCode 仓库创建 Issue |
| `link-checker` | 断链检查 | 扫描修复 Markdown 断链 |
| `skill-creator` | Skill 创建指导 | 指导创建新 Skill，包含完整流程和模板 |

## 扫描报告示例

### 文档质量扫描报告

```markdown
# ops-transformer仓库扫描报告

## 扫描统计
| 类别 | 扫描项数 | 通过项数 | 问题项数 |
|------|---------|---------|---------|
| 资料正确性 | 16 | 12 | 4 |
| 资料易理解性 | 7 | 7 | 0 |
| 资料规范性 | 3 | 2 | 1 |

## 整体评分: 85/100
```

### UT 缺失扫描报告

```markdown
# UT 缺失分析报告

## 统计摘要
| UT 类型 | 有源文件 | 缺失 UT | 缺失比例 |
|---------|----------|---------|----------|
| infershape | 252 | 43 | 17.1% |
| tiling | 261 | 32 | 12.3% |
| kernel | 350 | 146 | 41.7% |
| api | 202 | 113 | 55.9% |
```

## 历史报告

查看 `reports/his/` 目录获取历史扫描记录：

- `scan_reports/his/` - 文档质量扫描历史
- `ut_reports/his/` - UT 缺失扫描历史

## 脚本直接调用

如需脚本化执行，可直接调用扫描脚本：

```bash
# UT 缺失扫描
python .opencode/skills/ut-analysis-guide/scripts/ut_missing_scan.py --repo ops-math

# 算子文档完备性扫描
python .opencode/skills/op-doc-completeness/scripts/op_doc_scan.py --repo ops-cv

# CMake 配置问题扫描
python .opencode/skills/cmake-scan/scripts/cmake_scan.py --scan all --repo ops-transformer

# 断链检查
python .opencode/skills/link-checker/scan_links.py ops-transformer
```

> **注意**：`repo-docs-scan` 和 `examples-analysis-guide` 暂无独立脚本，需通过 Skill 或 Command 调用。

## 支持的仓库

| 仓库名 | 说明 | 扫描命令 |
|-------|------|---------|
| ops-math | 数学运算算子 | `/repo-docs-scan ops-math` |
| ops-nn | 神经网络算子 | `/repo-docs-scan ops-nn` |
| ops-transformer | Transformer 算子 | `/repo-docs-scan ops-transformer` |
| ops-cv | 计算机视觉算子 | `/repo-docs-scan ops-cv` |

## 更新日志

- **2026-04-29**: 新增 `examples-test-report` 技能和 `/examples-test-report` 命令，支持全量 examples 测试执行与报告生成
- **2026-04-28**: 统一 Command 与 Skill 名称，命令改为 `/repo-docs-scan`、`/ut-analysis-guide`、`/op-doc-completeness`、`/examples-analysis-guide`
- **2026-04-23**: 新增 `cmake-scan` 技能和 `/cmake-scan` 命令，合并原有的 cmake-optype-scan 和 cmake-ut-scan，支持 9 种 CMake 配置问题检测
- **2026-04-20**: 新增 `op-doc-completeness` 技能和 `/op-doc-completeness`、`/examples-analysis-guide` 命令
- **2026-04-17**: 新增 `repo-docs-scan` 技能，支持文档质量扫描
- **2026-04-16**: 新增 `/ut-analysis-guide` 命令，简化 UT 缺失扫描调用
- **2026-04-09**: 完成首个 ops-transformer 文档质量扫描报告