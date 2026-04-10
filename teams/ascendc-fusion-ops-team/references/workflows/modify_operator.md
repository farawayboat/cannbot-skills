# 修改已有算子流程

### 知识来源映射（Skills 模式）

| 知识类别 | Skill 路径 |
|---------|-----------|
| API 用法 | `skills/ascendc-api-best-practices/references/` |
| 硬件约束 | `skills/ascendc-npu-arch/references/` |
| 已知陷阱 | `skills/ascendc-precision-debug/references/` |
| Tiling 策略 | `skills/ascendc-tiling-design/references/` |
| 开发规范 | `skills/ascendc-kernel-develop-workflow/references/` |
| 算子模板 | `skills/ascendc-custom-op-template/references/` |
| API 签名 | `$ASCEND_HOME_PATH/include/` (Grep SDK 头文件) |

## 适用场景

用户要求在 ops-* 仓库中已存在的算子上做增量修改（加 dtype / 改算法 / 加平台 / 性能优化 / 加输入输出）。

## Step 0：定位已有算子 + 收集变更需求 — MasterAgent

### 0.1 收集信息

向用户确认：
1. **算子名称**（op_name）
2. **变更需求**（自然语言描述）

### 0.2 定位算子

在 ops-math/nn/cv/transformer 中搜索 `{op_name}`：
- 找到 → 记录 `{repo}`、`{category}`、`{op_dir}`
- 未找到 → 提示"该算子不存在，是否要新建？"→ 转模式 1（Read `teams/ascendc-fusion-ops-team/references/workflows/new_operator.md`）

### 0.3 分析已有代码

读取已有代码确定当前状态：
- `_def.cpp` → 已有 dtype、平台（AddConfig）
- `CMakeLists.txt` → SUPPORT_COMPUTE_UNIT
- kernel 目录结构 → kernel_mode（arch35/ → regbase/dag，无 arch35/ → membase）

### 0.4 多平台歧义处理

如果算子已支持多个平台，且用户变更需求未指定目标：
- AskUserQuestion："该算子已支持 {platforms}，本次修改针对哪个平台？"

### 0.5 创建安全快照

每次刷新（不复用旧快照）：
```bash
rm -rf output/{op_name}/original/
cp -r {workspace_root}/{repo}/{category}/{op_name}/ \
  output/{op_name}/original/
```

### 0.6 创建修改分支

在目标仓库创建分支（回滚安全网）：
```bash
cd {workspace_root}/{repo}
git checkout -b modify_{op_name}_{date}
```

### 0.7 环境预检

```bash
python scripts/fusion_ops/env_check.py --cann-path {ASCEND_HOME_PATH} --repo {workspace_root}/{repo}
```

## Step 1：需求分析 — MasterAgent 直接执行

主 agent Read("teams/ascendc-fusion-ops-team/references/guidelines/spec-guidelines.md")，按其规则执行。
额外读取已有代码（_def.cpp, CMakeLists.txt, kernel 文件），理解现有接口后生成 spec.json（含 `modification_context` 字段）。
- 产出：`output/<op_name>/spec.json`（含 `modification_context` 字段）
- **门禁检查**：`python scripts/fusion_ops/gate/check.py --gate post_spec --op {op_name}`
  - 通过 → 展示 spec.json 给用户确认
  - 失败 → 主 agent 按 SUGGESTED ACTION 修复后重新检查

## Step 2.1：算子设计 — MasterAgent 直接执行

### 上下文策略判定

读取 config.yaml 的 `context.length`（缺失默认 1000000）。会话中用户声明的值覆盖 config.yaml。

- `context_length > 200000` → `design_mode = "inline"`，按现有设计流程执行
- `context_length <= 200000` → `design_mode = "delegated"`，设计阶段委托给 designer Agent

