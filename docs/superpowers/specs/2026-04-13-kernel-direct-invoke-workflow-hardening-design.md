# Kernel Direct Invoke Workflow Hardening 设计文档

## 1. 概述

本设计聚焦一个单一目标：让 Codex 在执行 `kernel_direct_invoke` workflow 时，更稳定地遵循步骤、确认点、`fragment-first` 分支和 gate 约束。

本次改造不追求新增算子能力，不调整直调模式的领域功能，也不重写完整算子生成能力。重点是把当前 workflow 从“以 markdown 约定为主”的执行方式，重构为“markdown 说明 + 状态机 + gate + 结构化产物”共同驱动的执行系统。

设计要求底层机制可复用，后续可扩展到：
- `new_operator.md`
- `modify_operator.md`

首个落地目标仍然是 `kernel_direct_invoke.md`。

---

## 2. 问题定义

当前 `kernel_direct_invoke` 在实际使用中，Codex 最容易出现以下失控模式：

1. **跳步执行**
   - 没有严格按 D1-D8 顺序推进
   - 依赖“主 agent 记得自己做到了哪一步”

2. **绕过用户确认或 Cross Review**
   - 设计摘要展示后直接继续
   - delegated 设计分支和主流程衔接不稳定

3. **绕过 `fragment-first`**
   - 即使 design 已经进入 decomposition，也回退到单文件端到端实现
   - 把 fragment 视为建议，而不是流程分支锁

4. **gate 约束不够硬**
   - 许多 gate 仍是文字约束
   - 直调模式对旧 gate 的做法主要是“跳过”，不是“提供 direct 模式等价 gate”

5. **产物根目录和状态源不清晰**
   - `output/{op_name}` 与直调项目目录容易混淆
   - “步骤是否完成”没有统一可检查的状态文件

这些问题的共同根因不是 workflow 文案不够长，而是：

- 缺少机器可执行的状态模型
- 缺少 direct-mode 专用 gate
- 缺少把用户确认、Cross Review、fragment 决策转成结构化事件的机制

---

## 3. 目标与非目标

### 3.1 目标

本设计要达到以下目标：

1. 让 `kernel_direct_invoke` 变成一条**可检查的状态机流程**
2. 让用户确认、Cross Review、`fragment-first` 成为**硬闸门**
3. 为直调模式补齐**可执行 gate**，不再依赖“跳过旧 gate”
4. 把需要驱动状态流转的关键信息结构化
5. 抽象出可复用机制，后续服务 `new_operator` / `modify_operator`

### 3.2 非目标

本设计不包含以下内容：

- 新增新的算子模板能力
- 修改算子数学语义或编译链路
- 重写知识检索体系
- 用脚本完全替代 LLM 设计与审查
- 在本次设计中一次性重构全部 workflow

---

## 4. 方案比较与决策

本次讨论中有三类候选方案：

### 4.1 方案 A：文档中心型

- 保留现有 workflow 主体
- 仅增加说明、模板和“不可跳过”提示

**优点**：
- 改动小
- 风险低

**缺点**：
- 无法实质解决 Codex 跳步、绕过确认、绕过 fragment-first 的问题

### 4.2 方案 B：Gate 中心型

- 保留 workflow 为主
- 新增 direct-mode gate
- 不引入统一状态模型

**优点**：
- 比纯文档约束更强
- 能拦下一部分产物错误

**缺点**：
- 没有状态文件时，Agent 仍可能“口头宣称完成”
- 用户确认与分支锁仍不稳

### 4.3 方案 C：状态机中心型

- markdown 负责步骤语义和调度入口
- gate 负责可执行校验
- state 负责流转与前置条件
- contract 负责把关键语义结构化

**优点**：
- 最能解决跳步、绕过确认、绕过 fragment-first、gate 无法拦截这四类问题
- 底层机制可复用

**缺点**：
- 改造幅度最大
- 需要同步 workflow、gate、状态记录和团队协议

### 4.4 结论

选择 **方案 C：状态机中心型**。

原因：
- 当前问题是“执行控制失稳”，不是“解释不够充分”
- 只有把状态流转从自然语言中剥离出来，才能让 workflow 真正变成硬约束

