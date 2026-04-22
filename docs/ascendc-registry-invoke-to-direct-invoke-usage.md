# ascendc-registry-invoke-to-direct-invoke 使用样例

把注册算子工程中的 kernel 模板改造成 `<<<>>>` 直调形式。直接用自然语言向 Claude Code / OpenCode 描述需求即可触发。

## 触发方式

**推荐：在提示词首行显式指定 skill 名称**，最稳定可靠：

```
请使用 ascendc-registry-invoke-to-direct-invoke 技能，...
```

次选：通过关键词隐式触发（"注册算子转直调"、"从算子工程抽 kernel"、"kernel 模板改 `<<<>>>`"），但可能被其他算子开发 skill 抢占，不建议在重要任务中依赖。

## 推荐 prompt 模板

按以下结构组织提示词，**首行显式指定 skill**，避免模型误触发其他算子开发技能：

```
请使用 ascendc-registry-invoke-to-direct-invoke 技能，完成如下算子迁移：

【任务】将 <算子名> 算子从注册算子工程迁移到当前代码仓的 `<<<>>>` kernel 直调形式。

【源码路径】
- 算子原型与 tiling（host 侧）：<源工程 op_host 绝对路径>
- kernel 入口函数（device 侧）：<源工程 op_kernel 绝对路径>
- torch 接口定义（可选）：<torch_adapter 绝对路径>
- 原始测试脚本（用于精度对齐）：<test 脚本绝对路径>

【目标】
- 目标代码仓：当前工作目录
- 目标平台版本：<dav-2201 / dav-3510 / ...>
- 交付标准：kernel + tiling + host 独立可编译运行，精度与原始测试脚本对齐
```

## 实际示例

```
请使用 ascendc-registry-invoke-to-direct-invoke 技能，完成如下算子迁移：

【任务】将 rms_norm 算子从注册算子工程迁移到当前代码仓的 `<<<>>>` kernel 直调形式。

【源码路径】
- 算子原型与 tiling（host 侧）：/mnt/workspace/rms_norm/op_host
- kernel 入口函数（device 侧）：/mnt/workspace/rms_norm/op_kernel
- 原始测试脚本：/mnt/workspace/rms_norm/test/test_rms_norm.py

【目标】
- 目标代码仓：当前工作目录
- 目标平台版本：dav-2201
- 交付标准：kernel + tiling + host 独立可编译运行，精度与原始测试脚本对齐
```

## 要点说明

- **首行显式写出 skill 名称**：`ascendc-registry-invoke-to-direct-invoke`。避免被 `ascendc-direct-invoke-template`（从零开发）或 `pypto-op-develop` 误触发。
- **路径写绝对路径**，让 skill 不必猜测源码位置。
- **平台版本必须明确**（如 `dav-2201` / `dav-3510`），skill 据此对齐目标仓 cmake 与 include 风格。
- 没有 torch / 测试脚本时对应行可删，但"精度对齐"需至少保留一份可跑的原始用例作为参考系。
- 三原则、全量迁移、先确认交付边界等行为已内置在 SKILL.md，prompt 里不必重复。

## 相关资源

- Skill 定义与完整流程：`ops/skills/ascendc-registry-invoke-to-direct-invoke/SKILL.md`
- 静态验证清单：`ops/skills/ascendc-registry-invoke-to-direct-invoke/references/custom-op-to-kernel-launch-checklist.md`
- Host 驱动模板：`ops/skills/ascendc-registry-invoke-to-direct-invoke/references/host-driver-template.md`