主 agent Read("teams/ascendc-fusion-ops-team/references/guidelines/design-guidelines.md")，按其规则执行。
MasterAgent 直接 Read 知识文件（与新建模式 Step 2.1a 相同，见 new_operator.md § 2.1a），并行 dispatch 资料搜集子 agent（参考算子源码 + 结构规范 + Tiling 策略），汇总后直接写 design.md。

> 注意：**Skills 模式**下子 Agent 自行 Read 相关 skill references（见知识来源映射表）。**Repo 模式**下 MasterAgent 通过 `python scripts/fusion_ops/knowledge/search_knowledge.py --query "{PATTERN}" --platform {PLATFORM_SUFFIX} --index-path {repo_path}/knowledge_index.json --notes-base {repo_path}` 检索相关知识卡片。
- design.md 必须包含"变更说明"章节：已有架构概述、变更点列表、不变点列表、回归风险分析
- 产出：`output/<op_name>/design.md`
- **门禁检查**：`python scripts/fusion_ops/gate/check.py --gate post_design --op {op_name}`
- **设计审查（摘要模式）**（门禁通过后执行）：
  1. 读取 design.md 前 80 行 + Grep 搜索"变更说明"章节
  2. 向用户展示摘要，重点展示：变更点列表、不变点列表、性能策略
  3. 告知完整文档路径 `output/<op_name>/design.md`
  4. **等待用户确认**后进入下一步；有修改意见则主 agent 重新执行设计
- **交叉审查**（用户确认后）：

  **调度**：ascendc-fusion-ops-cross-reviewer
  **传入**：
  - review_mode: design_review
  - spec: output/{op_name}/spec.json
  - design: output/{op_name}/design.md
  - op_issues: output/{op_name}/op_issues.json
  - PLATFORM_SUFFIX: {PLATFORM_SUFFIX}
  - knowledge_injection: {knowledge_injection}（MasterAgent 注入的陷阱 + API 约束相关条目）
  **知识资源**：知识已由 MasterAgent 注入，无需自行检索。
  **完成判定**：检查 output/{op_name}/cross_review_design.json 的 verdict 字段

> **delegated 模式跳过**：若 `design_mode == "delegated"`，cross-reviewer 已在 designer 内部完成，不再重复调度。

### Step 2.1-delegated：委托设计模式

> 仅在 `design_mode == "delegated"` 时执行，替代上方 inline 设计流程全部步骤。

**前置条件**：Step 1（spec.json）已完成、gate 已通过。

#### Step A：并行知识搜集（MasterAgent 执行）

与 inline 模式相同的知识检索和 gatherer dispatch（见 new_operator.md § 2.1a）。搜集结果写入 `output/{op_name}/knowledge/`。

MasterAgent **不 Read 知识文件内容**（节省主上下文），只确认文件已生成。

#### Step B：dispatch designer

**调度**：ascendc-fusion-ops-designer
**传入**：
```
Agent(subagent_type="ascendc-fusion-ops-designer", prompt="""
op_name: {op_name}
spec_path: output/{op_name}/spec.json
knowledge_paths:
  - output/{op_name}/knowledge/master_step2_1.md
  - output/{op_name}/knowledge/gatherer_ref_{ref_op}.md
  - output/{op_name}/knowledge/gatherer_structure.md
  - output/{op_name}/knowledge/gatherer_tiling.md
platform: {PLATFORM}
kernel_mode: {kernel_mode}
invoke_mode: full
workflow_mode: modification
design_guidelines_path: teams/ascendc-fusion-ops-team/references/guidelines/design-guidelines.md
user_design_prefs_path: output/{op_name}/user_design_prefs.md
""")
```

> `workflow_mode: modification` 提示 designer 在 design.md 中包含"变更说明"章节（已有架构概述、变更点列表、不变点列表、回归风险分析）。

#### Step C：接收结果

MasterAgent 读取 designer 返回的摘要：
- `verdict == PASS` → 进入用户确认步骤（使用 designer 返回的 design_summary 字段）
- `verdict == FAIL` → 展示失败原因，询问用户是否切换到 inline 模式重试

