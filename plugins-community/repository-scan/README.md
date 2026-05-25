# CANN 算子仓库扫描助手

本仓库提供 Ascend C 算子仓库的自动化扫描与分析能力，帮助检测文档质量、UT 缺失、链接有效性等问题。

## 目录结构

```
repository_scan/
├── reports/            # 扫描报告存放目录（按日期+仓库层级）
│   └── 20260514/       # 日期目录
│       └── ops-math/   # ops-math 仓库当日扫描报告
└── .opencode/          # OpenCode 配置与技能
    ├── skills/         # 技能模块
    │   # 扫描类
    │   ├── scan-repo-docs/           # 仓库文档扫描
    │   ├── scan-op-doc-completeness/ # 算子文档完备性
    │   ├── scan-cmake/               # CMake 配置扫描
    │   ├── scan-op-list/             # 算子列表一致性
    │   ├── scan-op-api-list/         # 接口列表一致性
    │   # 分析类
    │   ├── scan-ut-analysis/         # UT 缺失分析
    │   ├── scan-examples-analysis/   # Examples 缺失分析
    │   # 测试执行类
    │   ├── scan-ut-test/             # UT 测试执行
    │   ├── scan-examples-test/       # Examples 测试执行
    │   # 工具类
    │   ├── tool-reports-to-issue/    # 报告→Issue
    │   ├── fixer-broken-link/        # 断链修复
    │   └── tool-link-checker/        # 断链检查
    └── commands/       # 快捷命令
```

## 快速使用

需要先拉取对应代码仓后再执行扫描，扫描报告会按日期+仓库层级存放到 `reports/{YYYYMMDD}/{repo}/` 目录中，Issue 文件存放在 `reports/{date}/{repo}/issues/` 目录中，如果需要直接提交 Issue 需要 guide 权限，否则需要手动复制到 web 提交。

### 1. 仓库文档质量扫描

扫描算子仓库的文档正确性、易理解性、规范性：

```opencode
/scan-repo-docs ops-math
/scan-repo-docs ops-math --scope normative    # 仅检查链接
/scan-repo-docs ops-math --skip-exec          # 快速扫描模式-静态检查，跳过命令执行验证
```

**扫描维度**：
- 资料正确性（21项）：环境部署、QUICKSTART、源码下载、算子调用（编译/运行）、算子开发（AI Core/AI CPU 全流程）、调试定位、性能调优、仿真工具、examples目录检查、项目目录结构、贡献指南、算子列表验证
- 资料易理解性（7项）：大纲脉络逻辑、Latest News、版本配套、章节完整性、算子开发附录、仿真工具说明、基本概念
- 资料规范性（3项）：安全声明、许可证、链接直达性

**输出报告**：`reports/{date}/{repo}/scan-repo-docs_report_{time}.md`

### 2. UT 缺失扫描

扫描算子仓库的 UT 测试覆盖情况：

```opencode
/scan-ut-analysis ops-math
```

**检测类型**：
- `_infershape` UT：shape 推导测试（**需要有 IR 原型文件 `op_graph/*_proto.h` 才需要**）
- `_tiling` UT：tiling 参数测试
- `op_kernel` UT：kernel 实现测试
- `op_api` UT：aclnn 接口测试

> **重要说明**：infershape 用于 graph 模式的 shape 推导，只有存在 IR 原型文件（`op_graph/*_proto.h`）时才需要 UT。没有 IR 原型的算子即使有 infershape 实现也暂时不需要 UT。

**输出报告**：`reports/{date}/{repo}/scan-ut-analysis_report_{time}.md`

### 3. UT 测试执行与报告生成

执行全量 UT 测试（op_host/op_api/op_kernel），记录测试结果并生成报告：

```opencode
/scan-ut-test ops-math                         # 交互式测试（默认询问执行方式）
/scan-ut-test ops-math --scope sample          # 抽样测试（快速验证环境）
/scan-ut-test ops-math --ut_type cpu_only      # 仅 CPU UT（无需 NPU）
/scan-ut-test ops-math --ut_type op_host       # 仅执行 op_host_ut
/scan-ut-test ops-math --skip_prompt --ut_type full  # Agent 自动触发全量测试
```

**参数说明**：
| 参数 | 说明 |
|------|------|
| `repo` | 仓库名称（必填） |
| `--scope sample` | 抽样执行（默认全量执行） |
| `--ut_type {type}` | UT 类型：full, op_host, op_api, op_kernel, aicpu_kernel, cpu_only |
| `--skip_prompt` | 跳过用户询问（agent 触发时使用） |

> **重要**：默认行为是**询问用户执行方式**。使用 `--skip_prompt` 可跳过询问直接执行。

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

**输出报告**：`reports/{date}/{repo}/scan-ut-test_report_{time}.md`

### 4. 算子文档完备性扫描

扫描每个算子的 README.md 和 aclnn API 文档完备性：