---

## 5. 总体架构

改造后的 workflow 系统拆成五层：

### 5.1 Workflow Spec 层

路径：`references/workflows/*.md`

职责：
- 描述步骤语义
- 说明角色边界
- 定义用户可见摘要与确认点
- 说明失败回路与分流

非职责：
- 不再单独承担硬性状态控制
- 不再作为唯一真相来源

### 5.2 State Machine 层

职责：
- 记录 workflow identity
- 记录每个步骤的状态
- 记录确认事件、Cross Review 结果、fragment 决策
- 为“下一步是否允许开始”提供统一依据

实现形态：
- `workflow_state.json`

### 5.3 Gate 层

职责：
- 对某个步骤的产物、完整性、跨阶段一致性进行校验
- 在 direct/full 两种模式下提供不同实现，但统一入口

实现形态：
- `scripts/fusion_ops/gate/`

### 5.4 Dispatch Context 层

职责：
- 给子 Agent 传递结构化任务上下文
- 把“当前 step、必需输入、禁止事项、完成判定”显式化

实现形态：
- workflow 中固定 task contract
- 必要时由 state 中的派生字段补充上下文

说明：
- 本层默认**不**引入新的持久化 contract JSON 文件
- 对执行流转有影响的关键信息，优先来自现有 `design.md`、`spec.json` 和 `workflow_state.json`

### 5.5 Artifact 层

职责：
- 划清状态产物与直调项目产物的边界

统一定义：
- `artifact_root = output/{op_name}`
  - `spec.json`
  - `design.md`
  - `cross_review_design.json`
  - `workflow_state.json`
  - 其他 review / gate 产物
- `project_root = {output_dir}/{op_name}`
  - `{op_name}.asc`
  - `CMakeLists.txt`
  - `build.sh`
  - `scripts/gen_data.py`
  - `scripts/verify_result.py`
  - `input/`
  - `output/`
  - `build/`

---

## 6. 状态机模型

### 6.1 状态文件

统一使用：
- `artifact_root/workflow_state.json`

### 6.2 状态内容

状态至少包含四组信息：

#### A. Workflow Identity

```json
{
  "workflow_type": "kernel_direct_invoke",
  "op_name": "sample_op",
  "invoke_mode": "direct",
  "kernel_mode": "regbase",
  "platform": "950-regbase"
}
```

#### B. Step Status

每个 step 使用固定枚举：
- `pending`
- `in_progress`
- `passed`
- `failed`
- `blocked`

示例：

```json
{
  "steps": {
    "D1": "passed",
    "D2": "passed",
    "D2.5": "failed",
    "D2.6": "pending"
  }
}
```

#### C. Hard Flags

用于承载不能靠自然语言猜测的状态：

```json
{
  "flags": {
    "spec_user_confirmed": true,
    "design_user_confirmed": false,
    "cross_review_passed": false,
    "fragment_mode": true,
    "all_fragments_passed": false,
    "compile_passed": false,
    "precision_passed": false
  }
}
```

#### D. Artifacts

记录各步骤的关键产物与验证结果：

```json
{
  "artifacts": {
    "D1": ["output/sample_op/spec.json"],
    "D2": ["output/sample_op/design.md"],
    "D2.5": ["output/sample_op/cross_review_design.json"],
    "D4.5b": [
      "output/sample_op/fragments/f1/validation_report.md",
      "output/sample_op/fragments/f2/validation_report.md"
    ]
  }
}
```

### 6.3 状态机核心原则

1. **下一步是否允许开始**，由 `step status + flags + artifacts` 共同决定
2. 不再依赖“当前 step”的单值游标
3. delegated 模式只改变“谁执行”，不改变 step 图
4. 用户确认必须写入状态
5. 一旦 `fragment_mode=true`，单体 D5 路径必须被锁死
6. 上下文压缩、会话恢复或 delegated 返回后，MasterAgent 必须先读取 `workflow_state.json` 恢复进度，再决定下一步

### 6.4 状态写入权限模型

状态文件不是给 MasterAgent 任意改写的“执行笔记”，而是 workflow 的唯一状态源。

