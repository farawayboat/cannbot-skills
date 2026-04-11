---
name: ascendc-ops-issues-report
description: Ascend C Issue 报告技能，提供 Issue 编写质量清单、常见错误模式速查、环境信息采集指南和 GitCode API 参考信息。触发关键词：提交 Issue、报告 Bug、缺陷反馈、需求建议、问题反馈、GitCode Issue。
---

# Ascend C Issue 报告

## 核心理念

> **好的 Issue = 精准描述 + 完整环境 + 可复现**

一份高质量的 Issue 能帮助维护者快速理解、定位和解决问题。

## 使用时机

**适用**：需要向 CANN 社区提交 Issue（缺陷反馈、需求建议、文档反馈、问题咨询）

**不适用**：本地调试问题、已知的重复 Issue

---

## Issue 编写质量清单

### 必须项（Missing 会严重影响处理效率）

- [ ] **标题**：简洁明确，包含关键信息（算子名、错误码、现象）
  - 好标题：`[Bug-Report]: Add 算子在 FP16 下 shape [8,16] 输出全为 0`
  - 差标题：`算子有问题`、`结果不对`
- [ ] **问题描述**：清晰描述发生了什么，包含错误日志/截图
- [ ] **环境信息**：至少包含 NPU 型号、CANN 版本、操作系统
- [ ] **重现步骤**：提供最小可复现的步骤
- [ ] **预期结果**：描述正确行为应该是什么

### 加分项（提供可加速问题定位）

- [ ] 最小可复现代码片段
- [ ] 输入数据的具体 shape 和 dtype
- [ ] 错误码和完整日志
- [ ] 是否在特定条件下才出现（特定 shape/dtype/芯片型号）

---

## 常见错误模式速查

### 运行时错误

| 错误码 | 类型 | 典型原因 | Issue 建议描述 |
|--------|------|---------|---------------|
| 161xxx | 参数错误 | dtype/shape 不匹配、nullptr | 附上完整的参数列表和错误日志 |
| 361xxx | Runtime 错误 | 内存越界、资源泄漏 | 附上 plog 日志和最小复现代码 |
| 561002 | Tiling 错误 | TilingKey 未注册、TilingFunc 缺失 | 附上 Tiling 结构体定义 |
| 561003 | Kernel 未找到 | 算子未安装、环境变量缺失 | 附上安装步骤和环境变量 |
| — | Kernel 挂起 | 同步缺失、死锁 | 附上 plog 日志、同步 API 使用情况 |

### 精度问题

| 症状 | 可能原因 | Issue 建议描述 |
|------|---------|---------------|
| 输出全 0 或 NaN | 未初始化、同步缺失、DataCopy 对齐 | 附上具体 dtype、shape 和 golden 对比 |
| FP16 精度差于 FP32 | 混合精度策略不当 | 附上 FP32/FP16 对比数据 |
| 误差随规模增长 | 累积误差、归约顺序 | 附上不同规模下的误差数据 |
| 特定核数据错误 | 多核切分边界问题 | 附上核数和数据分布 |

---

## 环境信息采集指南

### 必需环境信息

| 项目 | 获取命令 | 示例值 |
|------|---------|--------|
| NPU 型号 | `npu-smi info` | Ascend910B |
| CANN 版本 | `cat $ASCEND_HOME_PATH/ascend_toolkit/latest/version.cfg` | 8.0.RCx |
| 操作系统 | `cat /etc/os-release` | Ubuntu 22.04 LTS |
| 驱动版本 | `npu-smi info` | 23.0.rc3 |
| 服务器型号 | 环境变量 / 产品文档 | Atlas A2 训练系列 |

### 可选但有用的信息

| 项目 | 获取命令 |
|------|---------|
| Python 版本 | `python3 --version` |
| PyTorch 版本 | `python3 -c "import torch; print(torch.__version__)"` |
| torch_npu 版本 | `python3 -c "import torch_npu; print(torch_npu.__version__)"` |
| Bisheng 编译器版本 | `$ASCEND_HOME_PATH/ascend_toolkit/latest/compiler/ccec/compiler/bin/bisheng --version` |
| 可用 NPU 数量 | `npu-smi info -l` |

### 不可用时的处理

当环境检测失败（非 NPU 环境、Docker 容器无设备映射等），在 Issue 环境信息中标注：
- 标记不可获取的项目为「待补充」
- 说明环境检测失败的原因

---

## GitCode API 参考

### Issue 操作端点

| 操作 | Method | URL |
|------|--------|-----|
| 创建 Issue | POST | `https://api.gitcode.com/api/v5/repos/{owner}/{repo}/issues` |
| 搜索 Issue | GET | `https://api.gitcode.com/api/v5/repos/{owner}/{repo}/issues?search={keyword}` |
| 列出 Issue | GET | `https://api.gitcode.com/api/v5/repos/{owner}/{repo}/issues?state={open\|closed\|all}` |

### 远程模板获取（Contents API）

当需要向非本地仓库提交 Issue 时，可通过 Contents API 获取远程仓库的 Issue 模板：

| 操作 | Method | URL |
|------|--------|-----|
| 列出模板目录 | GET | `https://api.gitcode.com/api/v5/repos/{owner}/{repo}/contents/.gitcode/ISSUE_TEMPLATE` |
| 获取模板内容 | GET | `https://api.gitcode.com/api/v5/repos/{owner}/{repo}/contents/.gitcode/ISSUE_TEMPLATE/{filename}` |

- 响应中 `content` 字段为 base64 编码的文件内容，需 `base64 -d` 解码后解析 YAML
- 公共仓库无需 token 即可读取；私有仓库需要 `read:repository` 权限

### 创建 Issue 参数

| 参数 | 必填 | 说明 |
|------|------|------|
| `title` | 是 | Issue 标题 |
| `body` | 是 | Issue 正文（Markdown） |
| `labels` | 否 | 标签，逗号分隔（如 `bug-report`） |
| `access_token` | 是 | GitCode API Token |

### 认证方式

通过环境变量 `GITCODE_TOKEN` 提供认证 Token：
```bash
export GITCODE_TOKEN="your_token_here"
```

Token 需要 `write:issue` 权限才能创建 Issue。
