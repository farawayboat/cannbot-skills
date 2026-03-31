---
name: hccl-test
description: |
  昇腾NPU上HCCL集合通信性能测试工具（hccl_test）使用指南。覆盖MPI安装配置、工具编译、  命令执行、参数说明、结果解读全流程。支持AllReduce/AllGather/Broadcast/ReduceScatter等集合通信操作的功能正确性校验和性能带宽测试。当用户提到hccl_test、HCCL性能测试、集合通信带宽、all_reduce_test、all_gather_test、HCCL benchmark、通信性能测试、RDMA带宽、RoCE带宽测试、集合通信功能验证等关键词时，
  使用此skill。即使用户只说"测一下通信性能"、"跑个带宽测试"、"验证HCCL通信"或"通信带宽怎么样"，只要上下文与昇腾NPU集合通信相关，也应触发。
---

# HCCL 性能测试工具（hccl_test）使用指南

HCCL 性能测试工具是 CANN 自带的集合通信测试工具，用于测试 HCCL（Huawei Collective Communication Library）集合通信的**功能正确性**和**性能带宽**。源码位于 `${INSTALL_DIR}/tools/hccl_test`，编译后在 `bin/` 目录生成各集合通信算子的可执行文件。

**支持产品**：Atlas 训练系列产品、Atlas A2 训练系列产品、Atlas 300I Duo 推理卡

**核心概念**：
- **算法带宽** = 集合通信数据量 / 耗时（即工具输出的 `alg_bandwidth`）
- 算法带宽受 RDMA 带宽（RoCE 链路）、SDMA 带宽（HCCS 链路）、PCIe 带宽和通信算法实现共同影响

---

## 完整流程

```
步骤1: MPI 安装与配置 → 步骤2: 工具编译 → 步骤3: 执行测试
```

以下操作在**每个参与通信的节点**上都需要执行（步骤1和步骤2）。

---

## 步骤1：MPI 安装与配置

HCCL Test 依赖 MPI 拉起多进程，需先安装 MPI。

### 检查已有 MPI 安装

在安装 MPI 之前，**先询问用户是否已有安装好的 MPI**。许多服务器环境可能已经预装了 MPI，重复安装浪费时间且可能引发冲突。

**请向用户确认：**

1. 是否已经安装了 MPI？如果是，请提供 MPI 安装路径（如 `/usr/local/mpich` 或 `/usr/local/openmpi`）
2. 可通过以下命令帮助用户快速检测系统中已有的 MPI：

```bash
which mpirun          # 查找 mpirun 路径
mpirun --version      # 确认版本信息
```

- 如果用户提供了已有 MPI 路径（如 `/usr/local/openmpi`），**跳过下方安装步骤**，直接进入 **步骤2：工具编译**，将环境变量和编译命令中的 MPI 路径替换为用户提供的路径
- 如果用户确认没有安装，再按照下方指引选择版本并安装

### 选择 MPI 版本

| 场景 | 推荐版本 |
|------|---------|
| 仅 IPv4 | MPICH 3.2.1 或 Open MPI 4.1.5 |
| 需要 IPv6 | Open MPI 4.1.5（MPICH 不支持） |

### MPICH 安装

```bash
# 下载并解压
tar -zxvf mpich-3.2.1.tar.gz
cd mpich-3.2.1

# 配置（禁用 Fortran）
./configure --disable-fortran --prefix=/usr/local/mpich

# 编译安装
make && make install
```

### Open MPI 安装

```bash
# 下载并解压
tar -zxvf openmpi-4.1.5.tar.gz
cd openmpi-4.1.5

# 大集群需要修改两个文件中的参数值为"集群总卡数/单Server卡数"
# 1. orte/mca/routed/radix/routed_radix_component.c → mca_routed_radix_component.radix = 1024;
# 2. orte/mca/plm/rsh/plm_rsh_component.c → mca_plm_rsh_component.num_concurrent = 1024;

# 配置
./configure --disable-fortran --enable-ipv6 --prefix=/usr/local/openmpi

# 编译安装
make && make install
```
---

## 步骤2：工具编译

### 配置环境变量

```bash
# MPICH 场景
export INSTALL_DIR=/usr/local/Ascend/ascend-toolkit/latest
export PATH=/usr/local/mpich/bin:$PATH
export LD_LIBRARY_PATH=/usr/local/mpich/lib:${INSTALL_DIR}/lib64:$LD_LIBRARY_PATH

# Open MPI 场景
export INSTALL_DIR=/usr/local/Ascend/ascend-toolkit/latest
export PATH=/usr/local/openmpi/bin:$PATH
export LD_LIBRARY_PATH=/usr/local/openmpi/lib:${INSTALL_DIR}/lib64:$LD_LIBRARY_PATH
```

### 编译

```bash
cd ${INSTALL_DIR}/tools/hccl_test

# MPICH 场景
make MPI_HOME=/usr/local/mpich ASCEND_DIR=${INSTALL_DIR}

# Open MPI 场景
make MPI_HOME=/usr/local/openmpi ASCEND_DIR=${INSTALL_DIR}
```

