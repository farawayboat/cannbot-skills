# Exec Backend 设计文档

## 概述

统一编译/运行/测试的执行后端，支持本地执行和远程执行两种模式。作为 `ascendc-remote-exec` skill、本地 CANN 开发、cannsim 仿真的底层抽象。

## 1. 架构

```
workflow / agent
    │
    ▼
exec_backend.py (CLI)
    │
    ├── LocalBackend    → subprocess 本地执行
    └── RemoteBackend   → HTTP 调用 tunnel API
```

## 2. 后端选择逻辑

读取配置文件 `skills/ascendc-remote-exec/remote-exec.json`：

- 存在且 `backend != "local"` 且 tunnel health check 通过 → **RemoteBackend**
- 否则 → **LocalBackend**

用户也可通过 CLI 参数 `--backend local|remote` 强制指定。

三种执行模式的关系：

| 模式 | 用途 | 入口 |
|------|------|------|
| local | 本机有 CANN + NPU | exec_backend --backend local |
| remote | 远程有 NPU，本机无 | exec_backend --backend remote |
| cannsim | 仿真，无需 NPU | 独立 cannsim skill，不走 exec_backend |

## 3. 接口设计

### 3.1 Python API

```python
class ExecResult:
    stdout: str
    stderr: str
    returncode: int

class ExecBackend(ABC):
    def run(self, cmd: str, timeout: int, docker: bool, env: bool) -> ExecResult
    def upload(self, local_path: str, remote_path: str) -> None
    def download(self, remote_path: str, local_path: str) -> None
    def deploy(self, local_dir: str, remote_dir: str, exclude: list[str]) -> int
    def health_check(self) -> bool
```

### 3.2 CLI

```bash
# 执行命令
python -m exec_backend run "cmake .. && make -j" --env --timeout 120
python -m exec_backend run "cd /tmp/my_op && ./build/my_op" --docker --env

# 文件操作
python -m exec_backend upload ./local.asc /tmp/my_op/kernel.asc
python -m exec_backend download /tmp/op/output/z.bin ./output/z.bin
python -m exec_backend deploy ./my_op /tmp/my_op

# 强制指定后端
python -m exec_backend --backend remote exec "hostname"
python -m exec_backend --backend local exec "hostname"
```

### 返回值

所有 exec 命令统一返回 JSON：
```json
{"stdout": "...", "stderr": "...", "returncode": 0}
```

退出码与远程命令一致，方便 Agent 判断成功/失败。

## 2. Workflow 集成

### 2.1 环境检测阶段（CLAUDE.md）

在现有环境检测步骤后增加：

```
6. 检查执行后端
   - 读取 remote-exec.json，若存在且 health check 通过 → 设定 EXEC_BACKEND=remote
   - 否则检测本地 CANN → EXEC_BACKEND=local
   - 展示：执行后端: remote (https://sixiang.de5.net) 或 local
```

### 2.2 Workflow 中的适配点

当前 workflow 直接写 bash 命令，改为通过 exec_backend：

| 阶段 | 当前写法 | 适配后 |
|------|---------|--------|
| 编译 (direct invoke) | `cd /tmp/op && cmake .. && make` | `exec_backend run "cd /tmp/op && cmake .. && make" --env` |
| 编译 (full operator) | `bash build.sh --pkg --soc=xxx` | `exec_backend run "bash build.sh --pkg" --env` |
| 运行 | `./build/op_binary` | `exec_backend run "./build/op_binary" --docker --env` |
| 测试数据生成 | `python3 scripts/gen_data.py` | `exec_backend run "python3 scripts/gen_data.py" --docker` |
| 精度验证 | `python3 scripts/verify_result.py` | `exec_backend run "python3 scripts/verify_result.py" --docker` |

### 2.3 remote 模式下额外步骤

remote 模式需要在编译前上传代码、运行前 docker cp：

