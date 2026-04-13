# `ascendc-precision-locator` Skill 设计规格

**日期**：2026-04-13  **状态**：Draft  **作者**：design session
**目标产物**：`skills/ascendc-precision-locator/`
**运行时依赖**：仅 `memory` skill
**参考资料（非运行时依赖）**：`ascendc-precision-debug`、`ascendc-precision-verify`、`ascendc-runtime-debug`

---

## 0. TL;DR

新建一个独立 skill `ascendc-precision-locator`，把 AscendC 算子"精度对不上"的定位过程做成**有状态的多 Agent 并行工作流**：

1. Master Agent 生成 2–3 个互斥 hypothesis。
2. 每个 hypothesis 派给一个 sub Agent，在独立 workspace 中最多 3 次尝试。
3. sub Agent 返回结构化 verdict，Master 在独立 workspace 做 **recheck**。
4. 确认 fix 后把"成功经验"写入 memory skill；confirmed-wrong 的假设写"失败经验"。
5. 所有过程落到 `state.json` 以支持跨会话续跑。

运行时只依赖 `memory` skill。其它精度相关 skill 只是文档参考。

---

## 1. 对 `skill.txt` 的诊断

### 1.1 对的、保留的部分

- 多 hypothesis 并行而不是主 Agent 从头到尾 linear 猜。
- sub Agent 3 次尝试封顶，避免死磕。
- 主 Agent 复检、不是 sub Agent 自证。
- 三层记忆 + 失败记忆的显式存在。
- 速查表要沉到 skill 里（只是没明说如何维护）。

### 1.2 需要显式补充的地方

| skill.txt 含糊处 | 本规格补充 |
|---|---|
| "kernel 直调、复制代码" | 明确用 `git worktree` 或 `rsync` 隔离每个 hypothesis workspace |
| "重复流程" | 明确 attempts / rounds 的上限、终止条件、escalate 方式 |
| "recheck" | 给出输入/输出/复现要求的明确契约 |
| "Memory 三层" | 给出 Layer1/2/3 的具体介质与写入条件 |
| "记忆中存失败经验" | 写到 Layer3 的时候要加 `counter_example` 字段 + TTL |

### 1.3 分工归属

- **本 skill 做**：协议、状态、记忆管理、并行调度、recheck 规范。
- **本 skill 不做**：具体的 pitfall 速查（应位于 `ascendc-precision-debug` 的 references）；真正的 golden 生成（`ascendc-precision-verify`）；运行时 crash 调试（`ascendc-runtime-debug`）。

---

## 7. 开放问题与需要 reviewer 回答的决定

1. `memory` skill 当前有没有 pitfall-level 的 tag/query 语义？若没有，是否先扩展？
2. 是否接受"禁止 sub agent 读 memory"的约束？
3. 是否把 "worktree 隔离 → rsync 降级" 作为默认策略？
4. 同一个 session 允许人工插入新 hypothesis 吗？
5. recheck 失败时是否允许主 Agent 自动微调 patch 再 rerun？倾向否。

---

## 8. 下一步

1. 此 spec 交给 reviewer：确认 scope/non-goals 与边界划分。
2. 评审通过后，进入 `writing-plans` 生成实现计划。
3. 实现计划拆分为：
   - 状态管理模块
   - sub-agent 派发 & workspace 隔离
   - recheck runner
   - memory 交互层
   - CLI entrypoint + tests
4. 先做最小闭环（单假设 → 单 attempt → recheck → memory 写入），再扩展到多假设并行。

---

**备注**：本 spec 不含代码实现，不创建 skill 目录；目录与文件只在后续的实现计划阶段创建。