```opencode
/scan-op-doc-completeness ops-math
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

**输出报告**：`reports/{date}/{repo}/scan-op-doc-completeness_report_{time}.md`

### 5. Examples 缺失扫描

扫描算子仓库的 examples 测试用例缺失情况：

```opencode
/scan-examples-analysis ops-math
/scan-examples-analysis ops-math --smart    # 智能分析模式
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

**输出报告**：`reports/{date}/{repo}/scan-examples-analysis_report_{time}.md`

### 6. Examples 测试执行与报告生成

执行全量 examples 测试（test_aclnn_*.cpp/test_geir_*.cpp），记录测试结果并生成报告：

```opencode
/scan-examples-test ops-math                         # 全量测试（默认）
/scan-examples-test ops-math --scope sample          # 抽样测试（快速验证环境）
/scan-examples-test ops-math --mode eager            # 仅 eager 测试
/scan-examples-test ops-math --mode graph            # 仅 graph 测试
/scan-examples-test ops-math --simulator --soc=ascend950  # simulator 模式
/scan-examples-test ops-math skip-sim                # 跳过 simulator，只测支持当前 NPU
```

**参数说明**：
| 参数 | 说明 | 示例 |
|------|------|------|
| `repo` | 仓库名称（必填） | ops-math |
| `--scope {scope}` | **执行范围**（默认 full） | full, sample |
| `--mode {type}` | 测试模式（默认 all） | eager, graph |
| `--simulator` | 使用 simulator 仿真 | 需配合 --soc |
| `--soc={version}` | 仿真芯片型号 | ascend950, ascend910b, ascend310p |
| `skip-sim` | 跳过 simulator 测试 | 只测支持当前 NPU 的算子 |

> **重要**：默认行为是**全量执行**。如果遇到不确定情况（如大量算子无法在当前 NPU 运行），会询问用户确认执行范围。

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

**输出报告**：`reports/{date}/{repo}/scan-examples-test_report_{time}.md`

> **注意**：执行前必须 source CANN 环境变量：`source ${ASCEND_HOME_PATH}/bin/setenv.bash`

### 7. CMake 配置问题扫描

扫描算子仓库的 CMake 配置问题：

```opencode
/scan-cmake ops-math                     # 扫描指定仓库
/scan-cmake ops-math --scan optype       # 仅扫描 OPTYPE 问题
/scan-cmake all --scan ut                # 仅扫描 UT 配置问题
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

**输出报告**：`reports/{date}/{repo}/scan-cmake_report_{time}.md`

### 8. 算子列表一致性扫描

扫描 docs/zh/op_list.md 文档，验证算子目录、分类、实现状态标记、硬件单元与实际实现的一致性：

```opencode
/scan-op-list ops-math
```

**检查内容**：
| 检查项 | 说明 |
|-------|------|
| 算子目录存在性 | op_list表格中的算子目录是否实际存在 |
| 算子分类正确性 | 分类列是否与实际父目录一致 |
| 实现状态标记一致性 | op_kernel/op_host/op_api/op_graph 的√×标记是否与实际文件一致 |
| 硬件单元一致性 | AI Core/AI CPU 说明是否与实际实现一致 |

**输出报告**：`reports/{date}/{repo}/scan-op-list_report_{time}.md`

### 9. 算子接口列表一致性扫描

扫描 docs/zh/op_api_list.md 文档，验证 aclnn 接口名、说明、确定性说明与实际实现的一致性：

```opencode
/scan-op-api-list ops-math
```

**检查内容**：
| 检查项 | 说明 |
|-------|------|
| 接口名一致性 | aclnn 接口名是否与实际接口对应 |
| 接口链接跳转 | 链接是否能正常跳转到 aclnn API 文档 |
| 接口说明一致性 | 说明列是否与 aclnn 文档功能说明一致 |
| 确定性说明一致性 | 确定性说明是否与 aclnn 文档约束说明一致 |

**输出报告**：`reports/{date}/{repo}/scan-op-api-list_report_{time}.md`

### 10. 断链修复

扫描 Markdown 文件中的断链，自动修复并创建 PR：

**触发方式**：
- Skill 触发：说明"修复断链"、"扫描链接有效性"
- 脚本调用：直接执行 `fixer-broken-link` skill 的脚本

```bash
# 仅扫描报告
python .opencode/skills/fixer-broken-link/scripts/scan_links.py --repo ops-math

# 扫描并修复
python .opencode/skills/fixer-broken-link/scripts/scan_links.py --repo ops-math --fix

# 修复并创建 PR
python .opencode/skills/fixer-broken-link/scripts/scan_links.py --repo ops-math --fix --create-pr

