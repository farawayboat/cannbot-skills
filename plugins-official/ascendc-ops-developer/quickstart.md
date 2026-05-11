# CANNBot Ascend C 算子自动生成快速入门指南

## 概述

Ascend C 算子自动生成模式适用于**从 PyTorch Model 自动生成 Ascend C Kernel**场景，通过 TileLang 设计表达和 AscendC 转译优化，端到端完成算子开发。

### 工作流

```
Phase 0: 参数确认 → Phase 1: 环境准备 → Phase 2: Case 精简
→ Phase 3: TileLang 设计 → Phase 4: AscendC 转译
→ Phase 5: 性能分析 → Phase 6: 全量验证 → Phase 7: Trace 记录
```

## 一、环境搭建

### Claude Code

**首选：Plugin Marketplace（一键安装）**

```bash
# 注册 marketplace（首次，GitCode 仓库需完整 URL）
/plugin marketplace add https://gitcode.com/cann/cannbot-skills.git

# 安装插件
/plugin install ascendc-ops-developer@cannbot
```

**备选：init.sh 脚本**

```bash
git clone https://gitcode.com/cann/cannbot-skills.git
cd skills/plugins-official/ascendc-ops-developer
bash init.sh project claude     # 项目级
bash init.sh global claude      # 全局级
```

### OpenCode

```bash
git clone https://gitcode.com/cann/cannbot-skills.git
cd skills/plugins-official/ascendc-ops-developer
bash init.sh project opencode   # 项目级（默认）
bash init.sh global opencode    # 全局级
```

### Trae

仅支持项目级安装。

```bash
git clone https://gitcode.com/cann/cannbot-skills.git
cd skills/plugins-official/ascendc-ops-developer
bash init.sh project trae
```

## 二、快速上手

### 使用方式

在交互界面中输入算子开发需求：

```
生成ascendC算子，npu=0，算子描述文件为 /path/to/op/model.py，输出到 /path/to/output/op_name/
```

CANNBot 会自动调度 ascend-kernel-developer 按 7 Phase 流程执行：
1. 解析参数、准备环境
2. 精简测试用例（≤ 10 个代表性 case）
3. TileLang 设计（block-level + tile-level）
4. AscendC 转译与验证（最多 3 轮迭代）
5. 性能分析（对比 reference 和 ascendc）
6. 全量用例验证
7. 生成 trace.md 记录完整过程

### 产出物示例

```
{output_dir}/
├── model.py                  # 算子描述文件（只读）
├── model.json                # 精简后测试用例
├── model.json.bak            # 原始测试用例备份
├── design/
│   ├── block_level/          # Block-level 设计
│   └── tile_level/           # Tile-level 设计
├── kernel/                   # AscendC kernel 实现
├── model_new_tilelang.py     # TileLang 实现
├── model_new_ascendc.py      # AscendC 实现
├── preformance.json          # 性能数据
└── trace.md                  # 执行记录
```

## 三、可用技能

| Skill | 用途 | 触发时机 |
|-------|------|---------|
| `ascendc-tilelang-designer` | TileLang kernel 设计 | Phase 3: 设计与迭代 |
| `ascendc-translator` | TileLang→AscendC 转译 | Phase 4: 转译与验证 |
| `ascendc-case-simplifier` | 测试用例精简 | Phase 2: 用例精简 |
| `ascendc-performance-analyzer` | 性能测试分析 | Phase 5: 性能分析 |
| `ascendc-trace-recorder` | 执行记录生成 | Phase 7: 记录 trace |

## 四、常见问题

### Q: 如何查看帮助信息？

```bash
bash init.sh --help
```

### Q: 项目级和全局安装如何选择？

- **项目级**：适合多项目开发，每个项目可以有不同配置
- **全局**：适合单一项目，全局生效

### Q: TileLang 验证失败了怎么办？

TileLang 当前主要用于设计表达，不是 correctness gate。若 TileLang 验证失败但设计意图正确，可跳过 TileLang 验证直接进入 AscendC 转译阶段。在 trace.md 中会记录跳过原因。

### Q: AscendC 验证迭代上限是多少？

最多 3 轮迭代。超过上限后停止并报告当前状态。

---

## 总结

1. 从 PyTorch Model 出发，端到端完成 TileLang → AscendC 的自动转译优化
2. Claude Code 用户用 `/plugin install` 一键安装，OpenCode/Trae 用户用 `init.sh` 脚本安装
3. 7 Phase 工作流，自动迭代修复，记录完整 trace
4. 产出物包含设计文档、kernel 代码、性能报告和 trace 记录