因此状态写入必须区分权限：

- `pending -> in_progress`
  - 可由 MasterAgent 触发
  - 但必须通过统一的 state helper 写入，禁止手工改 JSON
- `in_progress -> passed`
  - **只能**由 gate/state 脚本在对应 gate PASS 后写入
  - MasterAgent 不具备直接把 step 标记为 `passed` 的权限
- `in_progress -> failed / blocked`
  - 可由 gate/state 脚本写入
  - 或由 MasterAgent 通过统一 helper 写入失败上下文，但仍禁止手工改 JSON
- 确认类 flag（如 `spec_user_confirmed` / `design_user_confirmed`）
  - 必须通过受限的 state helper 写入
  - 禁止主 Agent 直接编辑 `workflow_state.json`

设计目标是：

- markdown 不能作为自律约束
- `workflow_state.json` 也不能退化成另一份自律约束
- 只有脚本 gate PASS，step 才真正完成

---

## 7. Gate 分层设计

核心结论：

- **硬 gate 必须由脚本完成**
- LLM 只能做 review / 语义审查，不做最终状态裁决

### 7.1 Layer 1：Contract Gate

职责：
- 校验结构化产物是否合法

示例：
- `spec.json` schema
- `cross_review_design.json` 字段是否完整
- `workflow_state.json` 是否具备必要字段

### 7.2 Layer 2：Completeness Gate

职责：
- 防止产物是空壳

示例：
- `.asc` 文件非空，大小达到最低阈值，且符合当前阶段应有的占位标记状态
- `gen_data.py` / `verify_result.py` 非空且不再保留模板占位
- `validation_report.md` 必须有 build/run/verify 三项真实记录

说明：
- Layer 2 不负责理解 kernel 语义是否“足够完整”
- 语义完整性由 LLM reviewer 负责
- Layer 2 只做稳定、可重复的机械检查

### 7.3 Layer 3：Cross-Stage Gate

职责：
- 校验上下游产物是否一致

示例：
- `spec.json` 与 `design.md` 的 platform / kernel_mode / invoke_mode 一致
- `design.md` 中 `Kernel Decomposition` 的固定表格结构与实现产物一致
- `fragment_mode=true` 时必须存在 fragment 产物

### 7.4 业务 Gate 组合

在 L1/L2/L3 之上定义 workflow 用的组合 gate：

- `post_spec`
- `post_design`
- `post_cross_review`
- `post_plan_direct`
- `post_scaffold_direct`
- `post_fragment_batch`
- `post_compile_direct`
- `pre_test_direct`

原则：
- workflow 只声明“当前步骤要执行哪个 gate”
- gate 脚本负责决定 pass/fail

---

## 8. `fragment-first` 硬闸门设计

`fragment-first` 必须从“推荐策略”升级为“分支锁”。

### 8.1 决策落盘

在设计阶段结束时，必须生成结构化 fragment 决策。

决策源优先级如下：
- 第一信息源：`design.md` 中 `## Kernel Decomposition` 章节及其 `Fragment Table`
- 派生状态：由 gate/state 脚本解析 `design.md` 后写入 `workflow_state.json.flags`

至少包含：

```json
{
  "fragment_mode": true,
  "fragment_names": ["copy_in", "compute_core", "copy_out"]
}
```

### 8.2 流程锁

一旦 `fragment_mode=true`：

- 允许路径：
  - `D4`
  - `D4.5a`
  - `D4.5b`
  - `D4.5c`
  - `D6`
  - `D7`
- 禁止路径：
  - `D5`

换言之，状态机必须直接拒绝：
- “先做一个可跑的主 `.asc`”
- “先绕过 fragment，后面再补”

### 8.3 产物锁

在进入 `D4.5c` 前，脚本必须检查：

- 每个 fragment 目录存在
- 每个 fragment 具备独立直调项目
- 每个 fragment 具备 `validation_report.md`
- 每个 report 都同时包含：
  - build PASS
  - run PASS
  - verify PASS

只有全部 fragment 都通过，才能写：

```json
{
  "flags": {
    "all_fragments_passed": true
  }
}
```

随后才允许进入 `D4.5c`。

