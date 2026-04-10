# ascendc-fusion-ops-team

融合算子 **Kernel 直调（direct-invoke）** 开发 Team。通过 MasterAgent 协调 designer、implementer、tester、compile/precision debugger，把一个融合算子从需求描述一路推进到可编译、可运行、可验证精度的 `.asc` 单文件工程。

本团队 **只做直调（direct-invoke）**：生成 `output/{op_name}/` 下的独立项目（`.asc` + `CMakeLists.txt` + `build.sh` + `scripts/gen_data.py` + `scripts/verify.py`），通过 `bash build.sh` 编译运行，不写入任何 `ops-*` 算子仓库。

## 快速开始

```bash
cd /path/to/your/workspace   # 需要可写出 output/<op_name>/ 的目录
claude                        # 或 opencode，任何支持本 team 的客户端
```

把需求一句话贴给模型：

```
帮我用 ascend950 regbase 实现一个 rms_norm 融合算子，dtype=bf16，输入 [B, S, H]，H=4096
```

MasterAgent 会走完 `kernel_direct_invoke.md` 全流程，交付物在 `output/rms_norm_direct/`。

## 使用示例

### 1. 新写一个融合算子（完整 D1→D8 流程）

最直接的用法：描述清楚平台、dtype、形状、融合结构：

```
目标：实现 rms_norm + swish 融合的 direct-invoke kernel
平台：ascend910b (membase)
输入：x [B, S, H]  bf16，gamma [H] fp16
输出：y [B, S, H]  bf16
约束：H=4096，S=2048，B=1
精度要求：和 torch 参考 cos_sim > 0.999
```

MasterAgent 会自动走 D1→D6：Spec → Design → Skeleton → Implement → Build → Precision Test。

### 2. 仅复用参考实现的 tiling 思路

```
帮我参照 operator_catalog.json 里 softmax 的 tiling 策略，
做一个 softmax + mul 的融合 kernel，平台 ascend950 regbase
```

MasterAgent 会在 D1 阶段从 `references/operator_catalog.json` 找参考算子。

### 3. 只想跑编译 + 精度测试

如果 `.asc` 已经手写好，只想走后半段（编译 → 测试）：

```
我在 output/my_kernel/my_kernel.asc 手写了 kernel，请帮我编译并跑精度测试（和 output/my_kernel/scripts/verify.py 对拍）
```

MasterAgent 会从 D5（Build）开始，跳过前面阶段。

### 4. 调试场景

```
编译报错：
<贴编译日志>
```

或

```
精度不达标，最大绝对误差 0.015，参考是 fp32 torch，kernel 用 bf16，
output/rms_norm/ 下有完整产物
```

分别会触发 `compile-debugger` 和 `precision-debugger` agent 介入分析。

---

## 项目目录结构

```
teams/ascendc-fusion-ops-team/
├── CLAUDE.md                         # MasterAgent 的主指令（team 进入后的默认 prompt）
├── AGENT.md                          # CLAUDE.md 的 headless 镜像（gen_agent_md.py 生成）
├── README.md                         # 本文件
└── references/
    ├── workflows/
    │   └── kernel_direct_invoke.md   # D1→D7 详细工作流（入口必读）
    ├── knowledge_notes/              # 融合算子专用知识卡片
    │   ├── 910b_membase_api_whitelist.md
    │   ├── 910b_membase_api_reference.md
    │   ├── 910b_membase_api_sync.md
    │   ├── 910b_membase_double_buffer_tque.md
    │   ├── 910b_membase_transpose_small_c.md
    │   ├── 910b_membase_fusion_patterns.md      ← 910b 融合模式
    │   ├── 950_regbase_api_whitelist.md
    │   ├── 950_regbase_api_reference.md
    │   ├── 950_regbase_api_sync.md
    │   ├── 950_regbase_fusion_patterns.md       ← 950 融合模式
    │   └── fusion_precision_guide.md            ← 融合精度指南
    └── operator_catalog.json         # 现有算子目录（参考复用用）

agents/ascendc-fusion-ops/
├── ascendc-fusion-ops-designer.md           # D2：产出 design.md
├── ascendc-fusion-ops-implementer.md        # D4/D5：填充 .asc 骨架
├── ascendc-fusion-ops-compile-debugger.md   # 编译失败分析
├── ascendc-fusion-ops-precision-debugger.md # 精度偏差定位
├── ascendc-fusion-ops-tester.md             # D7：golden 生成 + 对比
└── ascendc-fusion-ops-cross-reviewer.md     # 跨阶段一致性审查

scripts/fusion_ops/
├── setup/                    # 环境初始化（setup_guide.md, configure.sh, init.sh）
├── templates/direct_invoke/  # .asc / CMakeLists / build.sh / gen_data.py 模板
├── config.py                 # 读取 config.yaml
├── env_check.py              # ASCEND_HOME_PATH / cann 路径校验
├── validate_op.py            # OP 结构规范检查
├── precision_test.py         # 通用精度测试运行器
├── gen_agent_md.py           # 从 CLAUDE.md 生成 AGENT.md
└── ...
```

