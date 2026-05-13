# 开发日志模板

> Ascend C 算子开发工作流程 - LOG.md 完整模板

## 模板内容

    # {算子名称} 开发日志
    
    ## 基本信息
    | 项目 | 内容 |
    |------|------|
    | **算子名称** | {算子名称} |
    | **开发开始时间** | {开始时间，格式：YYYY-MM-DD HH:MM} |
    | **最后更新时间** | {更新时间，格式：YYYY-MM-DD HH:MM} |
    | **算子目录** | {算子仓}/{子类别}/{算子名称} |
    | **开发分支** | operators/{算子名称} |
    | **目标芯片** | {如：ascend910b} |
    | **用户原始需求** | {完整记录用户的原始提示词，这是后续所有设计和开发的根本依据} |
    
    ## 环境信息
    > 在 1.1 开发准备阶段使用 ascendc-env-check skill 检查并记录
    
    | 项目 | 内容 |
    |------|------|
    | **芯片类型** | {如：ascend910b} |
    | **CANN 版本** | {如：cann-9.0.0} |
    | **ASCEND_HOME_PATH** | {CANN 安装路径} |
    | **NPU 设备数量** | {如：1} |
    | **NPU 设备状态** | {如：OK} |
    | **编译工具** | {CMake 版本、G++ 版本} |
    
    ## 当前开发状态
    | 项目 | 状态 |
    |------|------|
    | **当前阶段** | {阶段名称，如：第一阶段-设计} |
    | **当前子阶段** | {子阶段名称，如：1.2 需求分析} |
    | **当前迭代** | {仅在第二阶段填写：迭代一/迭代二/迭代三，其他阶段填"不适用"} |
    | **当前任务** | {正在进行的任务描述} |
    
    ## 开发进度跟踪
    
    ### 四阶段进度
    | 阶段 | 状态 | 开始时间 | 完成时间 | 备注 |
    |------|------|----------|----------|------|
    | 第一阶段：设计 | ⬜ 未开始 | - | - | |
    | ├─ 1.1 开发准备 | ⬜ 未开始 | - | - | 创建开发日志 |
    | ├─ 1.2 需求分析 | ⬜ 未开始 | - | - | |
    | ├─ 1.3 方案设计 | ⬜ 未开始 | - | - | 含迭代规划 |
    | ├─ 1.3R 方案评审 | ⬜ 未开始 | - | - | CP1 前置 |
    | └─ 黑盒用例设计 | ⬜ 未开始 | - | - | CP1 后并行 |
    | 第二阶段：开发 | ⬜ 未开始 | - | - | 双轨道并行 |
    | ├─ 迭代一/二/三（双轨道并行） | ⬜ 未开始 | - | - | 见下方迭代详情 |
    | └─ 白盒设计与用例生成 | ⬜ 未开始 | - | - | CP2 后启动 |
    | 第三阶段：验收 | ⬜ 未开始 | - | - | |
    | ├─ 3.0 测试分支汇合并执行 | ⬜ 未开始 | - | - | 基础用例验收后、CP3 前 |
    | └─ 3.1 性能达标验收 | ⬜ 未开始 | - | - | 可选，根据需求决定 |
    | 第四阶段：上库 | ⬜ 未开始 | - | - | |
    | ├─ 4.1 文档与示例 | ⬜ 未开始 | - | - | |
    | ├─ 4.2 代码检视 | ⬜ 未开始 | - | - | |
    | └─ 4.3 开发总结 | ⬜ 未开始 | - | - | |
    
    > 状态标记：⬜ 未开始 | 🔄 进行中 | ✅ 已完成 | ⏸️ 暂停 | ❌ 失败需重做
    
    ### 确认点门禁记录
    | 确认点 | 前置检查 | 状态 | 证据 |
    |--------|----------|------|------|
    | CP1 | 需求、接口、设计、方案评审完成 | ⬜ 未开始 | `docs/REQUIREMENTS.md` / `docs/aclnn{OperatorName}.md` / `docs/DESIGN.md` / `docs/DESIGN_REVIEW.md` |
    | CP2 | 迭代三开发完成，`iter3-integration-report.md` 通过，黑盒 `case_manifest.json` 与 CSV 动态一致，`st_dev_result.json` 覆盖全部 required case_id，黑盒 provenance 通过，workflow trace 到 `code_dev.iter3.pass`，外部 observer audit 证明事件逐步出现，CP2 验证器 `STATUS: PASSED` | ⬜ 未开始 | `tests/reports/iter3-integration-report.md` / `tests/st/case_coverage.md` / `tests/st/case_manifest.json` / `tests/st/results/st_dev_result.json` / `tests/st/design/provenance.json` / `tests/reports/workflow_trace.jsonl` / `/tmp/ops-registry-observer/{operator_name}.audit.jsonl` / `validate-workflow-state.py --stage cp2 --require-trace --observer-audit-log ...` 输出 |
    | CP3 | `iter3-acceptance-report.md` 通过，黑盒真实执行证据、白盒 pytest evidence、黑盒/白盒 provenance、workflow trace、外部 observer audit 和测试分支汇合执行报告通过，CP3 验证器 `STATUS: PASSED` | ⬜ 未开始 | `tests/reports/iter3-acceptance-report.md` / `tests/st/results/st_real_result.json` / `tests/whitebox/provenance.json` / `tests/whitebox/results/pytest_collect.json` / `tests/whitebox/results/pytest_result.json` / `tests/reports/process_provenance.json` / `tests/reports/evidence_index.json` / `tests/reports/workflow_trace.jsonl` / `/tmp/ops-registry-observer/{operator_name}.audit.jsonl` / `validate-workflow-state.py --stage cp3 --require-trace --observer-audit-log ...` 输出 |

    > CP2/CP3 不得只依据“当前阶段”文字判断。主 Agent 必须检查上表证据文件、报告 `**状态**:` 字段、workflow trace、算子目录外的 observer audit log 和验证器输出；仅有 `iter1-*` 或 `iter2-*` 报告，或验证器输出不是 `STATUS: PASSED` 时禁止进入 CP2/CP3。

    ### 第二阶段迭代进度（双轨道并行）
