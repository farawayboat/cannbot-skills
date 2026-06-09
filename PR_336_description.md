# PR #336: feat(ST): 新增 npu-arch / ascendc-registry-invoke-template 两个 Skill 的 ST 评测用例（20 Cases）

## 描述

本次 PR 为 npu-arch 和 ascendc-registry-invoke-template 两个 Skill 补齐全量 ST 评测用例，覆盖架构知识、工程模板等核心能力域。同时尝试为 ascendc-whitebox-design 新增 Case 11，但因与 Case 1 重叠较大最终删除。

### 新特性 New Features

#### 1. npu-arch Skill ST 评测用例（10 Cases）
新增 `tests/system/cases/npu-arch_evals.md`，覆盖 NPU 架构知识查询的核心能力：
- **架构基础**：代际概述与核心概念（NpuArch/SocVersion/__NPU_ARCH__/archXX）、产品映射表查询
- **硬件参数**：PlatformAscendC API 获取方式、DAV_3510 vs DAV_2201 关键差异（Buffer/指令集/微架构/数据通路）
- **编程模型**：SIMT vs SIMD 架构差异、数据格式扩展与 SIMD-Regbase（FP8/MXFP8/MXFP4/HiF8）
- **算力推导**：Cube BF16/FP8/Vector TFLOPS 计算公式与推导过程
- **边界测试**：正向看护（多 skill 环境下正确触发）、追问机制知识验证、使用边界（不适用于工程模板）

#### 2. ascendc-registry-invoke-template Skill ST 评测用例（10 Cases）
新增 `tests/system/cases/ascendc-registry-invoke-template_evals.md`，覆盖完整自定义算子工程模板的核心能力：
- **工程结构**：标准目录结构（op_host/op_kernel/op_api/op_graph/tests）、关键交付件、开发流程
- **算子开发**：算子定义与 Tiling 实现（OpDef/TilingData 约束/TilingKey 模板编程）、Kernel 实现与 ACLNN 接口（核函数签名/L0/L2 API）
- **编译部署**：build.sh 常用命令、CMakeLists.txt 配置、安装/卸载流程
- **多芯片适配**：arch22/arch35 代际隔离、AddConfig 配置、适配清单 5 项、编译配置两种模式
- **测试开发**：ST 测试（C++ 原生/Mock/Real 模式、PyTorch 接入、Golden + CompareResults）、SIMT 工程开发差异（6 条专属约束/Tiling 差异）
- **边界测试**：正向看护（多 skill 环境下正确触发）、信息不足时主动追问、使用边界（不适用于直调转注册）

#### 3. ascendc-whitebox-design Case 11（已删除）
曾尝试新增 Case 11（完整流程知识验证），但因与 Case 1（六步工作流概述）重叠较大，最终删除，文件无净变更。

### 配置变更

更新 `tests/system/config/st-test.config`，将 `npu-arch` 和 `ascendc-registry-invoke-template` 添加到 `skill_whitelist`。

## 关联的Issue

无特定 Issue 关联。本次 PR 为 ST 评测用例补齐工作，提升 Skill 质量保障覆盖率。

## 测试

### Phase 1 静态结构验证
所有新增评测用例通过 `test_skill_basic.py` 静态验证（36 passed）。

### Phase 2 解析器验证
- ✅ npu-arch：10 cases，共 33 expectations
- ✅ ascendc-registry-invoke-template：10 cases，共 35 expectations

### 本地完整测试套件
```bash
python -m pytest test_skill_basic.py -v
# 结果：198 passed in 0.85s
```

## 文档更新

无文档更新。本次 PR 仅涉及测试用例文件和配置文件。

## 类型标签

- [x] 🌟 新特性
- [ ] ✨ 特性增强
- [ ] 🐛 Bug 修复
- [ ] ⚡ 性能优化
- [x] 🧪 测试用例
- [ ] 📦 构建 / CI
- [ ] 📝 文档更新
- [x] 🔧 配置变更
- [ ] ⬆️ 依赖升级
- [ ] 🔒 安全修复
- [ ] ♻️ 代码重构
- [ ] 🧹 代码清理
- [ ] ❓ 其他，请描述：

## 变更统计

**3 files changed, 563 insertions(+), 0 deletions(-)**

| 文件 | 说明 |
|------|------|
| `tests/system/cases/npu-arch_evals.md` | 新增 npu-arch ST 评测用例（10 Cases） |
| `tests/system/cases/ascendc-registry-invoke-template_evals.md` | 新增 ascendc-registry-invoke-template ST 评测用例（10 Cases） |
| `tests/system/config/st-test.config` | 添加 npu-arch、ascendc-registry-invoke-template 到 skill_whitelist |

> **注**：`ascendc-whitebox-design_evals.md` 曾有 Case 11 的新增与修改提交，但最终删除，文件无净变更。

## 流水线故障排查

> **UT_Test 未通过？**
> 请在下方流水线表格的 **UT_Test** 行，点击右侧的 `>>>>>` 下载 **CANNBot-skills UT 测试报告**（HTML 格式）。
> 打开报告后，展开页面中的「UT Test 失败修复指南」，复制其中的提示词并粘贴给 Agent，Agent 将根据日志自动定位并修复问题。
