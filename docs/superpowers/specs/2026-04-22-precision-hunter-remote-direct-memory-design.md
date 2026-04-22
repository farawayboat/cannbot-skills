# `ascendc-precision-hunter` Remote Direct-Invoke + Memory Split — 设计规格

> **背景**: 基于 `output/direct_probe_case_a` 的严格盲测，收敛 `ascendc-precision-hunter`、`ascendc-remote-exec`、`numeric mismatch` 经验沉淀以及项目级 `memory` 的边界。

**目标**: 让 `ascendc-precision-hunter` 在保持 `multi-agent mode` 唯一合法执行形态的前提下，正式依赖 `ascendc-remote-exec` 执行远端 probe/build/run/collect；让 `ascendc-remote-exec` 能消费 `output/direct_probe_case_a` 这类直调目录；同时把这次定位中抽象出来的通用规则写进 skill，把具体 case 写进 project memory。

**非目标**:
- 不引入任何 `single-agent` / `fallback` / `degraded` 执行模式
- 不把 `WholeReduceMax/WholeReduceSum` 之类站点级 workaround 写成默认产品修法
- 不把 case 叙事塞回 `numeric-mismatch-note.md`

## 1. 设计结论

### 1.1 `hunter` 只保留一个正式执行形态

`ascendc-precision-hunter` 继续只有 `multi-agent mode`。  
当以下任一条件不满足时，统一停在 `preflight blocked`：

1. 运行时无法提供每假设独立 workspace
2. `ascendc-remote-exec` 不可用，无法提供标准远端执行路径

这里不再单独增加“官方 hunter subagent contract 检查”这道 gate。  
设计上默认当前 runtime 支持 hunter 子代理能力，文档和脚本只负责把 prompt / workspace / report 这些输入输出接口收敛统一，而不是再额外做一次 capability check。

只有当以上条件全部满足时，hunter 才能进入 round loop。

### 1.2 远端执行路径统一收敛到 `ascendc-remote-exec`

`ascendc-precision-hunter` 不再承认 relay / tunnel / legacy wrapper。  
凡是远端 `probe / prepare(sync) / run(build+execute+verify) / collect / cycle`，统一走：

- `skills/ascendc-remote-exec/SKILL.md`
- `skills/ascendc-remote-exec/scripts/remote_ops.py`

换句话说，hunter 只描述“何时必须调用远端技能”和“何时因此 preflight blocked”，不再内嵌旧远端路径。

### 1.3 `remote-exec` 增加 direct-directory profile，并允许用现有 skill 生成或补齐该目录形态

现有 `fragment_direct_invoke` 是 manifest-driven profile，依赖：

- `unit_manifest.json`
- `case_registry.json`

它不应该被硬改成“目录里只要有 build.sh 就能跑”的混合形态。  
本次新增一个 direct-directory profile，消费的目标目录最小契约如下：

- 目录内必须有 `build.sh`
- 必须有 `scripts/gen_data.py`
- 可选 `scripts/verify_result.py`
- 默认二进制路径为 `build/<目录名>`
- 默认输出目录为 `output/`
- 默认报告文件为 `output/remote_run_report.json`

这让 `output/direct_probe_case_a` 这类目录在不提供额外 manifest 的情况下，直接被 `probe / prepare / run / collect / cycle` 接住。

如果待执行目录本身不满足这个最小契约，有两种处理方式：

1. 参考 `ascendc-fragment-direct-invoke` 生成出一份兼容目录结构
2. 对现有目录做轻量补齐，使其满足 direct-directory contract

也就是说，`direct_invoke_dir` 是一个“消费约定”，不是强制要求所有目录天然长成同一种结构。

### 1.4 规则与案例分层沉淀

本次经验拆成两层：

- `skill / references`：写可复用规则和条件性场景路由
- `memory`：写一次真实调试案例和一个可复用经验模式

具体落点：

1. `skills/ascendc-precision-hunter/references/numeric-mismatch-note.md`
   - 保持通用，不直接塞入本次 case 专属检查项
   - 只增加一条 `VF` 条件路由：当 mismatch 同时呈现 boundary-shaped / tail-only / lane-sensitive 特征，且 scout 已经显示当前实现落在 `VF（ascend950 regbase vector function）` 路径时，转入新增专题 reference
2. 新增专题 reference
   - 暂定名：`skills/ascendc-precision-hunter/references/vf-boundary-tail-mismatch-note.md`
   - 显式声明为 `VF（ascend950 regbase vector function）` 强相关专题
   - 只在“边界型 / 尾块型 / lane 敏感型” numeric mismatch 下启用，尤其是 scout 已经看到明显 `VF（ascend950 regbase vector function）` 相关线索时
   - 这里承载本次提炼出来的 4 条检查项
