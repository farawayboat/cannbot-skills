║                              TEAMS（应用编排层）                                     ║
  ╠══════════════════════════════════════════════════════════════════════════════════════╣
  ║                                                                                      ║
  ║  ┌─────────────────────────┐  ┌─────────────────────────┐  ┌──────────────────────┐ ║
  ║  │ ascendc-kernel-dev-team │  │ ascendc-ops-dev-team    │  │ ascendc-review-team  │ ║
  ║  │ (primary)               │  │ (primary)               │  │ (primary)            │ ║
  ║  │                         │  │                         │  │                      │ ║
  ║  │ 自有 skills:            │  │ 自有 skills:            │  │ 自有 skills:         │ ║
  ║  │  · kernel-launch-tmpl   │  │  · docs-search          │  │  · code-review       │ ║
  ║  │  · docs-search          │  │  · kernel-launch-tmpl   │  │                      │ ║
  ║  │  · api-best-practices   │  │                         │  │                      │ ║
  ║  │  · npu-arch             │  │                         │  │                      │ ║
  ║  │  · precision-debug      │  │                         │  │                      │ ║
  ║  │  · tiling-design        │  │                         │  │                      │ ║
  ║  │  · env-check            │  │                         │  │                      │ ║
  ║  └───┬─────┬─────┬────────┘  └──┬────┬────┬────┬──────┘  └──────────┬───────────┘ ║
  ║      │     │     │              │    │    │    │                     │             ║
  ╚══════╪═════╪═════╪══════════════╪════╪════╪════╪═════════════════════╪═════════════╝
         │     │     │              │    │    │    │                     │
         ▼     ▼     ▼              ▼    ▼    ▼    ▼                     ▼
  ╔══════════════════════════════════════════════════════════════════════════════════════╗
  ║                              AGENTS（角色执行层）                                    ║
  ╠══════════════════════════════════════════════════════════════════════════════════════╣
  ║                                                                                      ║
  ║  ┌───────────────────┐ ┌───────────────────┐ ┌───────────────────┐                  ║
  ║  │ kernel-architect  │ │ kernel-developer  │ │ kernel-reviewer   │                  ║
  ║  │ (subagent)        │ │ (subagent)        │ │ (subagent)        │                  ║
  ║  │                   │ │                   │ │                   │                  ║
  ║  │ skills:           │ │ skills:           │ │ skills:           │                  ║
  ║  │  · tiling-design  │ │  · env-check      │ │  · docs-search    │                  ║
  ║  │  · npu-arch       │ │  · api-best-prac  │ │  · profiling-onb  │                  ║
  ║  │  · api-best-prac  │ │  · docs-search    │ │  · precision-std  │                  ║
  ║  │  · precision-std  │ │  · precision-dbg  │ │                   │                  ║
  ║  │  · docs-search    │ │  · profiling-onb  │ │                   │                  ║
  ║  └───────────────────┘ └───────────────────┘ └───────────────────┘                  ║
  ║                                                                                      ║
  ║  ┌───────────────────┐ ┌───────────────────┐ ┌───────────────────┐ ┌──────────────┐ ║
  ║  │ ops-architect     │ │ ops-developer     │ │ ops-tester        │ │ ops-reviewer  │ ║
  ║  │ (subagent)        │ │ (subagent)        │ │ (subagent)        │ │ (subagent)   │ ║
  ║  │                   │ │                   │ │                   │ │              │ ║
  ║  │ skills:           │ │ skills:           │ │ skills:           │ │ skills:      │ ║
  ║  │  · npu-arch       │ │  · tiling-design  │ │  · st-design      │ │ · code-review│ ║
  ║  │  · env-check      │ │  · ut-develop     │ │  · custom-op-tmpl │ │              │ ║
  ║  │  · tiling-design  │ │  · runtime-debug  │ │                   │ │              │ ║
  ║  │  · custom-op-tmpl │ │  · precision-dbg  │ │                   │ │              │ ║
  ║  │  · docs-write     │ │  · perf-analysis  │ │                   │ │              │ ║
  ║  │                   │ │  · custom-op-tmpl │ │                   │ │              │ ║
  ║  │                   │ │  · kernel-launch  │ │                   │ │              │ ║
  ║  └───────────────────┘ └───────────────────┘ └───────────────────┘ └──────────────┘ ║
  ║                                                                                      ║
  ╚══════════════════════════════════════════════════════════════════════════════════════╝
         │ │ │ │ │ │ │ │ │ │ │ │ │ │ │ │ │ │ │ │ │ │ │ │ │ │ │ │ │ │
         ▼ ▼ ▼ ▼ ▼ ▼ ▼ ▼ ▼ ▼ ▼ ▼ ▼ ▼ ▼ ▼ ▼ ▼ ▼ ▼ ▼ ▼ ▼ ▼ ▼ ▼ ▼ ▼ ▼ ▼
  ╔══════════════════════════════════════════════════════════════════════════════════════╗
  ║                              SKILLS（知识能力层）                                    ║
  ╠══════════════════════════════════════════════════════════════════════════════════════╣
  ║                                                                                      ║
  ║  ┌─ 知识库类 ──────────────────────────────────────────────────────────────────────┐ ║
  ║  │  ascendc-npu-arch          NPU架构知识        ← kernel-arch, ops-arch          │ ║
  ║  │  ascendc-tiling-design     Tiling设计指南      ← kernel-arch, ops-arch, ops-dev │ ║
  ║  │  ascendc-api-best-prac     API最佳实践        ← kernel-arch, kernel-dev         │ ║
  ║  │  ascendc-precision-std     精度标准           ← kernel-arch, kernel-rev         │ ║
  ║  │  ascendc-docs-search       文档索引           ← kernel-arch/dev/rev, ops-dev    │ ║
  ║  │  ascendc-docs-write        文档写作模板        ← ops-arch                       │ ║
  ║  └─────────────────────────────────────────────────────────────────────────────────┘ ║
  ║                                                                                      ║
  ║  ┌─ 工程模板类 ────────────────────────────────────────────────────────────────────┐ ║
  ║  │  ascendc-custom-op-tmpl    自定义算子工程模板   ← ops-arch, ops-dev, ops-tester  │ ║
  ║  │  ascendc-kernel-launch     Kernel直调工程模板   ← ops-dev, kernel-dev-team       │ ║
  ║  └─────────────────────────────────────────────────────────────────────────────────┘ ║
  ║                                                                                      ║
  ║  ┌─ 调试与测试类 ──────────────────────────────────────────────────────────────────┐ ║
  ║  │  ascendc-precision-debug   精度调试           ← kernel-dev, ops-dev             │ ║
  ║  │  ascendc-runtime-debug     运行时错误调试      ← ops-dev                        │ ║
  ║  │  ascendc-perf-analysis     性能分析           ← ops-dev                         │ ║
  ║  │  cann-profiling-onboard    上板性能采集        ← kernel-dev, kernel-rev          │ ║
  ║  │  cann-simulator            CANN仿真器         ← (独立使用)                      │ ║
  ║  └─────────────────────────────────────────────────────────────────────────────────┘ ║
  ║                                                                                      ║
  ║  ┌─ 测试开发类 ────────────────────────────────────────────────────────────────────┐ ║
  ║  │  ascendc-st-design         ST测试设计         ← ops-tester                      │ ║
  ║  │  ascendc-ut-develop        UT开发             ← ops-dev                         │ ║
  ║  │  ascendc-code-review       代码检视规则        ← ops-reviewer, review-team       │ ║
  ║  └─────────────────────────────────────────────────────────────────────────────────┘ ║
  ║                                                                                      ║
  ║  ┌─ 工具辅助类 ────────────────────────────────────────────────────────────────────┐ ║
  ║  │  ascendc-env-check         环境检查           ← kernel-dev, ops-arch            │ ║
  ║  │  ascendc-task-focus        任务聚焦           ← (独立使用)                      │ ║
  ║  │  session-archive           会话归档           ← (独立使用)                      │ ║
  ║  └─────────────────────────────────────────────────────────────────────────────────┘ ║
  ║                                                                                      ║
  ╚══════════════════════════════════════════════════════════════════════════════════════╝