| 迭代 | 状态 | 开始时间 | 完成时间 | A1-Main | A2 | B | 汇合验证 |
|------|------|----------|----------|---------|-----|-----|---------|
| 迭代一：骨架搭建 | ⬜ 未开始 | - | - | ⬜ | ⬜ | ⬜ | ⬜ |
| 迭代二：策略完善 | ⬜ 未开始 | - | - | ⬜ | ⬜ | ⬜ | ⬜ |
| 迭代三：规格完整 | ⬜ 未开始 | - | - | ⬜ | ⬜ | ⬜ | ⬜ |
    
    ## 任务清单
    
    ### 当前任务
    - [ ] {当前正在进行或待开始的任务}
    
    ### 待完成任务
    - [ ] {按优先级排列的待办任务}
    
    ### 已完成任务
    - [x] {已完成的任务，按时间倒序}
    
    ## 交付件记录
    > 使用绝对路径记录各阶段交付件，便于任务中断后快速定位文件
    
    - 需求文档：`{绝对路径}/{算子仓}/{子类别}/{算子名称}/docs/REQUIREMENTS.md`
    - 详细设计：`{绝对路径}/{算子仓}/{子类别}/{算子名称}/docs/DESIGN.md`
    - 方案评审：`{绝对路径}/{算子仓}/{子类别}/{算子名称}/docs/DESIGN_REVIEW.md`
    - 测试设计：`{绝对路径}/{算子仓}/{子类别}/{算子名称}/docs/TEST.md`
    - 黑盒用例：`{绝对路径}/{算子仓}/{子类别}/{算子名称}/tests/st/testcases/`
    - 黑盒覆盖账本：`{绝对路径}/{算子仓}/{子类别}/{算子名称}/tests/st/case_coverage.md`
    - 黑盒 manifest：`{绝对路径}/{算子仓}/{子类别}/{算子名称}/tests/st/case_manifest.json`
    - 黑盒 provenance：`{绝对路径}/{算子仓}/{子类别}/{算子名称}/tests/st/design/provenance.json`
    - 黑盒开发期执行证据：`{绝对路径}/{算子仓}/{子类别}/{算子名称}/tests/st/results/st_dev_result.json`
    - 黑盒真实执行证据：`{绝对路径}/{算子仓}/{子类别}/{算子名称}/tests/st/results/st_real_result.json`
    - ST测试代码：`{绝对路径}/{算子仓}/{子类别}/{算子名称}/tests/`
    - UT测试代码：`{绝对路径}/{算子仓}/{子类别}/{算子名称}/tests/ut/`
    - 白盒测试目录：`{绝对路径}/{算子仓}/{子类别}/{算子名称}/tests/whitebox/`
    - 白盒用例：`{绝对路径}/{算子仓}/{子类别}/{算子名称}/tests/whitebox/cases.json`
    - 白盒覆盖报告：`{绝对路径}/{算子仓}/{子类别}/{算子名称}/tests/whitebox/coverage_report.json`
    - 白盒 pytest 收集证据：`{绝对路径}/{算子仓}/{子类别}/{算子名称}/tests/whitebox/results/pytest_collect.json`
    - 白盒 pytest 执行证据：`{绝对路径}/{算子仓}/{子类别}/{算子名称}/tests/whitebox/results/pytest_result.json`
    - 白盒 provenance：`{绝对路径}/{算子仓}/{子类别}/{算子名称}/tests/whitebox/provenance.json`
    - 迭代三基础验收报告：`{绝对路径}/{算子仓}/{子类别}/{算子名称}/tests/reports/iter3-acceptance-report.md`
    - 测试分支汇合执行报告：`{绝对路径}/{算子仓}/{子类别}/{算子名称}/tests/reports/test-branches-merge-exec-report.md`
    - 流程 provenance 汇总：`{绝对路径}/{算子仓}/{子类别}/{算子名称}/tests/reports/process_provenance.json`
    - 测试分支证据索引：`{绝对路径}/{算子仓}/{子类别}/{算子名称}/tests/reports/evidence_index.json`
    - 工作流事件链：`{绝对路径}/{算子仓}/{子类别}/{算子名称}/tests/reports/workflow_trace.jsonl`
    - 外部观察 audit log：`/tmp/ops-registry-observer/{operator_name}.audit.jsonl`
    - CP2 状态验证输出：`python3 plugins-official/ops-registry-invoke/workflow/resources/validate-workflow-state.py {算子目录} --stage cp2 --require-trace --observer-audit-log /tmp/ops-registry-observer/{operator_name}.audit.jsonl` 的 `STATUS: PASSED`
    - CP3 状态验证输出：`python3 plugins-official/ops-registry-invoke/workflow/resources/validate-workflow-state.py {算子目录} --stage cp3 --require-trace --observer-audit-log /tmp/ops-registry-observer/{operator_name}.audit.jsonl` 的 `STATUS: PASSED`
    
    ## 场景恢复信息
    
    ### 恢复检查点
    | 项目 | 内容 | 用途 |
    |------|------|------|
    | **中断时的迭代** | {如：迭代一} | 快速定位当前迭代 |
    | **中断时的轨道** | {如：A1-Main / A2 / B} | 快速定位当前轨道 |
    | **中断时的任务** | {如：Kernel实现} | 快速定位当前任务 |
    | **待解决问题** | {如有} | 中断时未解决的问题 |
    
    ### 自动恢复提示
    > **主 Agent 读取到此日志时**：
    > 1. 检查 `中断时的阶段`、`中断时的轨道` 和 `中断时的任务`
    > 2. **必须调用对应 subagent 继续执行**（禁止直接执行开发任务）
    > 3. 子代理映射见 task-prompts.md#任务恢复映射表
    > 4. 如有 `待解决问题`，优先处理
    > 5. 恢复到 CP2/CP3 附近时，必须先核对“确认点门禁记录”的证据文件；日志写了“待 CP3”但缺少白盒或测试分支汇合报告时，继续补齐流程，不得询问 CP3
    
    ---
    
