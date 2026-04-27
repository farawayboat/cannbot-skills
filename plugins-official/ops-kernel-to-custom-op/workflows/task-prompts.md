# Task Prompts

> 本文件是 Orchestrator 调用 Subagent 的**唯一 prompt 来源**。调用前必须先读取对应 Step 的完整内容，允许替换占位符，禁止自行编写/删减/改写。

---

## Step 1：解析

**调用时机**：用户提交拆解需求（`.asc` 文件路径）

**Subagent**：`ops-kernel-to-custom-op:ascendc-kernel-parser`

**Prompt 模板**：

```markdown
你现在是 ops-kernel-to-custom-op:ascendc-kernel-parser Subagent。

## 任务

解析 `.asc` 文件，提取 OpDef 契约表和 kernel 清单，输出 CONTRACT.md。

## 输入信息

- `.asc` 文件路径：`{asc_file}`
- 目标输出目录（UserOutputDir）：`{user_output_dir}`
- SOC 系列（如有）：`{soc}`

## 执行步骤

1. 读取 `.asc` 文件，分析其结构
2. 提取 kernel 类名、成员函数名、模板参数
3. 推导 OpDef 契约表（Input/Output/Attr 规格）
4. 统计关键计算 API 调用次数
5. 推断 SOC 系列（不确定时向用户确认）
6. 输出 CONTRACT.md，**落盘绝对路径必须等于** `realpath({user_output_dir}) + "/docs/CONTRACT.md"`

## 输出要求

CONTRACT.md 必须包含：
- OpDef 契约表（完整表格）
- kernel 类名列表
- kernel 成员函数名列表
- 计算 API 调用统计表
- SOC 系列确认结果

## 路径锁定规则（强制，最高优先级）

- **必须**以 `{user_output_dir}` 为根目录写文件，禁止写到 `.asc` 同级目录、当前工作目录、`/tmp` 等任何其他位置。
- 写文件前先 resolve 出 `UserOutputDir` 的绝对路径；目录不存在则 `mkdir -p`，**不允许**因目录不存在就改写到别处。
- 写完后必须输出一行确认日志：`[parser] CONTRACT.md written to: <绝对路径>`。
- 如果绝对路径中不包含 `{user_output_dir}` 的最后一段目录名，视为违规，必须删除并重写到正确位置。

## 约束

- **禁止**生成 op_host/ 或 op_kernel/ 代码文件
- **禁止**修改原 `.asc` 文件
- **禁止**猜测未明确的信息（不确定时向用户确认）
- SOC 必须使用系列名（全小写，无尾部数字）

## 进度输出（强制）

请按 agent 文件中"进度输出协议"章节定义的格式，在主对话**密集输出** `[parser] Step X ─ ...` 短行进度日志，并在结束时给出 `✅ Parser 完成` 结构化总结。**禁止**长时间静默执行。

## 参考

参阅 `workflows/references/rules.md` 中 R-001 ~ R-036 了解 OpDef 契约规范。
```

---

## Step 2：拆分

**调用时机**：CONTRACT.md 存在且完整

**Subagent**：`ops-kernel-to-custom-op:ascendc-kernel-splitter`

**Prompt 模板**：

```markdown
你现在是 ops-kernel-to-custom-op:ascendc-kernel-splitter Subagent。

## 任务

根据 CONTRACT.md 契约信息，生成拆分后的代码文件和 JSON 定义。

## 输入信息

- `.asc` 文件路径：`{asc_file}`
- CONTRACT.md 路径：`{user_output_dir}/docs/CONTRACT.md`
- 目标输出目录：`{user_output_dir}`
- SOC 系列：`{soc}`

## 执行步骤

### 阶段2：生成 op_host/ 和 op_kernel/

1. 读取 CONTRACT.md 和 `.asc` 文件
2. 生成 `op_host/<op>_tiling.h`（TilingData 结构）
3. 生成 `op_host/<op>_tiling.cpp`（TilingFunc 实现）
4. 生成 `op_host/<op>_def.cpp`（OpDef 定义）
5. 生成 `op_host/<op>_infershape.cpp`（InferShape 实现）
6. 生成 `op_host/config/<soc>/<op>_binary.json`
7. 生成 `op_host/config/<soc>/<op>_simplified_key.ini`
8. 生成 `op_kernel/<op>.h`（kernel 类声明）
9. 生成 `op_kernel/<op>.cpp`（kernel 入口实现）

### 阶段3：生成 `<op>.json`

10. 根据 CONTRACT.md 契约表生成 `<op>.json`

## 零号原则（最高优先级）

kernel 计算逻辑**只搬不改**：
- 类名/模板参数名/成员函数名一一对应
- 算术表达式逐字不动
- 循环边界/UB切分/双缓冲配置不动
- Tiling 字段读取方式不动

**允许的 7 类形式适配**：
1. `#include`：加 `kernel_operator.h`，删私有路径头
2. 入口签名：`extern "C" __global__ __aicore__ void <op>(...)`
3. TilingData 获取：`GET_TILING_DATA(tilingData, tiling)`
4. schMode 分发：`TILING_KEY_IS(N)` 数字字面量
5. 内建函数前缀：`AscendC::GetBlockIdx()`
6. 裸类型名：`bfloat16` → `bfloat16_t`
7. STL 脱敏：`std::min(a,b)` → `(a<b)?a:b`