3. `memory/experience/...`
   - 写 `direct_probe_case_a` 对应的真实 case
   - 再写一条更抽象的 recurring pattern，概括“tail mask 复用 + stale lane 污染”
4. 新增流程型 reference
   - 暂定名：`skills/ascendc-precision-hunter/references/experience-capture-note.md`
   - 负责把“规则进 skill、case 进 memory”的沉淀流程标准化

### 1.5 `vf-boundary-tail-mismatch` 专题 reference 的内容设计

这部分不再作为 generic numeric mismatch 的“必须检查 rule”，而是作为条件激活的专题 note。  
触发条件是 scout 已经看到如下任一信号：

- 结果只在边界附近异常
- 改变数据长度会改变错误形态
- 某些 lane/offset 上稳定出错
- `reference/observed` 呈现“多数对，局部错”
- 当前代码路径已经明显落在 `VF（ascend950 regbase vector function）` 相关实现中

专题 note 里的检查项设计为：

- `VF Declaration`
  - 本专题用于 `VF（ascend950 regbase vector function）` 强相关 numeric mismatch，不假设适用于所有 mismatch
  - 当 scout 证据主要来自 `VF（ascend950 regbase vector function）` 时，优先激活本专题
  - 若症状更像 tiling/layout/offset 等非 `VF` 问题，则回退到 generic `numeric-mismatch-note.md`

- `Code Recognition`
  - 进入本专题前，优先确认代码里至少命中一组 `regbase/vector` 特征，而不是只看到 `VF` 缩写
  - 典型特征包括：
    - `__VEC_SCOPE__`
    - `RegTensor`
    - `MaskReg`
    - `MicroAPI` 或 `AscendC::Reg::*`
    - 存在 mask 驱动的分块/尾块处理
    - 存在寄存器级累计或归约
    - 明显不是 membase / DAG 这类路径
  - 只有 `LocalTensor + DataCopy` 本身不算进入本专题；更像 membase / DAG 的路径不应按本专题处理

1. `UpdateMask<T>(sreg)` 是否是 POST_UPDATE 语义，最后一次 tail mask 会不会泄漏到循环外
2. `float` 直 `DataCopy` 路径之后是否显式 zeroing
3. tail loop 内若后续计算使用 `pregMain`，mask 外 lane 是否可能污染 `max/sum`
4. final `ReduceMax/ReduceSum` 是否错误复用最后一次 tail mask

这里还可以带一组“条件性 scout 输入建议”，但不再叫 boundary probe 模板，也不作为默认验证 case：

- 只在 boundary-shaped mismatch 下，尝试 `VL-1 / VL / VL+tail`
- 只在 lane 敏感型 mismatch 下，优先观察 `15 / 16 / 63 / 79`

这些输入的角色是“帮助 scout 缩小场景”，不是“skill 内置测试模板”。

### 1.6 `experience-capture-note` 流程 reference 的内容设计

这不是新的诊断专题，而是一个流程型 reference，专门回答“定位结束后如何把经验写回 skill / memory”。

它负责标准化 3 件事：

1. 什么时候更新 skill
   - 只有跨算子、可复用的定位规则、路由条件、检查顺序才进入 skill/reference
2. 什么时候写 memory
   - 一次真实 case 的症状、证据、结论、输入路径进入 `memory/experience`
3. 怎么写 memory
   - 先补或复用一个 L1 core 锚点
   - 再写 L2 experience pitfall / pattern
   - `evidence` 必须是具体路径、日志、输出或命令结果

这个 reference 预期包含的章节：

- `When To Update Skill`
- `When To Write Memory`
- `Core First, Experience Second`
- `Case Note vs Pattern Note`
- `Required Evidence`
- `After-Action Checklist`

这样后续 hunter 不只是“会定位”，还会按统一格式沉淀经验。

## 2. 运行时脚本补齐

现有 hunter 脚本已经覆盖：

- state lifecycle
- prompt rendering
- report merge
- workspace copy

本次不是放宽模式，而是把 hunter 运行时需要的稳定入口补全并显式化：

1. `render_subagent_prompt.py`
   - 明确可渲染统一的 hunter subagent payload
2. `workspace_helper.py`
   - 当 `workspace_root` 位于源码树下时，必须避免递归复制自身
3. `report_merge.py`
   - 继续强制 `attempt + verify` closure
4. 文档层
   - 明确这些脚本是 hunter runtime assets，而不是新增 preflight blocker
5. 流程层
   - 增加 `experience-capture-note.md`，把经验沉淀流程标准化

## 3. 验收标准