## 开发记录

> **记录原则**：只记结论，不记过程
> - 正常进展：1-2 行摘要
> - 问题解决：1 行摘要 + 链接到 `./issues/issue_{YYYYMMDD}_{关键词}_序号.md`（如 `issue_20260403_opbuild-dt-float16_01.md`）
> - 代码片段：不放日志，放 commit 或设计文档
> - 测试结果：不放日志，放 `./tests/reports/` 目录

### {YYYY-MM-DD}
    **当前阶段**：{阶段名称}
    **当前任务**：{任务描述}
    
    #### 完成的工作
    - {具体完成的工作项，1-2 行}
    
    #### 问题解决（如有）
    - {问题摘要} → {解决方案摘要} [issue_{YYYYMMDD}_{关键词}_序号.md](./issues/issue_{YYYYMMDD}_{关键词}_序号.md)
    - 简单问题直接写：{问题摘要} → {解决方案}（无需 issue）

    > 注：同日多个问题使用 `_01`、`_02` 序号后缀，如 `issue_20260403_opbuild-dt-float16_01.md`
    
    #### 关键决策
    - {关键决策，1 行}
    
    #### Git 记录
    - commit: {hash 前8位} - {message} | tag: {tag名称，无则写"-"}
    
    #### 下一步计划
    - {下一步计划}
    
    ---
    
    ### {历史记录按时间倒序}
    ...