## 工作流（D1 → D7/D8）

| 阶段 | 产物 | 驱动者 |
|------|------|--------|
| **D1** Spec | `spec.json` | MasterAgent + 用户对话 |
| **D2** Design | `design.md`（含计算流图、tiling、API 选择） | designer agent（delegated 模式） |
| **D2.5** Cross Review | `cross_review.md`（产物一致性） | MasterAgent |
| **D3** Plan | `plan.md` | MasterAgent |
| **D4** Skeleton | `output/{op_name}/{op_name}.asc` 模板填充 | MasterAgent |
| **D5** Implement | `.asc` 完整实现 + `build.sh` | implementer agent |
| **D5.1** Compile | 编译通过 | compile-debugger 兜底 |
| **D6** Test | `verify.py` 跑数据、对齐精度 | tester agent |
| **D6.1** Fix | 失败时循环调 precision-debugger | precision-debugger agent |
| **D7** Summary | `final_report.md` | MasterAgent |

详细步骤和 gate 条件见 `references/workflows/kernel_direct_invoke.md`。

## 环境与前置

- 已安装 CANN，`ASCEND_HOME_PATH` 指向正确版本
- 根目录有 `config.yaml`（从 `scripts/fusion_ops/setup/config.example.yaml` 复制）
- Python 依赖：`pip install -r scripts/fusion_ops/setup/requirements.txt`（若存在）

首次使用参见 `scripts/fusion_ops/setup/setup_guide.md`。

## 知识源

- **融合模式与 API**：`references/knowledge_notes/*.md`（内嵌于本 team，离线可用）
- **算子实现参考**：`references/operator_catalog.json`（694 个现有算子索引）
- **CANN 官方 API 签名**：`$ASCEND_HOME_PATH/include/`（需要现场 Grep 验证）
- **算子目录**：`{workspace_root}/ops-math`、`{workspace_root}/ops-nn` 等（作为参考实现）

## 子 Agent

| Agent | 角色 | 何时用 |
|-------|------|--------|
| designer | 设计 design.md | D2 阶段 |
| implementer | 填充 .asc 和 host 代码 | D4、D5 阶段 |
| compile-debugger | 编译错误诊断/修复 | D5.1 或 compile_error 时 |
| precision-debugger | 精度问题诊断/修复 | D7.1 或精度不达标时 |
| tester | 跑精度测试、生成报告 | D7 阶段 |
| cross-reviewer | 跨阶段一致性校验（设计-实现） | 可选，D5 之后 |

详见 `agents/ascendc-fusion-ops/*.md`。

## 配置与环境检查

- `config.yaml` 字段：`workspace_root`、`cann.home`、`knowledge.mode`
- 运行前检查：`python scripts/fusion_ops/env_check.py`
- 输出目录：默认 `output/{op_name}/`（相对项目根）

---

**核心文件入口**：
- `CLAUDE.md` — MasterAgent 系统 prompt
- `references/workflows/kernel_direct_invoke.md` — 完整工作流（D1→D6）
- `references/knowledge_notes/` — 2 个平台的 API 白名单、签名、同步 API、fusion 模式、精度指南