编译成功后，`bin/` 目录下生成可执行文件：`all_gather_test`、`all_reduce_test`、`alltoallv_test`、`alltoall_test`、`broadcast_test`、`reduce_scatter_test`、`reduce_test`、`scatter_test`。

---

## 步骤3：执行测试

### 3.1 执行命令

**所有命令必须在 `${INSTALL_DIR}/tools/hccl_test` 目录下执行。**

#### MPICH 场景命令格式

```bash
mpirun [-f hostfile] -n <总进程数> ./bin/<可执行文件> [参数]
```

#### Open MPI 场景命令格式

```bash
mpirun -hostfile hostfile -n <总进程数> \
  -x LD_LIBRARY_PATH -x HCCL_SOCKET_FAMILY -x HCCL_SOCKET_IFNAME \
  -x HCCL_CONNECT_TIMEOUT -x HCCL_BUFFSIZE \
  --allow-run-as-root --mca btl_tcp_if_include eth0 --mca opal_set_max_sys_limits 1 \
  ./bin/<可执行文件> [参数]
```

---

## 常用命令示例

### 单机 8 卡 AllReduce 性能测试

```bash
# MPICH
mpirun -n 8 ./bin/all_reduce_test -b 8K -e 64M -f 2 -d fp32 -o sum

# Open MPI
mpirun -n 8 --allow-run-as-root ./bin/all_reduce_test -b 8K -e 64M -f 2 -d fp32 -o sum
```

### 双机 16 卡 AllReduce 性能测试

```bash
# MPICH
mpirun -f hostfile -n 16 ./bin/all_reduce_test -p 8 -b 8K -e 64M -f 2 -d fp32 -o sum

# Open MPI
mpirun -hostfile hostfile -n 16 \
  -x LD_LIBRARY_PATH -x HCCL_SOCKET_FAMILY -x HCCL_SOCKET_IFNAME \
  --allow-run-as-root --mca btl_tcp_if_include eth0 --mca opal_set_max_sys_limits 1 \
  ./bin/all_reduce_test -p 16 -b 8K -e 64M -f 2 -d fp32 -o sum -w 3 -n 3
```

### 固定数据量测试

```bash
# 使用 100M 固定数据量测试
mpirun -n 8 ./bin/all_reduce_test -b 100M -e 100M -d fp32 -o sum
```

### 仅验证功能正确性（不做性能统计）

```bash
mpirun -n 8 ./bin/all_reduce_test -b 8K -e 8K -c 1 -n 1 -w 0
```

### 测试 AllGather 带宽

```bash
mpirun -n 8 ./bin/all_gather_test -b 1M -e 256M -f 2 -d fp32
```

### 测试 ReduceScatter

```bash
mpirun -n 8 ./bin/reduce_scatter_test -b 8K -e 64M -f 2 -d fp16 -o sum
```

---

## 参数参考

### MPI 参数

| 参数 | 说明 |
|------|------|
| `-f <file>` (MPICH) | Hostfile 节点列表文件，单机可省略 |
| `-hostfile <file>` (Open MPI) | 同上 |
| `-n <num>` | 启动的总进程数 = 节点数 × 每节点 NPU 数 |
| `-x <var>` (Open MPI) | 传递环境变量到远程节点 |
| `--allow-run-as-root` (Open MPI) | 允许 root 用户执行 |
| `--mca btl_tcp_if_include <nic>` | 指定节点间通信网卡 |
| `--mca opal_set_max_sys_limits 1` | 沿用系统 ulimit 配置，大集群建议开启 |

### HCCL Test 参数

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `./bin/<file>` | — | 可执行文件名（见下方列表） |
| `-p <npus>` | 当前节点 NPU 总数 | 单节点参与训练的 NPU 个数 |
| `-b <size>` | 64M | 测试数据大小起始值，单位 K/M/G |
| `-e <size>` | 64M | 测试数据大小结束值，单位 K/M/G |
| `-i <bytes>` | 自动计算 | 数据增量步长（Bytes），与 `-f` 二选一 |
| `-f <factor>` | — | 数据增量乘法因子，如 `-f 2` 表示每次翻倍 |
| `-o <op>` | sum | Reduce 操作类型：sum / prod / max / min |
| `-r <id>` | 0 | root 节点 Device ID（broadcast/reduce/scatter 需要） |
| `-d <dtype>` | fp32 | 数据类型（见下方支持列表） |
| `-n <iters>` | 20 | 迭代次数 |
| `-w <iters>` | 5 | 预热迭代次数（不参与性能统计） |
| `-c <0\|1>` | 1 | 是否开启结果正确性校验 |

### 数据大小控制示例

```bash
# 从 100M 到 400M，步长 500 Bytes
-b 100M -e 400M -i 500

# 从 100M 到 400M，乘法因子 2（即 100M, 200M, 400M）
-b 100M -e 400M -f 2

# 固定 100M
-b 100M -e 100M

# 从 100M 开始，步长为 0（持续用 100M 测试）
-b 100M -e 400M -i 0
```