# 模拟修复（dry-run）
python .opencode/skills/fixer-broken-link/scripts/scan_links.py --repo ops-math --fix --dry-run
```

**断链类型与修复策略**：
| 断链类型 | 可自动修复 | 修复策略 |
|---------|:---:|---------|
| 路径错误 | ✅ | 修正路径 |
| 链接换行 | ✅ | 合并单行 |
| 文件不存在 | ❌ | 删除链接，标注待补充 |
| 外部链接失效 | ❌ | 跳过 |

**输出报告**：`reports/broken-link-fixer/{repo}_broken_link_report_{time}.md`

## 技能模块

### 扫描类

| 技能 | 触发场景 | 功能 |
|-----|---------|------|
| `scan-repo-docs` | 文档质量评估 | 扫描文档正确性、易理解性、规范性 |
| `scan-op-doc-completeness` | 算子文档完备性 | 检查 README.md 和 aclnn API 文档是否缺失 |
| `scan-cmake` | CMake 配置问题检测 | 扫描 OPTYPE、UT 配置、目标冲突等 9 种问题 |
| `scan-op-list` | 算子列表一致性验证 | 验证 op_list.md 表格与实际算子实现一致性 |
| `scan-op-api-list` | 接口列表一致性验证 | 验证 op_api_list.md 表格与实际 aclnn 接口一致性 |

### 分析类

| 技能 | 触发场景 | 功能 |
|-----|---------|------|
| `scan-ut-analysis` | UT 缺失分析 | 分析算子 UT 类型需求，识别缺失情况 |
| `scan-examples-analysis` | examples 缺失分析 | 分析算子 examples 测试用例需求 |

### 测试执行类

| 技能 | 触发场景 | 功能 |
|-----|---------|------|
| `scan-ut-test` | UT 测试执行与报告 | 执行全量 UT 测试，生成标准化测试报告 |
| `scan-examples-test` | examples 测试执行与报告 | 执行全量 examples 测试，生成测试报告 |

### 工具类

| 技能 | 触发场景 | 功能 |
|-----|---------|------|
| `tool-reports-to-issue` | 报告→Issue | 根据扫描报告批量创建 GitCode Issue |
| `fixer-broken-link` | 断链修复 | 扫描 Markdown 断链并自动修复 |
| `tool-link-checker` | 断链检查 | 检测 Markdown 文件链接有效性 |

> **基础设施**：所有技能引用 `gitcode-toolkit`（infra）提供的 GitCode API、Token 配置、环境预检等通用能力。

## 扫描报告示例

### 文档质量扫描报告

```markdown
# ops-math 仓库扫描报告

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

查看 `reports/` 目录下的日期子目录获取历史扫描记录：

- `reports/20260512/` - 2026年5月12日的扫描记录
- 每个日期目录下包含各仓库的扫描报告

## 脚本直接调用

如需脚本化执行，可直接调用扫描脚本：

```bash
# UT 缺失扫描
python .opencode/skills/scan-ut-analysis/scripts/ut_missing_scan.py --repo ops-math

# 算子文档完备性扫描
python .opencode/skills/scan-op-doc-completeness/scripts/op_doc_scan.py --repo ops-math

# CMake 配置问题扫描
python .opencode/skills/scan-cmake/scripts/cmake_scan.py --scan all --repo ops-math

# 断链检查
python .opencode/skills/tool-link-checker/scan_links.py ops-math
```

> **注意**：`scan-repo-docs` 和 `scan-examples-analysis` 暂无独立脚本，需通过 Skill 或 Command 调用。

## 支持的仓库

本项目支持**任意 ops-* 格式的仓库**，通过动态发现机制自动识别。

**识别规则**：
- 仓库名匹配模式：`ops-*`
- 仓库特征验证：至少包含 CMakeLists.txt、docs、op_host、op_kernel 等特征

**常见仓库示例**：
| 仓库名 | 说明 | 扫描命令 |
|-------|------|---------|
| ops-math | 数学运算算子 | `/scan-repo-docs ops-math` |
| ops-nn | 神经网络算子 | `/scan-repo-docs ops-nn` |
| ops-transformer | Transformer 算子 | `/scan-repo-docs ops-transformer` |
| ops-cv | 计算机视觉算子 | `/scan-repo-docs ops-cv` |

> **动态发现**：新增仓库无需修改代码，系统自动识别。URL 模板可通过 `.opencode/config/repo_config.yaml` 配置。

## 更新日志

- **2026-05-14**: CANN 算子仓库扫描助手首次上线，提供文档质量、UT 缺失、Examples、CMake 配置等 9 种扫描能力，支持仓库路径自动检测（任意嵌套目录向上遍历查找 ops-* 仓库）

---

## 免责声明

> ⚠️ **本项目由 AI 辅助生成**

本项目部分代码由 AI 辅助生成，包括但不限于：
- 扫描脚本逻辑
- Agent/Skill 配置文件
- 文档内容

**使用前请注意**：
- 本项目代码需自行验证正确性和安全性
- AI 生成的扫描结果仅供参考，重要结论需人工复核
- 作者不对 AI 生成代码的质量、准确性或由此产生的任何问题承担责任

本项目遵循 ops-math 仓库的 [CANN Open Software License Agreement V2.0](../LICENSE)。