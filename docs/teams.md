# Agent Teams 配置

Agent Teams 用于定义开发流程，编排多个 Agent 协同工作。

## 示例

### operator-develop-agents - 规格驱动的算子开发流程

**位置**: `examples/operator-develop-agents/`

**核心理念**: Spec-driven Development（规格驱动开发）

**核心原则**:
1. **测试驱动开发（TDD）** - 先开发测试用例，再实现算子代码
2. **分阶段渐进开发** - 从最简单模板开始，按顺序完成每个阶段
3. **每阶段必须验证** - 每个阶段完成后必须通过验证才能进入下一阶段
4. **严格遵循设计方案** - 设计方案确定后不允许自行修改
5. **严格遵循测试方案** - 测试方案确定后不允许自行修改

**四阶段工作流**:
1. **设计阶段** - 需求分析 → 方案设计 → 测试设计
2. **开发阶段** - 双轨道并行（算子代码开发 + ST用例开发）
3. **验收阶段** - 精度验收 → 性能验收
4. **上库阶段** - 代码检视 → 开发总结

**协作特点**:
- Primary Agent 负责流程控制和用户交互
- Subagent 负责具体执行（架构师、开发者、测试工程师、代码检视员）
- 包含4个检查点（CP1-CP4）让用户确认关键决策

## 目录结构

**当前结构**:
- `examples/kernel-develop-agents/` - Kernel 开发 Agent 示例
- `examples/operator-develop-agents/` - 算子开发 Agent 示例

**可选方案**:
1. 维持现状 - teams 留在 examples/
2. 独立目录 - 创建 teams/ 目录专门存放团队配置

## 待办事项

- [ ] 确定 teams 目录结构（examples/ vs teams/）
