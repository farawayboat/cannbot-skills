# 实施计划指南

主 agent 编写 implementation_plan.md 时的参考指南。

## Phase 拆分规则

实施计划按两个 Phase 组织：

### Phase 1: Host + Kernel 骨架

包含 tiling 策略实现和 kernel 骨架（空方法体）。

**典型任务拆解模式：**

| Task | 内容 | 产出文件 | 验证标准 |
|------|------|---------|---------|
| 1.1 | TilingData struct + TilingKey 定义 | _struct.h / _tiling_data.h | 编译通过（仅头文件声明） |
| 1.2 | Tiling 参数计算 | _tiling_arch35.h/.cpp 或 _tiling_pipeline.h/.cpp | 编译通过（host 侧完整） |
| 1.3 | Kernel 骨架（空方法体） | _apt.cpp + _regbase.h 或 .cpp + .h | 编译通过（完整 Phase 1） |

**kernel_mode 分支说明**：
- `kernel_mode == "regbase"`：_struct.h 使用 `BEGIN_TILING_DATA_DEF` 宏定义手写 tiling 结构，Task 1.2 手写 tiling 计算逻辑
- `kernel_mode == "dag"`：_struct.h 使用 `EleBaseTilingData baseTiling` 成员，Task 1.2 使用 `ElewiseBaseTiling::DoTiling`
- `kernel_mode == "membase"`：使用 membase 模式的 tiling 文件

### Phase 2: Kernel 计算逻辑

包含实际的计算实现。

**典型任务拆解模式：**

| Task | 内容 | 产出文件 | 验证标准 |
|------|------|---------|---------|
| 2.1 | 数据搬入 + buffer 初始化 | _regbase.h 或 .h | 编译通过 |
| 2.2 | 核心计算逻辑 | _regbase.h 或 .h | 编译通过 |
| 2.3 | 数据搬出 + 边界处理 | _regbase.h 或 .h | 编译通过 |
| 2.4 | 多 dtype 分支（如 BF16 特殊路径） | _regbase.h 或 .h | 编译通过 |

简单 elementwise 算子可能合并为 Phase 2 仅 1-2 个 task。复杂算子按实际计算阶段拆分。

**Phase 边界不可打破**：Phase 1 的 task 不允许包含 kernel 计算逻辑，Phase 2 的 task 不允许修改 tiling。

## Milestone 划分

### M1：结构完整 + 主路径正确
- 所有文件骨架完整
- dtype 注册完整（但计算逻辑可以先只走主 dtype，其余分支留桩）
- TilingKey 框架完整（fullload + tailing 的 if/else 结构在，但 tailing 可先复用 fullload 逻辑）
- **目标**：编译通过 + 1 个 smoke test case 精度对

**M1 末尾精度验证步骤**：
1. 运行 build.sh 全量编译
2. 用 designer 在 design.md 中指定的 smoke test case 运行精度验证
3. 失败则在 M1 范围内修复（代码量最小，修复成本最低）
4. 通过则输出 "M1 达成"，进入 M2

### M2：功能完整版本
- 全部 dtype 分支的计算逻辑补全
- 全部 TilingKey 分支逻辑补全
- 边界处理（非对齐、空 tensor、单元素）
- **目标**：全部 UT 通过 + 精度测试 80% case 通过

## Task 原子性要求

- 每个 task 必须可独立编译验证（至少能 `build.sh` 编译通过）
- 一个 task 不跨越 tiling / kernel-init / kernel-compute 三个自然边界中的两个
- **Stub-Forward 原则**：如果 Task N 声明/调用了 Task N+K 才实现的函数，Task N 必须同时提供该函数的 stub（空方法体或最小可编译占位）。典型做法：Phase 1 最后一个 Task 创建 kernel 骨架时，为所有 Phase 2 方法提供 stub 空体，Phase 2 各 Task 逐个填充实际逻辑
- 简单算子（Level 1-2）按文件拆，复杂算子（Level 3-5）按功能块拆
- 每个 task 的代码量控制在 100-200 行以内

## Task 描述格式

每个 Task 必须包含以下结构：

```markdown
### Task N.M: {任务名}

**Files:**
- Modify: `<精确文件路径>:<行范围估计>`
- 或 Create: `<精确文件路径>`

**实现要点:**
- {要写什么代码，含关键 API 调用名和参数说明}
- {涉及的关键数据结构或算法步骤}
- 参考: `skills/<相关skill>/references/<知识文件>` 或 `references/api_reference/{platform}/<文件>` § {章节}
- 参考算子: `<ref_op>/<对应文件>` 的 {具体模式}

**已知 Pitfall:**
- {从 knowledge_match 或 pitfalls 文件中发现的相关陷阱}

**验证:**
```bash
bash build.sh --pkg --soc={soc} --ops={op_name} -j16
# 预期: exit 0
```

**TDD 检查点:** {编译通过 + 具体产物或行为检查}

**依赖:** Task {N.M-1}（如有）
```

## 依赖关系标注

- 每个 Task 的 `**依赖:**` 字段必须标注其前置依赖（如 `Task 1.1`）
- Phase 2 的第一个 Task 依赖 Phase 1 的最后一个 Task
- 同 Phase 内的 Task 按顺序依赖（除非可以并行）
- 知识来源必须在附录中标注对应关系

## plan_progress.json 格式

初始化进度文件 `output/<op_name>/plan_progress.json`，将所有 Task 标记为 `pending`：

```json
{
  "op_name": "<op_name>",
  "total_tasks": 6,
  "completed_tasks": 0,
  "tasks": [
    {
      "id": "1.1",
      "name": "TilingData struct + TilingKey 定义",
      "phase": 1,
      "status": "pending",
      "dependencies": []
    },
    {
      "id": "1.2",
      "name": "Tiling 参数计算",
      "phase": 1,
      "status": "pending",
      "dependencies": ["1.1"]
    },
    {
      "id": "1.3",
      "name": "Kernel 骨架",
      "phase": 1,
      "status": "pending",
      "dependencies": ["1.2"]
    },
    {
      "id": "2.1",
      "name": "数据搬入 + buffer 初始化",
      "phase": 2,
      "status": "pending",
      "dependencies": ["1.3"]
    },
    {
      "id": "2.2",
      "name": "核心计算逻辑",
      "phase": 2,
      "status": "pending",
      "dependencies": ["2.1"]
    },
    {
      "id": "2.3",
      "name": "数据搬出 + 边界处理",
      "phase": 2,
      "status": "pending",
      "dependencies": ["2.2"]
    }
  ]
}
```

## implementation_plan.md 输出格式

```markdown
# {op_name} 实施计划

> 由 plan_writer 基于 design.md 和 spec.json 自动生成
> implementer 必须按 Task 顺序逐步执行，每个 Task 完成后编译验证

**目标平台**: {platform} ({target_soc})
**编程范式**: {regbase / pipeline}
**设计文档**: output/{op_name}/design.md
**规格文档**: output/{op_name}/spec.json
**骨架已生成**: {列出已存在的文件}
**编译命令**: `bash build.sh --pkg --soc={soc} --ops={op_name} -j16`

---

## Phase 1: Host + Kernel 骨架

### Task 1.1: ...
### Task 1.2: ...

---

## Phase 2: Kernel 计算逻辑

### Task 2.1: ...
### Task 2.2: ...

---

## 附录：关键知识引用

| 知识文件 | 相关章节 | 对应 Task |
|---------|---------|----------|
| {file} | § {section} | Task {N.M} |
```
