---
description: Scan CMake configuration issues for specified repository
---

执行 CMake 配置问题扫描，分析目标：$ARGUMENTS

如果没有指定仓库，默认扫描所有仓库。

支持的仓库类型：
- ops-math
- ops-nn
- ops-transformer
- ops-cv
- all（所有仓库）

可选参数：
- `--scan optype` - 仅扫描 OPTYPE 问题
- `--scan ut` - 仅扫描 UT 配置问题
- `--scan all` - 扫描所有问题类型（默认）

---

## 问题类型说明

扫描以下 9 种 CMake 配置问题：

| 问题类型 | 说明 | 示例 |
|---------|------|------|
| OPTYPE 与目录名不一致 | OPTYPE 参数值与算子目录名不匹配 | `OPTYPE moe_distribute_combine_v2`（应为 v3） |
| 函数不存在 | 使用未定义的函数 | ops-transformer 使用 `add_modules_llt_sources` |
| 变量不存在 | 使用不存在的变量 | `${OPTEST_NAME}` |
| 参数名错误 | 函数参数名与仓库定义不一致 | ops-math 使用 `HOSTNAME`（应为 `UT_NAME`） |
| if 语句语法错误 | 变量未用引号包裹导致空值语法错误 | `if(${target_dir} STREQUAL "")` |
| 目标名称冲突 | 多个算子共享相同的 CMake 目标名称 | v2/v3 版本目标重复 |
| 缺少源文件错误 | 测试模块未正确添加源文件 | `No SOURCES given to target` |
| 条件判断缺失 | 缺少 OP_HOST_UT 条件导致单独运行失败 | `if(TILING_UT OR OP_API_UT)` |
| 第三方依赖错误 | FetchContent 解压失败 | `include.zip` 解压失败 |

---

## 执行步骤

1. 调用扫描脚本生成 JSON 数据：
```bash
python .opencode/skills/cmake-scan/scripts/cmake_scan.py --scan all --repo $ARGUMENTS --workspace .
```

2. 脚本自动生成报告：
- JSON 数据文件：`reports/cmake_issues.json`
- Markdown 报告：`reports/cmake_issues_report.md`

---

## 报告格式要求

采用 Issue 友好格式，便于直接转换为 GitCode Issue 提交：

### 报告结构

```markdown
# CMake 配置问题 Issue 报告

## 一、问题统计汇总
- 各仓库问题文件数统计表
- 按问题类型统计表

## 二、问题详情（Issue格式）
> 每个问题可直接转换为 GitCode Issue

### Issue #1: [Bug-Report|缺陷反馈]: {repo} {问题类型}导致 CMake 配置异常
- 仓库: `{repo}`
- 问题类型: `{问题类型}`
- 问题文件列表
- 修复建议

## 三、修复建议汇总
- 按仓库分类的修复清单
```

### Issue 格式字段

| 字段 | 内容 |
|------|------|
| **标题** | `[Bug-Report|缺陷反馈]: {repo} {问题类型}导致 CMake 配置异常` |
| **问题类型** | OPTYPE不一致/函数不存在/变量不存在/参数名错误/if语句语法错误/目标冲突/缺少源文件/条件缺失/依赖错误 |
| **问题文件数** | 受影响的文件数量 |
| **问题描述** | 具体问题描述 |
| **修复建议** | 具体修复方案 |

---

## 完成后确认

- [ ] 已生成 `reports/cmake_issues.json`
- [ ] 已生成 `reports/cmake_issues_report.md`（Issue格式）
- [ ] 已输出统计摘要表格（仓库 + 问题类型）
- [ ] 已输出问题文件列表
- [ ] 每个问题都包含修复建议

---

## 正确写法参考

### OPTYPE 规范

```cmake
# 算子目录: moe_distribute_combine_v3
add_modules_sources_with_soc(
    OPTYPE moe_distribute_combine_v3    # ✅ 正确：与目录名一致
    ACLNNTYPE aclnn_inner)
```

### UT CMakeLists 规范（ops-transformer/ops-math）

```cmake
if(UT_TEST_ALL OR OP_HOST_UT)
    add_modules_ut_sources(UT_NAME ${OP_TILING_MODULE_NAME} MODE PRIVATE DIR ${CMAKE_CURRENT_SOURCE_DIR})
    add_modules_ut_sources(UT_NAME ${OP_INFERSHAPE_MODULE_NAME} MODE PRIVATE DIR ${CMAKE_CURRENT_SOURCE_DIR})
endif()
```

### if 语句规范

```cmake
# ✅ 正确：变量用引号包裹
if("${target_dir}" STREQUAL "")

# ❌ 错误：变量未用引号包裹，空值会导致语法错误
if(${target_dir} STREQUAL "")
```

---

## 示例用法

- `/cmake-scan` - 扫描所有仓库的所有 CMake 问题
- `/cmake-scan ops-nn` - 仅扫描 ops-nn 仓库
- `/cmake-scan ops-transformer --scan optype` - 仅扫描 OPTYPE 问题
- `/cmake-scan all --scan ut` - 扫描所有仓库的 UT 配置问题