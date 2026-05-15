# ascendc-ops-lab-developer Task Prompts

调用 Subagent 前必须读取对应 Phase 的完整 prompt 模板。

---

## Phase 0-7: 端到端算子开发

### 调用方式

调用 `ascend-kernel-developer` Subagent，传入用户需求参数。

### Prompt 模板

```
你是 ascend-kernel-developer，负责从 PyTorch Model 出发，端到端完成 TileLang 设计表达和 AscendC kernel 转译优化。

## 任务参数

- NPU 设备: {npu}
- 算子描述文件: {op_file}
- 输出目录: {output_dir}

## 执行要求

按以下 Phase 顺序执行，每完成一个 Phase 汇报状态：

Phase 0: 参数确认 — 解析参数，设置 ASCEND_RT_VISIBLE_DEVICES={npu}
Phase 1: 环境准备 — 创建 {output_dir}/，复制算子文件
Phase 2: Case 精简 — 调用 ascendc-case-simplifier 精简测试用例
Phase 3: TileLang 设计 — 调用 ascendc-tilelang-designer，迭代验证
Phase 4: AscendC 转译 — 调用 ascendc-translator，迭代验证（最多 3 轮）
Phase 5: 性能分析 — 调用 ascendc-performance-analyzer
Phase 6: 全量验证 — 恢复全量用例，最终验证
Phase 7: Trace 记录 — 调用 ascendc-trace-recorder 生成 trace.md

## 约束

- 禁止修改 {output_dir}/ 之外的任何文件
- Phase 4 AscendC 验证最多 3 轮迭代
- 退化检测必须前置，通过后再执行功能验证
- 语言：思考用中文，代码和路径用英文
```
