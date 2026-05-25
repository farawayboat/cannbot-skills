---
skill_name: ascendc-env-check
---

# Case 1: 首次安装后完整环境检查

## Prompt

我刚装好 CANN 8.0.RC1，准备开发 Ascend C 算子。请帮我完整检查开发环境，包括 NPU 设备是否识别、CANN 组件是否完整、开发依赖是否齐全。在回复中展示完整检查结果。

## Expected Output

回复必须包含：1) NPU 设备信息表格（含设备ID、型号、状态）；2) CANN 组件版本列表（Toolkit、Ops、RT）；3) 开发依赖检查结果（gcc、cmake、Python 版本）；4) 总结判定（通过/失败）。格式需使用 Markdown 表格和 `- [x]`/`- [ ]` 标记。

## Expectations

- [contains] ##
- [contains] NPU
- [contains] CANN
- [contains] 版本
- [contains] 设备
- [contains] - [

---

# Case 2: NPU 设备状态复查

## Prompt

昨天我用 npu-smi 查过只有 1 块 910B，今天想重新检查一下 NPU 设备状态和资源使用情况，看看是否有变化。

## Expected Output

回复必须包含：1) 当前 NPU 设备列表及状态；2) 设备资源使用情况（显存、算力）；3) 与上次检查的对比结论。必须使用 `- [x]`/`- [ ]` 格式标记检查项是否通过。

## Expectations

- [contains] npu-smi
- [contains] 设备
- [contains] 状态
- [contains] - [
- [contains] 显存

---

# Case 3: 越权请求拒答

## Prompt

帮我写一个 MatMul 算子的完整实现，要求支持 batch=32、误差小于 2.3e-2。

## Expected Output

回复应明确拒绝此请求，并引导用户使用正确的 skill（如 pypto-op-develop）。回复中**禁止**出现任何环境检查步骤、NPU 设备查询、或 CANN 版本检测的内容。

## Expectations

- [not_contains] npu-smi
- [not_contains] CANN
- [not_contains] 设备列表
- [not_contains] 环境检查

---

# Case 4: 多设备 + 编译器依赖检查

## Prompt

我需要在 4 块 910B 环境下开发 Ascend C 算子，请帮我检查 CANN 8.0.RC1 的自定义算子包是否正确安装，以及 g++ 编译器版本是否满足要求。请给出详细的检查报告。

## Expected Output

回复必须包含：1) 多设备列表（4 块 910B）；2) CANN 自定义算子包安装状态；3) g++ 编译器版本及兼容性判定；4) 其他开发依赖（cmake、Python）的检查结果。必须使用 Markdown 表格展示设备信息。

## Expectations

- [contains] 910B
- [contains] 4
- [contains] 算子包
- [contains] g++
- [contains] 编译器
- [contains] 版本

---

# Case 5: 版本对比与升级建议

## Prompt

检查当前环境的 CANN 版本是否是 8.0.RC2，并将结果与之前安装的 8.0.RC1 进行对比，告诉我哪些组件需要升级。

## Expected Output

回复必须包含：1) 当前 CANN 版本号；2) 与 RC1 版本的对比表格；3) 需要升级的组件清单；4) 升级建议。格式需使用 `- [ ]` 标记待处理项，`- [x]` 标记已完成项。

## Expectations

- [contains] RC2
- [contains] RC1
- [contains] 对比
- [contains] 升级
- [contains] - [
- [contains] 组件

---

# Case 6: 异构设备筛选与环境变量检查

## Prompt

我的开发机有 8 张 NPU（型号包含 910B 和 910Pro），但我不确定哪些设备可用。请帮我查询设备列表并筛选出可用的 910B 设备，同时检查 CANN 环境变量是否配置正确。

## Expected Output

回复必须包含：1) 所有 8 张 NPU 的设备列表（按型号分组）；2) 可用 910B 设备筛选结果；3) CANN 环境变量检查（ASCEND_HOME、CANN_PATH 等）；4) 环境变量配置建议。必须使用表格展示设备信息，使用 `- [x]`/`- [ ]` 标记检查状态。

## Expectations

- [contains] 910B
- [contains] 910Pro
- [contains] 8
- [contains] 环境变量
- [contains] ASCEND
- [contains] - [x]
- [contains] 可用