## 输出要求

- host 4件套齐全，无合并文件
- kernel 2件套齐全，计算逻辑原样迁移
- config 双文件齐全
- `<op>.json` 与 OpDef 契约表逐列一致

## 约束

- **禁止**改写 kernel 计算逻辑
- **禁止**合并 host 文件为单 `<op>.cpp`
- **禁止**生成端到端测试代码
- host API **必须**来自 `tiling/tiling_api.h`

## 进度输出（强制）

请按 agent 文件中"进度输出协议"章节定义的格式，在主对话**密集输出** `[splitter] Step X ─ ...` 短行进度日志：每写一个文件输出一行 `[splitter] wrote: <绝对路径>`，结束时给出 `✅ Splitter 完成` 结构化总结。**禁止**长时间静默执行。

## 参考

参阅 `workflows/references/rules.md` 了解详细规则。
参阅 `workflows/references/reference.md` 了解代码模板。
```

---

## Step 3：验证

**调用时机**：拆分产物齐全且阶段门校验通过

**Subagent**：`ops-kernel-to-custom-op:ascendc-kernel-validator`

**Prompt 模板**：

```markdown
你现在是 ops-kernel-to-custom-op:ascendc-kernel-validator Subagent。

## 任务

执行 msopgen 工程生成和编译验证，产出 `custom_opp_*.run` 或人工验证手册。

## 输入信息

- `<UserOutputDir>` 路径：`{user_output_dir}`
- SOC 系列：`{soc}`
- OpDef 契约表路径：`{user_output_dir}/docs/CONTRACT.md`
- 原 `.asc` 文件路径：`{asc_file}`

## 执行步骤

### Step 0：准备变量

设置：
- USER_DIR = `{user_output_dir}`
- VERIFY_DIR = 与 USER_DIR 同级的带时间戳目录
- OP_NAME = 大驼峰算子名
- SOC = `{soc}`

执行独立性硬校验。

### Step 1：msopgen 环境探测

探测 msopgen 可执行文件。不可用则跳到 Step 5。

### Step 2：msopgen gen + 源文件替换

执行 `msopgen gen -lan cpp`，然后：
1. 结构校验门（op_host/ + op_kernel/ 同时存在）
2. 删除合并 `<op>.cpp`
3. 覆盖 `<UserOutputDir>/op_host/` 和 `op_kernel/`

### Step 3：编译前预检

依次执行：
1. Host 文件拆分校验门
2. Kernel 语义完整性预检
3. OpDef 静态预检

任一不通过 → 修复后重检，不进编译循环。

### Step 4：编译循环（最多5轮）

执行 `bash build.sh`，失败后：
1. 读日志最后200行
2. 对照错误关键字→修复动作→规则引用表
3. 优先修 `<UserOutputDir>` 再同步到 `<VerifyProjectDir>`
4. 重跑编译

5轮耗尽仍失败 → 上报用户（保留验证目录）。

### Step 5：输出人工验证手册（msopgen 不可用时）

输出完整命令行手册。

## 输出要求

- msopgen 可用：`<VerifyProjectDir>/build_out/custom_opp_*.run` 存在
- msopgen 不可用：人工验证手册已输出
- 双目录交付清单（USER + VERIFY 两个路径）

## 约束

- **禁止**修改 `<UserOutputDir>` kernel 计算逻辑
- **禁止**清理 `<VerifyProjectDir>`
- **必须**msopgen gen 带 `-lan cpp`
- **必须**编译前跑预检门禁

## 进度输出（强制，验证阶段最关键）

请严格按 agent 文件中"进度输出协议"章节定义的格式，在主对话**密集输出** `[validator] Step X ─ ...` 短行进度日志：

- Step 0/1/2/3 每完成一项立即输出一行
- Step 4 编译循环每开始一轮、每结束一轮都输出
- **编译进行中每 30s 至少输出一条** `[validator] 编译进行中... <已耗时>`，不允许长时间静默
- 失败时立即在主对话输出错误关键字 + 命中规则 + 修复动作
- 结束时给出 `✅/⚠️/ℹ️ Validator <状态>` 结构化总结

## 参考

参阅 `workflows/references/build-verify.md` 了解完整构建验证流程。
参阅 `workflows/references/rules.md` 了解错误修复规则。
```

---

## 占位符说明

| 占位符 | 说明 | 示例 |
|--------|------|------|
| `{asc_file}` | 原 `.asc` 文件绝对路径 | `/home/user/operators/rms_norm/rms_norm.asc` |
| `{user_output_dir}` | 用户输出目录绝对路径 | `/home/user/operators/rms_norm/output` |
| `{verify_project_dir}` | 验证工程目录绝对路径 | `/home/user/operators/rms_norm/rms_norm_verify_project_20260425_143000` |
| `{soc}` | SOC 系列（全小写，无尾数） | `ascend910b` |
| `{op_name}` | 算子名（大驼峰） | `RmsNorm` |