### 8.4 主 `.asc` 约束

在 `fragment_mode=true` 且尚未进入 assembly 之前，主 `.asc` 必须保持 skeleton/stub 状态。

脚本可通过以下方式之一检查：

- 检查 `FRAGMENT_STUB` 标记是否仍存在
- 检查是否仍保留 fragment stub 方法边界
- 检查禁止出现完整 assembly 后才应出现的实现标记

目标不是精确理解算法，而是阻止“偷偷把完整算法直接写进主 `.asc`”。

---

## 9. 用户确认与 Cross Review 的硬闸门

### 9.1 Cross Review

Cross Review 仍可由 LLM 执行，但必须输出结构化结果。

推荐文件：
- `cross_review_design.json`
- `cross_review_impl.json`

至少包含：

```json
{
  "review_type": "design_review",
  "verdict": "PASS",
  "blocking_issues": [],
  "warnings": [],
  "summary": "..."
}
```

状态流转规则：
- `verdict != PASS` → 不允许写 `D2.5 = passed`
- 存在 blocking issue → 必须回修复回路

### 9.2 用户确认

用户确认也必须成为显式事件。

流程：
1. 主 Agent 按固定模板展示摘要
2. 等待用户确认
3. 调用受限 state helper 写入确认结果

状态字段：

```json
{
  "flags": {
    "spec_user_confirmed": true,
    "design_user_confirmed": true
  }
}
```

状态流转规则：
- 没有 `spec_user_confirmed=true` → 不允许进入 D2
- 没有 `design_user_confirmed=true` → 不允许进入 D3

### 9.3 角色边界

- LLM reviewer：负责审查
- 用户：负责确认
- 主 Agent：负责触发受限 state helper，把确认事件转成状态写入
- gate/state 脚本：负责决定是否允许进入下一步

补充约束：
- 主 Agent 禁止直接编辑 `workflow_state.json`
- `D2.5 passed`、`D5.1 passed`、`D7 passed` 这类 step 通过状态，只能由 gate/state 脚本写入

---

## 10. 产物一致性校验策略

产物一致性分两类：

### 10.1 结构一致性

这类必须由脚本完成，且可靠性高。

例如：
- `invoke_mode=direct` 时，项目目录必须具备 `.asc` / `build.sh` / `gen_data.py`
- `fragment_mode=true` 时，必须存在 fragment 产物
- `compile_passed=true` 时，必须存在非空二进制

### 10.2 语义一致性

这类不能完全交给脚本，但可以通过“固定格式解析 + LLM review”联合处理。

例如：
- design 中声明的 fragment 划分是否合理
- 关键 API 选择是否与设计一致
- 数值稳定性策略是否真正落实

### 10.3 关键决策结构化

为了让脚本真正能做一致性校验，必须把关键语义结构化，但不应默认新增一份与设计正文并行维护的持久化 contract 文件。

推荐原则：

1. **优先解析现有源文件**
   - 例如从 `design.md` 的 `Kernel Decomposition` 固定表格中提取 `fragment_names`
2. **把派生结果写入 `workflow_state.json`**
   - 例如 `fragment_mode`、`fragment_names`、`required_gates`
3. **仅当原始文档无法稳定解析时**，才考虑新增独立 contract 文件

原则：
- markdown 负责解释
- gate/parser 负责提取结构化信息
- state 负责流转

---

## 11. Workflow 文档重组原则

本次允许重组 workflow 结构，但目标不是把 markdown 删除，而是改变其职责。

### 11.1 `kernel_direct_invoke.md`

保留：
- D1-D8 业务语义
- 用户可见摘要模板
- 子 Agent 调度边界
- 错误回路说明

收缩：
- 不再依赖长段自然语言承担硬 gate
- 不再隐式依赖其他 workflow 文件提供 fragment 细节

新增：
- 明确的 artifact root 定义
- 明确的状态写入点
- 每个 step 的前置状态和必需 gate

### 11.2 共享 fragment contract

如果 `kernel_direct_invoke` 与 `new_operator` 都存在 fragment 机制，应抽出共享 contract 文档或共享脚本约定。

