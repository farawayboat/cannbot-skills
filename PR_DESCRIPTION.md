## 描述

#### 新特性 New Features
- 【全插件安装脚本】新增 VS Code Copilot 一键安装支持：为 8 个插件的 `init.sh`/`install.sh` 增加 `copilot` 作为目标安装工具。
  - 项目级：`.github/{skills,agents}/` + `$PWD/AGENTS.md`
  - 全局级：`~/.copilot/{skills,agents}/` + `~/.copilot/AGENTS.md`
  - 涉及插件：ops-direct-invoke、ops-registry-invoke、pypto-op-orchestrator、ops-code-reviewer、model-infer-optimize、catlass-op-generator、tilelang-op-orchestrator、triton-op-generator

#### 特性增强 Enhancement
- 【catlass-op-generator】补齐 `cursor` 支持。
- 【triton-op-generator】补齐 `cursor` 支持；默认工具由 `claude` 统一为 `opencode`。
- 【tilelang-op-orchestrator】补齐 `trae` 支持（含变体检测）和 `cursor` 支持。

#### 问题修复 Bug Fix
- 【torch-compile】修正 copilot 项目级安装路径：`.copilot/` → `.github/`（与 VS Code Copilot 官方项目级 skills 路径对齐）。

## 关联的Issue
<!-- 无特定 Issue，属功能补齐 -->

## 测试
- 全部 9 个修改后的安装脚本执行 `bash -n` 语法检查通过。
- `./tests/unit/install/test-init-install.sh` 安装测试全部通过（141 pass / 0 fail）。

## 文档更新
<!-- 无 -->

## 类型标签
- [x] 🌟 新特性
- [x] ✨ 特性增强
- [x] 🐛 Bug 修复
- [ ] ⚡ 性能优化
- [ ] 🧪 测试用例
- [ ] 📦 构建 / CI
- [ ] 📝 文档更新
- [ ] 🔧 配置变更
- [ ] ⬆️ 依赖升级
- [ ] 🔒 安全修复
- [ ] ♻️ 代码重构
- [ ] 🧹 代码清理
- [ ] ❓ 其他，请描述：
