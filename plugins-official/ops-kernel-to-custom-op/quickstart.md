# Quickstart

## 快速开始

将 Kernel 直调 `.asc` 文件拆解为 tiling/kernel 分离的自定义算子工程。

### 使用方式

```bash
# 在 Claude Code 中启动拆解
claude code

# 输入拆解需求
请将 /path/to/rms_norm.asc 拆解为自定义算子，输出目录为 /path/to/output，目标芯片为 ascend910b
```

### 工作流程

```
Step 1: 解析 .asc → CONTRACT.md（OpDef 契约表 + kernel 清单）
    │
    ▼
Step 2: 拆分 host/kernel → op_host/ + op_kernel/ + <op>.json
    │
    ▼
Step 3: 验证 → msopgen gen + bash build.sh
    │
    ▼
Step 4: 完成汇报 → 双目录交付清单
```

### 交付产物

拆解完成后，您将获得：

| 目录 | 内容 |
|------|------|
| `<UserOutputDir>` | op_host/ 4件套 + op_kernel/ 2件套 + config + `<op>.json` |
| `<VerifyProjectDir>` | msopgen 工程 + `build_out/custom_opp_*.run` |

### 使用交付产物

```bash
# 安装编译产物
cd <VerifyProjectDir>
./build_out/custom_opp_*.run

# 使用拆分后的源码
cd <UserOutputDir>
# 可归档提交，或在其他 CANN 环境重新编译
```

### 关键约束

1. **零号原则**：kernel 计算逻辑只搬不改
2. **host 4件套**：禁止合并为单 cpp
3. **双目录交付**：UserOutputDir + VerifyProjectDir 必须独立共存

### 常见问题

#### Q: msopgen 不可用怎么办？

A: Validator 会输出完整的人工验证手册，您可在其他 CANN 环境手动完成编译。

#### Q: 编译失败怎么办？

A: Validator 会按错误映射表自动修复（最多5轮），5轮耗尽仍失败则保留验证目录供您人工分析。

#### Q: 验证目录可以删除吗？

A: 不建议。验证目录是编译证据链，保留可随时复现编译。

---

## 进阶使用

### 自定义 SOC 系列

```markdown
请将 xxx.asc 拆解，SOC 为 ascend310p
```

SOC 系列对照：
- `npu-smi info` 显示 Ascend910B3/B4 → `ascend910b`
- `npu-smi info` 显示 Ascend310P1/P3 → `ascend310p`
- `npu-smi info` 显示 Ascend910/910A → `ascend910`

### 自定义 OpDef 规格

如果 CONTRACT.md 中的某些契约项不符合预期，可直接编辑 CONTRACT.md 后重新运行拆分。

### 参考文档

| 文档 | 内容 |
|------|------|
| `workflows/references/rules.md` | 58条硬规则 |
| `workflows/references/cases.md` | 6类历史错误案例 |
| `workflows/references/build-verify.md` | 构建验证闭环 |
| `workflows/references/examples.md` | `rms_norm.asc` 端到端示例 |