```
1. exec_backend deploy ./project/ /tmp/project/     # 上传所有文件到宿主机
2. exec_backend run "cmake .. && make -j" --env      # 宿主机编译
3. exec_backend run "docker cp /tmp/project container:/tmp/"  # 拷贝到容器
4. exec_backend run "./build/my_op" --docker --env    # 容器内运行
5. exec_backend run "python3 verify.py" --docker      # 容器内验证
```

local 模式下 deploy/docker cp 会被忽略（本地直接执行）。

## 4. 文件同步策略

### 4.1 首次部署

skeleton 生成或代码修改完成后，全量同步：

```
exec_backend deploy ./output/my_op/ /tmp/my_op/ --exclude build __pycache__ .git
```

### 4.2 增量更新

compile-debugger / precision-debugger 修改单个文件后，只上传变更文件：

```
exec_backend upload ./output/my_op/my_op.cpp /tmp/my_op/my_op.cpp
```

Agent 负责跟踪哪些文件被修改，exec_backend 不做文件变更检测。

### 4.3 结果回收

运行结束后，下载输出文件：

```
exec_backend download /tmp/my_op/output/z.bin ./output/my_op/output/z.bin
```

### 4.4 local 模式下的行为

`upload`/`download`/`deploy` 在 local 模式下退化为 `cp` / `shutil.copytree`。如果源和目标相同，直接跳过（no-op）。

## 4. 错误处理和调试

### 4.1 编译错误

```
ExecResult(returncode=2, stderr="error: use of undeclared identifier 'foo'")
```

Agent 收到 ExecResult 后：
1. 检查 returncode != 0 → 编译失败
2. stderr 传给 compile-debugger agent（和现在一样）
3. compile-debugger 修改代码后，Agent 调用 `exec_backend upload` 同步修改后的文件
4. 重新编译

**不变**：compile-debugger 的工作方式不变，只是执行命令从直接 bash 变成 exec_backend。

### 4.2 超时处理

| 操作 | local 默认 | remote 默认 | 说明 |
|------|-----------|------------|------|
| 编译 | 120s | 180s | remote 多了网络延迟 |
| 运行 | 30s | 90s | tunnel 链路较长 |
| upload | N/A | 30s | 单文件 |
| deploy | N/A | 120s | 整目录 |

超时后返回 `ExecResult(returncode=-1, stderr="timeout after Ns")`，Agent 可选择重试或上报用户。

### 4.3 连接断开

`health_check()` 方法检测 tunnel 连通性。如果连接断开：

1. 返回错误信息给 Agent
2. Agent 向用户报告："远程连接中断，请检查 cloudflared 隧道是否运行"
3. **不自动重试**，不回退到 local（避免在没有 NPU 的环境误执行）

## 5. 与现有组件的关系

### 5.1 compile-debugger / precision-debugger

这些 agent 修改代码后需要重新编译和运行。适配方式：

```
修改本地代码 → upload 修改的文件 → exec 编译 → exec 运行 → download 结果
```

Agent 不需要知道是 local 还是 remote，只调 exec_backend API。

### 5.2 cannsim skill

cannsim 是独立的仿真路径，不经过 exec_backend。三者并列关系：

```
执行方式选择：
  ├── exec_backend local    → 本机 CANN 环境直接编译运行
  ├── exec_backend remote   → 远程 Ascend 950 编译运行
  └── cannsim skill         → 本地 CANN 仿真器（无需 NPU）
```

### 5.3 config 统一

`remote-exec.json` 是 remote 模式的配置。local 模式使用 `config.yaml` 中的 `cann.home` 路径。

## 6. 实现范围

### Phase 1（核心）
- `scripts/fusion_ops/exec_backend/` 模块
- `ExecBackend` 基类 + `LocalBackend` + `RemoteBackend`
- CLI 入口（`python -m scripts.fusion_ops.exec_backend`）
- 单元测试

### Phase 2（集成）
- 更新 SKILL.md 中的示例命令
- 更新 CLAUDE.md 环境检测流程
- 更新 workflow 模板中的编译/运行命令

### Phase 3（未来）
- experiment framework 中的 `EvalBackend` 与 `ExecBackend` 对齐
- 多远程服务器支持
