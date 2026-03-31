# 步骤3：编译安装 - Subagent 指令

> **目标读者**：通用 Agent（由主 Agent 通过 Task 工具调度）
>
> **用途**：编译 mc2 算子包并安装到 CANN vendors 目录
>
> **前置条件**：步骤0信息收集 + 步骤1环境探测已完成

---

## 异常处理

遇到错误（编译失败、依赖缺失、安装权限不足、产物校验不通过），**禁止**自行猜测或反复重试，必须返回异常报告交由用户决策。

---

## 输入参数

| 参数 | 来源 | 示例 |
|------|------|------|
| `${ops_transformer_path}` | 步骤0 `ops_transformer_path` | `/home/user/ops-transformer` |
| `${op_name}` | 用户指定 | `matmul_all_reduce` |
| `${soc_version}` | 步骤1 `soc_version` | `ascend950` |
| `${ascend_home_path}` | 步骤1 `ascend_home_path` | `/usr/local/Ascend/cann` |
| `${set_env_path}` | 步骤1 `set_env_path` | `/usr/local/Ascend/cann/set_env.sh` |

---

## 执行步骤

### 1. 环境准备

```bash
source ${set_env_path}
```

验证 ops-transformer 项目路径（步骤0已收集）：

```bash
ls ${ops_transformer_path}/build.sh
ls ${ops_transformer_path}/mc2/${op_name}/
```

路径不存在时返回异常报告，**禁止**自行搜索替代路径。

### 2. 编译算子包

```bash
cd ${ops_transformer_path}
bash build.sh --pkg --soc=${soc_version} --ops=${op_name} -j64
```

确认编译成功（输出含 `"successfully created"` 字样）。

> mc2 是标准算子类别，**不需要** `--experimental` 标志。

### 3. 安装算子包

```bash
cd ${ops_transformer_path}
./build_out/cann-ops-transformer-*linux*.run
```

验证安装：

```bash
ls ${ASCEND_HOME_PATH}/opp/vendors/custom_transformer/
```

配置动态库路径：

```bash
export LD_LIBRARY_PATH=${ASCEND_HOME_PATH}/opp/vendors/custom_transformer/op_api/lib:${LD_LIBRARY_PATH}
```

---

## 详细参考

编译安装的完整指引（含参数说明、失败处理、一键脚本）见 [build_and_install.md](build_and_install.md)。

---

## 输出

返回以下信息：

- 编译是否成功（产物路径）
- 安装是否成功（vendor 目录状态）
- 遇到错误时的关键日志和排查建议
