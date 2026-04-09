---
type: pitfall
platform: common
verified: true
tags: [pitfall, verified]
related_apis: []
note_id: pit_p004-build-system-silent-success-kernel-binary-未生成但报编译成功
aliases: [pit_p004-build-system-silent-success-kernel-binary-未生成但报编译成功]
---

# P004: Build system "silent success" -- kernel binary 未生成但报编译成功

**平台**: ascend950 regbase / ascend910b membase (通用)
**来源**: `draft/950/regbase/pitfalls_structure.md` §6.0, §32
**症状**: `build.sh` 返回 0，但部署后 `STC_OPERATOR_NOT_FOUND`。
**case**: 构建日志中可见：
```
[ERROR] [MyOp]build_binary_opc_gen_task failed with ErrorCode[2].
[ERROR] op:MyOp do not get the opc info from ...tmp.csv, will ignore
[SUCCESS] Build package success!   <-- misleading!
```
**原因**: build.sh 返回码只反映 host 编译（g++）成功，kernel 编译（ccec）失败被静默吞没。三种常见根因：simplified_key.ini 为空、binary.json dtype 不匹配、CMakeLists SUPPORT_COMPUTE_UNIT 缺少目标 SoC。
**修复**: 编译后必须检查 `find build_out/ -name "*.o" -path "*<op_name>*"` 确认 kernel binary 存在。
