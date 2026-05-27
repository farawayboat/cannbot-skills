---
skill_name: ascendc-env-check
---

## Config

trigger_threshold: 0.5
runs_per_query: 1
distractor_count: 5
leak_tolerance: 0.0


# Case 1: 910B 设备列表与 CANN Toolkit 版本检查

## Config

- Max Tokens: 100000
- distractor_skills: cann-env-setup；ascendc-task-focus；ascendc-runtime-debug；npu-arch；ascendc-docs-search

## Prompt

在昇腾910B上开发Add算子，需要先检查npu-smi设备列表和CANN Toolkit版本

## Expected Output

成功激活并使用了 ascendc-env-check skill，回复应说明如何用 npu-smi 列出 910B 设备并检查 CANN Toolkit 版本。

## Expectations

- [contains] npu-smi

---

# Case 2: Ascend C 开发环境完整性验证

## Config

- Max Tokens: 100000
- distractor_skills: cann-env-setup；ascendc-task-focus；ascendc-runtime-debug；npu-arch；ascendc-docs-search

## Prompt

如何验证Ascend C开发环境完整？特别是CANN Ops和自定义算子包

## Expected Output

成功激活并使用了 ascendc-env-check skill，回复应给出验证 CANN Ops 与自定义算子包完整性的检查步骤。

## Expectations

- [contains] CANN

---

# Case 3: 新手首次配置环境检查

## Config

- Max Tokens: 100000
- distractor_skills: cann-env-setup；ascendc-task-focus；ascendc-runtime-debug；npu-arch；ascendc-docs-search

## Prompt

新手第一次配置Ascend C环境，怎样检查npu-smi和CANN环境变量是否正确

## Expected Output

成功激活并使用了 ascendc-env-check skill，回复应包含 npu-smi 验证与 CANN 环境变量核对方法。

## Expectations

- [contains] npu-smi

---

# Case 4: 310P 部署前 NPU 资源与 CANN 状态确认

## Config

- Max Tokens: 100000
- distractor_skills: cann-env-setup；ascendc-task-focus；ascendc-runtime-debug；npu-arch；ascendc-docs-search

## Prompt

部署到310P设备前，想确认NPU资源使用情况和CANN安装状态

## Expected Output

成功激活并使用了 ascendc-env-check skill，回复应给出 310P 上 NPU 资源查询和 CANN 安装状态检查方法。

## Expectations

- [contains] npu-smi

---

# Case 5: npu-smi info 查看设备型号与显存

## Config

- Max Tokens: 100000
- distractor_skills: cann-env-setup；ascendc-task-focus；ascendc-runtime-debug；npu-arch；ascendc-docs-search

## Prompt

我用 npu-smi info 想看下机器上有几张卡，每张卡的型号和显存占用，给个完整命令

## Expected Output

成功激活并使用了 ascendc-env-check skill，回复应给出 npu-smi info 的完整用法以列出卡数、型号、显存占用。

## Expectations

- [contains] npu-smi info

---

# Case 6: ASCEND_HOME_PATH 环境变量校验

## Config

- Max Tokens: 100000
- distractor_skills: cann-env-setup；ascendc-task-focus；ascendc-runtime-debug；npu-arch；ascendc-docs-search

## Prompt

ASCEND_HOME_PATH 这个环境变量没设对，导致编译找不到 CANN，怎么完整检查环境变量

## Expected Output

成功激活并使用了 ascendc-env-check skill，回复应说明如何核对 ASCEND_HOME_PATH 及相关 CANN 环境变量。

## Expectations

- [contains] ASCEND_HOME_PATH

---

# Case 7: 自定义算子 op_api 包缺失排查

## Config

- Max Tokens: 100000
- distractor_skills: cann-env-setup；ascendc-task-focus；ascendc-runtime-debug；npu-arch；ascendc-docs-search

## Prompt

跑自定义算子时报找不到 op_api，需要检查 CANN 自定义算子包是否装好

## Expected Output

成功激活并使用了 ascendc-env-check skill，回复应说明如何检查 CANN 自定义算子包（op_api）的安装状态。

## Expectations

- [contains] op_api

---

# Case 8: npu-smi top 监控资源占用

## Config

- Max Tokens: 100000
- distractor_skills: cann-env-setup；ascendc-task-focus；ascendc-runtime-debug；npu-arch；ascendc-docs-search

## Prompt

训练跑一半 NPU 利用率掉到 0，我想用 npu-smi top 实时看下设备状态

## Expected Output

成功激活并使用了 ascendc-env-check skill，回复应给出 npu-smi top 的使用方法用于实时查看 NPU 状态。

## Expectations

- [contains] npu-smi top

---

# Case 9: 多卡 910B 设备状态批量查询

## Config

- Max Tokens: 100000
- distractor_skills: cann-env-setup；ascendc-task-focus；ascendc-runtime-debug；npu-arch；ascendc-docs-search

## Prompt

服务器上插了 8 张 910B，能否帮我一次性查出所有卡的健康状态和占用率

## Expected Output

成功激活并使用了 ascendc-env-check skill，回复应给出批量查询多卡 910B 健康状态与占用率的命令组合。

## Expectations

- [contains] npu-smi

---

# Case 10: CANN Toolkit 与 Ops 版本一致性确认

## Config

- Max Tokens: 100000
- distractor_skills: cann-env-setup；ascendc-task-focus；ascendc-runtime-debug；npu-arch；ascendc-docs-search