目标：
- 不再出现“本流程完整独立，但又依赖另一个 workflow 的片段说明”这类隐式依赖

---

## 12. 可复用性设计

本次机制虽然先服务 `kernel_direct_invoke`，但抽象应尽量可扩展。

### 12.1 可复用部分

- `workflow_state.json` 模型
- gate 分层结构
- step precondition 检查
- 用户确认事件写入
- review JSON 结构
- fragment decision / fragment batch gate

### 12.2 workflow 差异化部分

不同 workflow 自己决定：
- step 名称和顺序
- 需要哪些 gate
- project_root 下的具体文件结构
- 是否启用 fragment 分支

### 12.3 复用方式

建议把复用逻辑尽量下沉到：
- `scripts/fusion_ops/gate/`
- 通用 state helper
- 通用 parser/helper

而不是复制到每份 workflow markdown。

---

## 13. 迁移策略

迁移分为五个优先级阶段，先在直调模式验证稳定性，再考虑抽象外溢：

### P0：Direct-Mode Gate 补齐

目标：
- 用最低成本先拦住真实错误

范围：
- `post_design_direct`
- `post_compile_direct`
- `post_fragment_batch`
- 相关 direct-mode 文件/产物校验

价值：
- 最高
- 立即提升 workflow 约束力

### P1：`workflow_state.json` 与恢复机制

目标：
- 解决跳步和上下文恢复问题

范围：
- step status
- confirm flags
- 恢复前先读 state 的协议
- 统一 state helper

价值：
- 高
- 直接改善长流程稳定性

### P2：Fragment 分支锁

目标：
- 解决 `fragment-first` 被绕过的问题

范围：
- `fragment_mode` 派生与落盘
- D5 禁入检查
- fragment batch 全通过后才允许 assembly

价值：
- 高
- 直接解决当前最痛的绕过问题

### P3：Artifact Root 明确化

目标：
- 降低 `artifact_root` / `project_root` 混淆

范围：
- workflow 文档改写
- gate 输入路径统一
- 状态产物与项目产物边界梳理

价值：
- 中
- 主要改善维护性与排错体验

### P4：可复用抽象外溢

目标：
- 把经直调模式验证过的底层机制推广到其他 workflow

范围：
- `new_operator`
- `modify_operator`
- 通用 parser / state / gate 入口

价值：
- 中高
- 但必须建立在直调模式已验证稳定的前提上

---

## 14. 验收标准

改造完成后，至少满足以下验收标准：

1. `kernel_direct_invoke` 的 delegated 模式不能绕过 `D2-QC / D2.5 / D2.6`
2. 没有用户确认状态时，不能进入下一阶段
3. `fragment_mode=true` 时，不能进入单体 D5
4. 没有全部 fragment PASS 记录时，不能进入 assembly
5. 直调模式不再依赖“跳过旧 gate”作为主要控制手段
6. `workflow_state.json` 能表达步骤通过、失败、阻塞和确认事件
7. 这套底层机制能够被其他 workflow 复用，而不是仅写死在直调模式

---

## 15. 风险与取舍

### 风险 1：状态和文档双轨，维护成本上升

应对：
- 让 state 只承载驱动流转的最小必要信息
- 把解释性内容保留在 markdown

### 风险 2：脚本 gate 过严，影响灵活性

应对：
- gate 只覆盖稳定、可重复的规则
- 语义质量仍交给 reviewer

### 风险 3：结构化 contract 与 design 正文漂移

应对：
- 在 gate 中加入 contract 与 design 的基础一致性校验
- 尽量由主 Agent 从设计结果同步生成 contract，而不是人工双写

### 风险 4：一次性推广到全部 workflow 风险过大

应对：
- 先在 `kernel_direct_invoke` 验证
- 稳定后再扩展到 `new_operator` / `modify_operator`

---

## 16. 结论

本设计的核心不是“再写更长的 workflow 文案”，而是把 workflow 真正产品化：

- markdown 负责说明
- contract 负责结构化执行语义
- gate 负责裁决
- state 负责流转

只有这样，`kernel_direct_invoke` 才能从“依赖 Agent 自觉遵守的流程”，变成“Codex 很难绕过的执行系统”。
