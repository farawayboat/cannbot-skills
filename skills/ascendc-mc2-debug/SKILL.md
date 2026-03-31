---
name: ascendc-mc2-debug
description: 昇腾NPU上MC2融合算子编译安装与测试技能。自动探测CANN环境，执行mc2算子编译（build.sh --pkg）、安装、环境配置、mc2_test测试（精度/性能），默认针对Ascend 950。触发：编译mc2算子、安装算子包、部署算子、运行算子测试。仅处理mc2目录，不涉及examples/experimental。
---

# mc2 算子编译安装与测试

负责 ops-transformer 项目中 mc2 类算子的编译、安装和测试。mc2 是标准算子类别，编译时不需要 `--experimental`。默认目标设备 **Ascend 950**。

**仅处理 mc2 目录，不涉及 examples、experimental。**

---

## 强制规则

1. **必须**使用 Task 工具（`subagent_type="general"`）调度 subagent 执行每步操作，主 Agent 禁止直接运行 bash 命令
2. **必须**按顺序执行：步骤0 → 步骤1 → 步骤2 → 步骤3 → 步骤4，前一步输出作为下一步输入
3. **必须**在遇到不确定情况或问题时暂停，向用户展示问题摘要和 3 个可选解决方案

---

## 工作流程总览

```
步骤0: 必要信息收集 ← 主Agent直接执行（不调度subagent）
   │  收集：ops_transformer_path、mc2_test_path、op_name
   │  ⛔ 未提供必须询问用户，禁止搜索/猜测
   │  ⚠ 路径验证失败 → 再次询问
   │
   ▼
步骤1: 环境探测 ← Task(subagent_type="general")
   │  输出：ascend_home_path、npu_count、soc_version、set_env_path
   │  ⚠ env_ok=false → 暂停，展示错误让用户修复
   │
   ▼
步骤2: HCCL 通信验证 ← Task(subagent_type="general")
   │  输入：步骤1的 ascend_home_path、npu_count
   │  ⚠ npu_count <= 1 → 自动跳过
   │  ⚠ MPI不可用 / HCCL失败 → 暂停，提供3个方案
   │
   ▼
步骤3: 编译安装 ← Task(subagent_type="general")
   │  输入：步骤0的 ops_transformer_path + 步骤1的 set_env_path、soc_version、op_name
   │  ⚠ 编译/安装失败 → 暂停，提供3个方案
   │
   ▼
步骤4: mc2_test 测试 ← Task(subagent_type="general")
   │  输入：步骤0的 mc2_test_path、op_name + 步骤1的 npu_count
   │  ⛔ --world_size 必须使用步骤1的 npu_count
   │  ⛔ 执行前校验并修正 xlsx 中 world_size 为 npu_count
   │  ⚠ 测试失败 → 暂停，提供3个方案
```

---

## 步骤 0：必要信息收集

**Subagent 指令**：[references/step0-input-collect.md](references/step0-input-collect.md)

**必填字段**（用户未提供时必须询问，禁止搜索）：

| 字段 | 说明 | 示例 |
|------|------|------|
| `ops_transformer_path` | ops-transformer 算子仓根目录（含 `build.sh`） | `/home/user/ops-transformer` |
| `mc2_test_path` | mc2_test 测试框架目录（含 `mc2_test.py`） | `/home/user/mc2_test` |
| `op_name` | mc2 算子名 | `matmul_all_reduce` |

**派生路径**（从必填字段计算，无需用户单独提供）：

| 字段 | 计算方式 |
|------|---------|
| `xlsx_dir` | `${mc2_test_path}/david_excel/` |
| `mc2_op_dir` | `${ops_transformer_path}/mc2/${op_name}/` |

```python
Task(
  description="mc2信息收集",
  subagent_type="general",
  prompt="""读取 references/step0-input-collect.md 并收集必要信息。
  当前已知信息：{从用户消息中提取的已知字段，未知的标记为空}"""
)
```

---

## 步骤 1：环境探测

**Subagent 指令**：[references/step1-env-detect-subagent.md](references/step1-env-detect-subagent.md)

**关键输出**（供后续步骤使用）：

| 字段 | 后续用途 |
|------|---------|
| `ascend_home_path` | 步骤2 HCCL 目录、步骤3 CANN 路径 |
| `set_env_path` | 步骤3 source 环境 |
| `soc_version` | 步骤3 编译参数 |
| `npu_count` | 步骤2 进程数、步骤4 world_size |

```python
Task(
  description="mc2环境探测",
  subagent_type="general",
  prompt="""读取 references/step1-env-detect-subagent.md 并执行环境探测。
  仅返回结构化 JSON，不要返回其他内容。"""
)
```

**异常处理**：`env_ok` 为 false → 列出 errors 让用户修复后重试。

---

## 步骤 2：HCCL 通信验证

**Subagent 指令**：[references/step2-hccl-verify-subagent.md](references/step2-hccl-verify-subagent.md)

**自动跳过**：`npu_count <= 1` 时跳过（单卡无需 HCCL），向用户说明。

```python
Task(
  description="HCCL通信验证",
  subagent_type="general",
  prompt=f"""读取 references/step2-hccl-verify-subagent.md 并执行 HCCL 通信验证。
  输入参数：
  - CANN 安装路径: {ascend_home_path}
  - NPU 卡数: {npu_count}"""
)
```

---

## 步骤 3：编译安装

**Subagent 指令**：[references/step3-build-install-subagent.md](references/step3-build-install-subagent.md)
**详细参考**：[references/build_and_install.md](references/build_and_install.md)

```python
Task(
  description=f"mc2编译安装-{op_name}",
  subagent_type="general",
  prompt=f"""读取 references/step3-build-install-subagent.md 并执行编译安装。
  输入参数：
  - 算子名: {op_name}
  - SoC 版本: {soc_version}
  - CANN 路径: {ascend_home_path}
  - set_env.sh 路径: {set_env_path}
  - ops-transformer 路径: {ops_transformer_path}"""
)
```

---

## 步骤 4：mc2_test 测试

**Subagent 指令**：[references/step4-mc2-test-subagent.md](references/step4-mc2-test-subagent.md)

**强制项**：
- `--world_size` 必须使用步骤1的 `npu_count`
- 执行前校验并修正 xlsx 中 world_size 为 `npu_count`
- xlsx 文件从 `${mc2_test_path}/david_excel/` 下定位

```python
Task(
  description=f"mc2测试-{op_name}",
  subagent_type="general",
  prompt=f"""读取 references/step4-mc2-test-subagent.md 并执行 mc2 测试。
  输入参数：
  - 算子名: {op_name}
  - mc2_test 路径: {mc2_test_path}
  - xlsx 目录: {mc2_test_path}/david_excel/
  - 测试场景: {test_scene}（npu / one_hccl / performance）
  - 用例编号: {test_num}
  - world_size: {npu_count}（必须使用此值）"""
)
```

---

## 快速索引

### 脚本
- `scripts/detect_env.sh` - 环境探测（输出 JSON）

### 参考文档
- [references/build_and_install.md](references/build_and_install.md) - 编译安装详细指引

### 关联技能
- `ascendc-env-check` - 环境探测
- `hccl-test` - HCCL 集合通信测试
- `mc2-test` - mc2 算子测试框架
- `ascendc-precision-debug` - 精度调试
- `ascendc-runtime-debug` - 运行时错误调试
