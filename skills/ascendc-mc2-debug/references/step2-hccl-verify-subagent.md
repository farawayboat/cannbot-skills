# 步骤2：HCCL 通信验证 - Subagent 指令

> **目标读者**：通用 Agent（由主 Agent 通过 Task 工具调度）
>
> **用途**：验证多卡 HCCL 集合通信链路正常
>
> **前置条件**：步骤1环境探测已完成

---

## 自动跳过条件

如果步骤1返回的 `npu_count <= 1`（单卡环境），HCCL 不涉及跨卡通信，返回 `skipped: true` 并跳过所有步骤。

---

## 异常处理

遇到不确定情况或错误（MPI 不可用、编译失败、HCCL 超时、校验 failed），**禁止**自行假设或跳过，必须返回异常报告。

---

## 输入参数

来自步骤1环境探测：

| 参数 | 来源字段 | 用途 |
|------|---------|------|
| `${ascend_home_path}` | `ascend_home_path` | hccl_test 工具目录的父路径 |
| `${npu_count}` | `npu_count` | mpirun 进程数 |

---

## 执行步骤

### 1. 确认 hccl_test 目录

```bash
ls ${ascend_home_path}/tools/hccl_test
```

目录不存在则返回异常报告并跳过后续步骤。

### 2. 检查 MPI 可用性

```bash
which mpirun
mpirun --version
```

**MPI 不可用**时返回异常报告，包含以下 3 个方案供用户选择：

- **方案A**：安装 MPICH（推荐，仅 IPv4 场景）
- **方案B**：安装 Open MPI（支持 IPv6）
- **方案C**：跳过 HCCL 验证，继续后续步骤（风险：mc2_test 可能因通信问题失败）

### 3. 设置环境变量

```bash
export INSTALL_DIR=${ascend_home_path}
# 将 MPI 的 bin 加入 PATH，MPI 的 lib 和 ${INSTALL_DIR}/lib64 加入 LD_LIBRARY_PATH
```

### 4. 编译 hccl_test

```bash
cd ${INSTALL_DIR}/tools/hccl_test
make MPI_HOME=<MPI安装根目录> ASCEND_DIR=${INSTALL_DIR}
```

确认 `bin/all_reduce_test` 是否生成。编译失败返回异常报告。

### 5. 执行 AllReduce 快速验证

```bash
cd ${INSTALL_DIR}/tools/hccl_test
mpirun -n ${npu_count} ./bin/all_reduce_test -b 8K -e 8K -c 1 -n 1 -w 0
```

> **注意**：mpirun 的 `-n` 指定进程数（=NPU卡数），all_reduce_test 的 `-n` 指定迭代次数。
> root 用户使用 Open MPI 时需追加 `--allow-run-as-root`。

### 6. 检查结果

- `check_result` 为 `success` → HCCL 通信正常
- `check_result` 为 `failed` / 超时 / 报错 → 返回异常报告

**HCCL 验证失败**时提供以下 3 个方案：

- **方案A**：检查 HCCL 环境变量（`HCCL_SOCKET_IFNAME`、`HCCL_CONNECT_TIMEOUT`）
- **方案B**：检查网络连通性（ping 对端、防火墙状态）
- **方案C**：跳过 HCCL 验证，继续后续步骤（风险自负）

---

## 输出格式

```json
{
  "mpi_available": false,
  "mpi_path": "",
  "hccl_compiled": false,
  "hccl_test_passed": false,
  "hccl_test_output": "",
  "skipped": false,
  "skip_reason": "",
  "errors": []
}
```