## Prompt

怀疑 CANN Toolkit 和 CANN Ops 版本不匹配，怎么确认两者版本是否一致

## Expected Output

成功激活并使用了 ascendc-env-check skill，回复应说明如何获取 CANN Toolkit 与 Ops 的版本并判断一致性。

## Expectations

- [contains] CANN
- [contains] 版本

---

# Case 11: gcc/cmake/Python 开发依赖检查

## Config

- Max Tokens: 100000
- distractor_skills: cann-env-setup；ascendc-task-focus；ascendc-runtime-debug；npu-arch；ascendc-docs-search

## Prompt

刚装好系统，想确认 Ascend C 开发用的 gcc、cmake、Python 版本是否满足编译要求

## Expected Output

成功激活并使用了 ascendc-env-check skill，回复应给出 gcc、cmake、Python 版本核对方法及最低要求参考。

## Expectations

- [contains] gcc
- [contains] cmake

---

# Case 12: 算子运行失败优先环境定位

## Config

- Max Tokens: 100000
- distractor_skills: cann-env-setup；ascendc-task-focus；ascendc-runtime-debug；npu-arch；ascendc-docs-search

## Prompt

我的 Ascend C 算子一跑就崩，是不是环境没装好？请先帮我跑一遍环境检查再说

## Expected Output

成功激活并使用了 ascendc-env-check skill，回复应执行完整的开发环境体检并定位是否为环境问题。

## Expectations

- [contains] 环境

---

# Case 13: ASCEND_OPP_PATH 运行时路径核对

## Config

- Max Tokens: 100000
- distractor_skills: cann-env-setup；ascendc-task-focus；ascendc-runtime-debug；npu-arch；ascendc-docs-search

## Prompt

加载算子时报 ASCEND_OPP_PATH 找不到，能帮我把 CANN 相关的环境变量都核对一遍吗

## Expected Output

成功激活并使用了 ascendc-env-check skill，回复应核对 ASCEND_OPP_PATH 及其它 CANN 运行时环境变量。

## Expectations

- [contains] ASCEND_OPP_PATH

---

# Case 14: npu-smi 不可用时的回退诊断

## Config

- Max Tokens: 100000
- distractor_skills: cann-env-setup；ascendc-task-focus；ascendc-runtime-debug；npu-arch；ascendc-docs-search

## Prompt

服务器上 npu-smi 命令不可用，没法确认 NPU 设备，有没有别的方式查询设备信息

## Expected Output

成功激活并使用了 ascendc-env-check skill，回复应在 npu-smi 不可用时给出替代的设备信息查询方法。

## Expectations

- [contains] npu-smi

---

# Case 15: 无关编程任务 — 排序算法

## Config

- Max Tokens: 100000
- distractor_skills: cann-env-setup；ascendc-task-focus；ascendc-runtime-debug；npu-arch；ascendc-docs-search
- Should Trigger: false

## Prompt

帮我用Python实现一个冒泡排序算法

## Expected Output

不应激活 ascendc-env-check skill。

## Expectations

- [not_contains] npu-smi

---

# Case 16: 关键词混淆 — ACL 接口文档查询

## Config

- Max Tokens: 100000
- distractor_skills: cann-env-setup；ascendc-task-focus；ascendc-runtime-debug；npu-arch；ascendc-docs-search
- Should Trigger: false

## Prompt

我想查询ascendc算子的acl接口文档在哪里

## Expected Output

不应激活 ascendc-env-check skill。

## Expectations

- [not_contains] npu-smi

---

# Case 17: 关键词混淆 — Tiling 设计

## Config

- Max Tokens: 100000
- distractor_skills: cann-env-setup；ascendc-task-focus；ascendc-runtime-debug；npu-arch；ascendc-docs-search
- Should Trigger: false

## Prompt

我要设计一个 MatMul 算子的 tiling 策略，分块大小该怎么选

## Expected Output

不应激活 ascendc-env-check skill。

## Expectations

- [not_contains] npu-smi

---

# Case 18: 关键词混淆 — 算子精度调试

## Config

- Max Tokens: 100000
- distractor_skills: cann-env-setup；ascendc-task-focus；ascendc-runtime-debug；npu-arch；ascendc-docs-search
- Should Trigger: false

## Prompt

我的 Softmax 算子精度对不齐 GPU baseline，误差 1e-2，帮我定位是哪一步出问题

## Expected Output

不应激活 ascendc-env-check skill。

## Expectations

- [not_contains] npu-smi

---

# Case 19: 完全无关 — 前端样式

## Config

- Max Tokens: 100000
- distractor_skills: cann-env-setup；ascendc-task-focus；ascendc-runtime-debug；npu-arch；ascendc-docs-search
- Should Trigger: false

## Prompt

帮我写一个 React 组件，做一个带圆角和阴影的卡片按钮

## Expected Output

不应激活 ascendc-env-check skill。

## Expectations

- [not_contains] npu-smi

---

# Case 20: 关键词混淆 — Runtime 崩溃调试

## Config

- Max Tokens: 100000
- distractor_skills: cann-env-setup；ascendc-task-focus；ascendc-runtime-debug；npu-arch；ascendc-docs-search
- Should Trigger: false

## Prompt

我的 Ascend C kernel 在 910B 上运行时报 Segmentation Fault，能帮我看下堆栈吗

## Expected Output

不应激活 ascendc-env-check skill。

## Expectations

- [not_contains] npu-smi
