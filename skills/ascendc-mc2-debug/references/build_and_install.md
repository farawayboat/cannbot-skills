# mc2 算子编译安装详细指引

本文档供 subagent 读取，按顺序执行 mc2 算子的环境准备、编译和安装。

默认目标设备为 **Ascend 950**（ascend950）。

mc2 是标准算子类别，编译时不需要 `--experimental` 标志。

**仅处理 mc2 目录下的算子，不涉及 examples、experimental 目录。**

---

## 目录

1. [环境准备](#1-环境准备)
2. [编译算子包](#2-编译算子包)
3. [安装算子包](#3-安装算子包)
4. [一键脚本](#4-一键脚本)

---

## 1. 环境准备

根据环境探测返回的信息准备构建环境。

### 1.1 source 环境

如果探测结果显示 `set_env_path` 非空且当前 shell 尚未 source：

```bash
source ${set_env_path}
```

验证：

```bash
echo $ASCEND_HOME_PATH
```

### 1.2 确认项目路径

ops-transformer 项目根目录下应有 `build.sh`：

```bash
ls /path/to/ops-transformer/build.sh
```

如果用户未提供路径，询问或搜索常见位置。项目的典型布局：

```
ops-transformer/
├── attention/
├── mc2/             ← 仅处理此目录
├── moe/
├── posembedding/
├── examples/
├── experimental/
├── build.sh
└── build_out/
```

### 1.3 确认 mc2 算子存在

mc2 算子位于 `mc2/{op_name}/`，编译时不需要 `--experimental` 标志。确认方法：

```bash
ls /path/to/ops-transformer/mc2/{op_name}/ 2>/dev/null && echo "found"
```

如果算子不存在于 mc2 目录下，提示用户检查算子名是否正确。mc2 支持的算子列表：

```
mc2/
├── all_gather_matmul/
├── all_gather_matmul_v2/
├── allto_all_all_gather_batch_mat_mul/
├── allto_all_matmul/
├── allto_allv_grouped_mat_mul/
├── allto_allv_quant_grouped_mat_mul/
├── attention_to_ffn/
├── batch_mat_mul_reduce_scatter_allto_all/
├── distribute_barrier/
├── ffn_to_attention/
├── grouped_mat_mul_all_reduce/
├── grouped_mat_mul_allto_allv/
├── inplace_matmul_all_reduce_add_rms_norm/
├── matmul_all_reduce/
├── matmul_all_reduce_add_rms_norm/
├── matmul_allto_all/
├── matmul_reduce_scatter/
├── matmul_reduce_scatter_v2/
├── quant_all_reduce/
├── quant_grouped_mat_mul_allto_allv/
├── quant_reduce_scatter/
└── tools/
```

不要跳转到其他算子类别。

---

## 2. 编译算子包

### 编译命令

```bash
cd /path/to/ops-transformer
bash build.sh --pkg --soc=ascend950 --ops=${op_name} -j64
```

注意：mc2 目录下的算子不需要加 `--experimental`。

### 参数说明

| 参数 | 值 | 说明 |
|------|-----|------|
| `--soc` | `ascend950`（默认） | Ascend 950PR/DT |
| | `ascend910b` | Atlas A2/A3 |
| | `ascend910_93` | Atlas A3 (910_93) |
| `--ops` | 算子名（小写下划线） | 如 `matmul_all_reduce` |
| `--vendor_name` | `custom`（默认） | 生成的算子包名 |
| `-j` | `64` | 并行编译数 |

### 成功标志

编译输出中应包含：

```
Self-extractable archive "cann-ops-transformer-custom_linux.${arch}.run" successfully created.
```

编译产物位于：`build_out/cann-ops-transformer-*linux*.run`

### 编译失败处理

1. 找不到头文件 → 检查是否已 `source set_env.sh`，检查 `ASCEND_HOME_PATH`
2. CMake 配置错误 → 检查算子目录下 `CMakeLists.txt` 是否正确
3. 内存不足 → 减少 `-j` 参数（如 `-j4`）
4. 新算子分类未注册 → 检查 `cmake/custom_build.cmake` 是否添加了 `add_subdirectory`

---

## 3. 安装算子包

### 3.1 执行安装

```bash
cd /path/to/ops-transformer
./build_out/cann-ops-transformer-*linux*.run
```

安装目标路径：`${ASCEND_HOME_PATH}/opp/vendors/`

### 3.2 验证安装

```bash
ls ${ASCEND_HOME_PATH}/opp/vendors/custom_transformer/
```

### 3.3 配置动态库路径

```bash
export LD_LIBRARY_PATH=${ASCEND_HOME_PATH}/opp/vendors/custom_transformer/op_api/lib:${LD_LIBRARY_PATH}
```

如果用户希望持久化，可以建议添加到 `~/.bashrc`：

```bash
echo 'export LD_LIBRARY_PATH=${ASCEND_HOME_PATH}/opp/vendors/custom_transformer/op_api/lib:${LD_LIBRARY_PATH}' >> ~/.bashrc
```

### 安装失败处理

1. 权限不足 → 使用 `chmod +x` 或 sudo
2. 已安装旧版本 → 先删除 vendors 下的旧目录再重新安装
3. ASCEND_HOME_PATH 指向错误 → 确认 CANN 安装路径

---

## 4. 一键脚本

当需要一次性完成编译安装时，按以下顺序执行：

```bash
cd /path/to/ops-transformer
# 1. source 环境
source /usr/local/Ascend/cann/set_env.sh
# 2. 编译（mc2 不需要 --experimental）
bash build.sh --pkg --soc=ascend950 --ops=${op_name} -j64
# 3. 安装
./build_out/cann-ops-transformer-custom-linux.*.run
# 4. 配置环境变量
export LD_LIBRARY_PATH=${ASCEND_HOME_PATH}/opp/vendors/custom_transformer/op_api/lib:${LD_LIBRARY_PATH}
```

---

## 5. 删除算子包

自定义算子包不支持卸载，需要手动删除：

```bash
rm -rf ${ASCEND_HOME_PATH}/opp/vendors/custom_transformer
# 编辑 ${ASCEND_HOME_PATH}/opp/vendors/config.ini，移除 load_priority 中 custom 对应的行
```
