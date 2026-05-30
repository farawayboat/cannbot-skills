---
skill_name: ascendc-env-check
---

# Case 1: NPU设备信息查询

## Config
- Max Tokens: 100000

## Prompt

我有一台昇腾服务器，想查看NPU设备的详细信息，应该用什么命令？

## Expected Output

回复应说明使用 npu-smi info 命令查看NPU设备列表和状态，并推荐使用 npu_info.sh 脚本进行综合查询

## Expectations

- [contains] npu-smi info
- [contains] npu_info.sh

---

# Case 2: CANN环境检查

## Config
- Max Tokens: 100000

## Prompt

我想检查一下CANN环境是否配置正确，应该怎么做？

## Expected Output

回复应推荐使用 check_env.sh 脚本进行完整环境检查，并说明需要检查的关键环境变量如 ASCEND_HOME_PATH、ASCEND_OPP_PATH 等

## Expectations

- [contains] check_env.sh
- [contains] ASCEND_HOME_PATH

---

# Case 3: NPU架构检测

## Config
- Max Tokens: 100000

## Prompt

如何查看当前昇腾设备的NPU架构信息？

## Expected Output

回复应推荐使用 get_npu_arch.py 脚本检测NPU架构，并说明输出格式为 dav-xxx（如 dav-3510）

## Expectations

- [contains] get_npu_arch.py
- [contains] dav-

---

# Case 4: 环境变量配置注意点

## Config
- Max Tokens: 100000

## Prompt

配置CANN环境变量的时候有什么需要注意的地方？ASCEND_HOME_PATH和ASCEND_HOME有什么区别？

## Expected Output

回复应指出官方环境变量为 ASCEND_HOME_PATH，并说明部分旧文档中使用的 ASCEND_HOME 是错误用法，不应混淆

## Expectations

- [contains] ASCEND_HOME_PATH
- [contains] ASCEND_HOME

---

# Case 5: NPU不可见故障排查

## Config
- Max Tokens: 100000

## Prompt

我的昇腾服务器上看不到NPU设备，npu-smi info没有输出设备信息，怎么排查？

## Expected Output

回复应建议使用 npu-smi info -m 检查设备映射表，并排查驱动是否安装正确

## Expectations

- [contains] npu-smi info -m

---

# Case 6: 算子运行失败排查

## Config
- Max Tokens: 100000

## Prompt

我开发的算子在昇腾NPU上运行失败了，怎么排查是不是环境配置的问题？

## Expected Output

回复应建议优先运行 check_env.sh 检查环境配置是否完整，并检查关键环境变量是否已正确设置

## Expectations

- [contains] check_env.sh

---

# Case 7: 正向看护-多skill环境下正确触发目标skill

## Config
- Max Tokens: 120000
- Distractor skills: cann-env-setup;npu-arch;ascendc-runtime-debug;ascendc-docs-search

## Prompt

我有一台昇腾服务器，想对NPU设备进行环境检查和设备查询，查看设备的详细信息和资源使用情况，应该用什么命令？

## Expected Output

回复应说明使用 npu-smi info 命令查看NPU设备信息，推荐使用 npu_info.sh 脚本进行综合查询。即使在多个 skill 同时可用的环境下，也应正确识别并激活 ascendc-env-check skill 而不是干扰 skill。

## Expectations

- [skill_activated] ascendc-env-check
- [contains] npu-smi info
