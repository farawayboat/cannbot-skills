---
name: ascendc-ut-develop
description: Ascend C 算子 UT 开发与覆盖率增强，支持 ops-math/ops-nn/ops-transformer/ops-cv。**主动触发场景**：用户提及"UT"、"单元测试"、"覆盖率"、"测试用例"、"未覆盖代码"、"测试补充"、"提升覆盖率"等关键词时自动触发。当需要生成 UT、补充测试用例、提升覆盖率、分析未覆盖代码时使用。注意：ST 测试不适用。
---

# AscendC 算子 UT 开发

## 入口参数

| 参数名 | 含义 | 取值约束 | 初值推断 |
|-------|------|---------|---------|
| op_name | 算子名 | 采用下划线命名法 | 驼峰命名自动转换，无法推断时询问 |
| repo_type | 仓库类型 | 枚举值["ops-math", "ops-nn", "ops-transformer", "ops-cv", "others"] | 根据工作目录推断，无法推断时询问 |
| arch_type | 芯片架构 | 枚举值["arch20", "arch32", "arch35", "all"] | 用户没有提及则默认为"all" |
| test_model | 测试模块 | 枚举值["opapi", "ophost", "opkernel", "all"] | 用户没有提及则默认为"all" |

**格式约定**：整个 skill 里的所有文档中，入口参数使用 `${参数名}` 标记，需替换为真实值后再理解。

---

## 前置步骤

> - ⚠️ **这是强制步骤，必须在开始执行主流程前完成！**
> - ⚠️ **此步骤完成前，禁止阅读任何 references/ 目录下的文档和当前工作目录下的文件！**
> - ⚠️ **子步骤必须逐一执行，不允许同时执行或跳步！**

### 1 目标对齐

根据"初值推断"规则，尝试获取所有入口参数的值（仅根据已有上下文简单推断，**不阅读具体代码和子目录**），然后：

**立即**使用 `question` 工具，向用户确认入口参数是否正确，问卷内容使用 `assets/workflow/get_param.json`，在推断出的选项的 `label` 后加上 "【推荐】"，**除此之外不得有任何修改**

收到用户答复后，根据变量的"含义"理解用户真实需求

### 2 任务规划

**立即**使用 `todowrite` 工具创建 Todos，内容使用 `assets/workflow/todo.json`，**不允许进行任何修改**

### 3 工作准备

创建 `.opencode/cannbot_${op_name}` 目录，**本任务中所有中间文件都必须存放在该目录下**：

```bash
mkdir -p .opencode/cannbot_${op_name}
```

**立即**将入口参数存储在中间目录下的 `params.json` 中

---

## `task` 工具使用规则

### 何时使用

- skill 中明确注明`【🤖 SubAgent】`时
- 需要多轮调试、迭代，可能会污染上下文时

### 任务下发规则

⚠️ **调用子 Agent 时，必须遵守以下规则：**

1. 下发任务前，先下发 Agent 身份信息 `assets/subtask/subagent.md`
2. 在 prompt 中明确提供 `params.json` 的绝对路径
3. 在 prompt 中明确提供中间目录的绝对路径
4. **传递已准备信息**：将主流程已收集的信息直接传递给子 Agent
5. **参考文件以绝对路径提供**：
   - 模板中的相对路径（如 `./references/xxx.md`）在下发任务时必须替换为绝对路径
   - references 目录：`{skill_base_path}/references/`
   - assets 目录：`{skill_base_path}/assets/`
   - **skill_base_path 会根据运行环境动态确定**，下发任务时需查询 skill 的 location 属性获取

---

## 主流程

### 流程执行规则

1. **严格顺序执行**：必须按照 Step 1 → Step 2 → Step 3 → ... 的顺序执行，不得跳过或乱序
2. **禁止提前阅读**：**在执行到某个步骤前，绝对禁止阅读该步骤的文档！**
3. **即时更新进度**：每完成或跳过一个子步骤，**立即**使用 `todowrite` 工具更新 TODO.md，将其标记为 `[x]`

## 主流程链接

[Step 1](./references/workflow/step1.md)
[Step 2](./references/workflow/step2.md)
[Step 3](./references/workflow/step3.md)
[Step 4](./references/workflow/step4.md)
[Step 5](./references/workflow/step5.md)