### 可执行文件列表

| 文件名 | 对应操作 | 需要 `-o` | 需要 `-r` |
|--------|---------|-----------|-----------|
| `all_reduce_test` | AllReduce | 是 | 否 |
| `all_gather_test` | AllGather | 否 | 否 |
| `reduce_scatter_test` | ReduceScatter | 是 | 否 |
| `broadcast_test` | Broadcast | 否 | 是 |
| `reduce_test` | Reduce | 是 | 是 |
| `scatter_test` | Scatter | 否 | 是 |
| `alltoall_test` | AlltoAll | 否 | 否 |
| `alltoallv_test` | AlltoAllv | 否 | 否 |

> 注意：Atlas 300I Duo 仅支持 `all_reduce_test` 和 `all_gather_test`。

### 数据类型支持

**AllReduce / ReduceScatter / Reduce**：

| 数据类型 | Atlas 训练系列 | Atlas A2 训练系列 | Atlas 300I Duo |
|---------|--------------|-----------------|---------------|
| int8 | ✓ | ✓ | ✓ |
| int16 | — | ✓ | ✓ |
| int32 | ✓ | ✓ | ✓ |
| int64 | ✓ | ✓ | — |
| fp16 | ✓ | ✓ | ✓ |
| fp32 | ✓ | ✓ | ✓ |
| bfp16 | — | ✓ | — |

> `prod` 操作不支持 int16 和 bfp16（A2 系列）。

**Broadcast / AllGather / AlltoAll / AlltoAllv / Scatter**：

支持：int8, int16, int32, int64, uint8, uint16, uint32, uint64, fp16, fp32, fp64, bfp16（bfp16 仅 A2 支持）

---

## 结果解读

执行完成后输出如下格式：

```
data_size    aveg_time    alg_bandwidth    check_result
8388608      120.5        69.61            success
```

| 字段 | 含义 |
|------|------|
| `data_size` | 单个 NPU 参与通信的数据量（Bytes） |
| `aveg_time` | 集合通信耗时（us） |
| `alg_bandwidth` | 算法带宽 = 数据量 / 耗时（GB/s） |
| `check_result` | 校验结果：`success` / `failed` / `NULL` |

### check_result 为 NULL 的情况

- `-c 0` 未开启校验时显示 NULL
- 归约类算子在卡数过多时，结果可能溢出或超出数值精度范围，无法准确校验

**归约类算子校验最大卡数参考**（`-o sum`，AllReduce/Reduce/ReduceScatter）：

| 数据类型 | int8 | int16 | int32 | fp32 | fp16 | bfp16 |
|---------|------|-------|-------|------|------|-------|
| 最大卡数 | 63 | 16383 | ~1e9 | ~1e6 | 511 | 63 |

**乘法操作**（`-o prod`）最大卡数更少，如 fp32 仅 127 卡。

---

## 约束与注意事项

- Device 从 ID 0 开始连续拉起，`-p` 取值范围：Atlas 训练系列为 1/2/4/8，A2 系列为 1~8
- HCCL Test 会自动对 `-b`、`-e`、`-i` 参数做地址对齐或 rank size 倍数微调
- `HCCL_BUFFSIZE` 应大于测试数据量，否则可能出现性能下降
- 大集群（3K+ 卡）需调大 `HCCL_CONNECT_TIMEOUT`（建议 240s~600s）
- 不同节点网卡名不同时，用模糊匹配：`HCCL_SOCKET_IFNAME=eth,enp`
- 运行前确保防火墙已关闭

---

## 常见问题排查

**Q: HCCL 初始化超时 / 建链失败**

- 调大 `HCCL_CONNECT_TIMEOUT`（默认 120s）
- 检查 `HCCL_SOCKET_IFNAME` 是否正确匹配通信网卡
- 确认节点间网络连通：`ping <对端IP>`
- 检查防火墙是否关闭

**Q: check_result 全部 failed**

- 检查卡数是否超出数据类型能校验的最大卡数（参考上方校验最大卡数表）
- 尝试减少卡数或使用更大范围的数据类型（如 fp32 → int64）

**Q: 性能低于预期**

- 确认 `HCCL_BUFFSIZE` 大于测试数据量
- 检查 RoCE 链路（跨机）和 HCCS 链路（机内）状态
- 增加预热轮次 `-w`，避免首轮 socket 建链影响统计
- 大集群确认 `somaxconn` 和 `tcp_max_syn_backlog` 已调大

**Q: MPI 报错无法连接远程节点**

- 检查 SSH 信任关系：`ssh <对端IP>` 是否免密登录
- 检查 `/etc/hosts` 是否包含所有节点信息
- Euler OS 执行 `nmcli c reload` 刷新

**Q: 编译报错找不到 MPI 或 HCCL 库**

- 确认 `PATH` 和 `LD_LIBRARY_PATH` 包含 MPI 和 CANN 的库路径
- 检查 `MPI_HOME` 和 `ASCEND_DIR` 指向正确路径