**注意**：delegated 模式下 designer 内部已完成 cross-review，MasterAgent 不需要再次 dispatch cross-reviewer。直接进入用户确认。

---

## Step 2.2：骨架生成 — 跳过

已有代码即骨架，不调用 generate_skeleton.py。

## Step 2.5：实施计划 — MasterAgent 直接执行

主 agent Read("teams/ascendc-fusion-ops-team/references/guidelines/planning-guidelines.md")，按其规则执行。
直接写 implementation_plan.md → output/{op_name}/implementation_plan.md
- 每个 Task 必须包含：操作类型（modify/create/config）+ 保护约束 + 变更内容
- 产出：`output/<op_name>/implementation_plan.md`
- **门禁检查**：`python scripts/fusion_ops/gate/check.py --gate post_plan --op {op_name}`

## Step 3：增量实现 — implementer (Opus)

与模式 1 的 per-Task 循环相同，但每个 Task 调度时额外传入修改约束：

**调度**：ascendc-fusion-ops-implementer
**传入**（除模式 1 标准参数外）：
- workflow_mode: modification
- task_text: {task_text}（含操作类型 modify/create/config + 保护约束 + 变更内容）
- spec: output/{op_name}/spec.json
- design: output/{op_name}/design.md
- code_dir: {workspace_root}/{repo}/{category}/{op_name}/
- op_issues: output/{op_name}/op_issues.json
- PLATFORM_SUFFIX: {PLATFORM_SUFFIX}
- knowledge_injection: {knowledge_injection}（MasterAgent 注入的硬件约束 + API + 陷阱，见 new_operator.md Step 3.1a 知识注入模板）
**知识资源（sub-agent 自行检索）**：
- **Skills ���式**：子 Agent 自行 Read 相关 skill references（见知识来源映射表）
- **Repo 模式**：通过 `python scripts/fusion_ops/knowledge/search_knowledge.py --query "{PATTERN}" --platform {PLATFORM_SUFFIX} --index-path {repo_path}/knowledge_index.json --notes-base {repo_path}` 检索知识卡片（{PATTERN} 由 design.md 中的计算模式决定）
- agents/ascendc-fusion-ops/implementer/950-regbase.md（regbase）
**Edit-only 协议**（操作类型为 modify 时必须遵守）：
- 修改前必须 Read 目标文件的完整内容，理解现有逻辑
- 只用 Edit 工具做增量修改，禁止用 Write 覆盖整个文件
- Edit 的 old_string 必须足够长以唯一定位
- 严格遵守 Task 中的"保护约束"，不改动约束指定的内容
**操作类型为 create 时**：可以用 Write 创建新文件
**完成判定**：sub-agent 报告修改的文件列表 + 保护约束遵守情况

后续 cross_reviewer → spec_reviewer → validator 与模式 1 一致（见 new_operator.md § Step 3.1c + 3.2）。

## Step 4：编译 + 测试

### 编译验证
与模式 1 一致。

### 测试策略
测试需覆盖两个维度：
- **回归测试**：已有 dtype × 已有 shape × 已有平台（验证不退化）
- **新功能测试**：新增 dtype × shape × 新增平台（验证新功能正确）

MasterAgent 在调度 tester 时说明两个维度的测试需求。

精度调试循环与模式 1 一致。

## Step 5：最终汇总

与模式 1 一致。额外汇报：
- 变更点 diff（相对于 original/ 快照）
- 回归测试结果（已有路径是否全部通过）

## 安全机制：修改失败回滚

基于 Step 0.6 创建的 git 分支：
- **修改成功**：`git checkout master && git merge modify_{op_name}_{date}`
- **修改失败**（用户确认后）：`git checkout master && git branch -D modify_{op_name}_{date}`

MasterAgent **禁止自动回滚**，必须向用户确认。

触发回滚确认的条件：
- 10 轮编译修复仍失败
- 10 轮精度调试仍失败
- 用户主动要求