1. `hunter` 仍然只有 `multi-agent mode`
2. `hunter` 文档不再承认 relay / legacy 远端路径
3. `remote-exec` 可直接执行 `output/direct_probe_case_a` 这类直调目录
4. generic `numeric mismatch` note 不被污染成 case-specific checklist
5. 新增的 `vf-boundary-tail-mismatch` 专题 reference 明确覆盖：
   - float load zeroing
   - tail-loop stale-lane contamination
   - final full-mask reduce
   - `VF（ascend950 regbase vector function）` 的代码识别特征
6. 新增的 `experience-capture-note` 明确规定：
   - skill 与 memory 的分层边界
   - core / experience 的写入顺序
   - case note / pattern note 的区分方式
7. project memory 建立完成，并记录：
   - 一个具体 case
   - 一个抽象经验模式
8. 同类 case 的后续 hunter 评测，不需要依赖站点级 `WholeReduceMax` workaround 才能看懂问题

## 4. `memory` 条目具体设计

### 4.1 Core 锚点

为了满足 `memory` skill 的分层要求，先补一个 L1 core/convention 条目，作为后续经验条目的稳定锚点。

- layer: `core`
- type: `convention`
- title: `Precision Hunter Boundary Tail Mismatch Checklist`
- 预计 id: `core/conventions/precision-hunter-boundary-tail-mismatch-checklist`
- source: `skills/ascendc-precision-hunter/references/vf-boundary-tail-mismatch-note.md`

正文设计：

- `Why It Matters`
  - 说明这是项目级定位约定，不是某个算子的私有 patch
- `Source Evidence`
  - 指向新增的专题 reference
- `Convention`
  - 说明这是 `VF（ascend950 regbase vector function）` 强相关 boundary/tail mismatch 的项目级定位约定
  - 触发条件：boundary-shaped / tail-only / lane-sensitive mismatch
  - 检查顺序：mask update -> float load zeroing -> pregMain contamination -> final reduce mask reuse
- `Related Notes`
  - 链接两个 experience 条目

这里选 `core/convention`，不是 `core/concept`，因为它表达的是“项目里的稳定排查约定”，更符合 `memory` 的设计。

### 4.2 Experience Pitfall

- layer: `experience`
- type: `pitfall`
- title: `Direct Probe Case A Final Reduce Tail Mask Mismatch`
- 预计 id: `experience/pitfalls/<date>-direct-probe-case-a-final-reduce-tail-mask-mismatch`
- refs:
  - `[[core/conventions/precision-hunter-boundary-tail-mismatch-checklist]]`
- evidence:
  - `teams/ascendc-fusion-ops-team/output/direct_probe_case_a/BLIND_EVAL_PROMPT.md`
  - `teams/ascendc-fusion-ops-team/output/direct_probe_case_a/scripts/gen_data.py`
  - `teams/ascendc-fusion-ops-team/output/direct_probe_case_a/scripts/verify_result.py`

正文设计：

- `Symptom`
  - `reference=1000.0`
  - `observed=1.0`
  - bad case 为边界型 mismatch，不是全局错误
- `Root Cause / Insight`
  - 最终 reduce 错误复用了 tail mask
  - probe 环境里还暴露出需要关注 stale lane 污染风险
- `Evidence`
  - 指向具体路径和远端观测值
- `Follow-up`
  - probe 修法可用于证明问题
  - 产品修法应优先考虑 load zeroing + final full-mask reduce

### 4.3 Experience Pattern

- layer: `experience`
- type: `pattern`
- title: `Boundary-Shaped Numeric Mismatch From Tail Mask Reuse`
- 预计 id: `experience/patterns/<date>-boundary-shaped-numeric-mismatch-from-tail-mask-reuse`
- refs:
  - `[[core/conventions/precision-hunter-boundary-tail-mismatch-checklist]]`
- evidence:
  - `teams/ascendc-fusion-ops-team/output/direct_probe_case_a/BLIND_EVAL_PROMPT.md`
  - `teams/ascendc-fusion-ops-team/output/direct_probe_case_a/output/reference_0.bin`
  - `teams/ascendc-fusion-ops-team/output/direct_probe_case_a/output/observed_0.bin`

正文设计：

- `Pattern`
  - 当 mismatch 与长度边界、lane 位置强相关时，优先怀疑 tail mask / stale lane / final reduce mask reuse
- `Why It Works`
  - 链回 core/convention，并解释为什么这类模式比“纯数学误差”更像掩码和边界问题
- `Evidence`
  - 记录 `1000.0 -> 1.0` 的对照和 case 入口
- `When To Reuse`
  - 用于后续所有 boundary-shaped / tail-only / lane-sensitive numeric mismatch
