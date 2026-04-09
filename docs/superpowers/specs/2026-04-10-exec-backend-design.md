# Exec Backend：统一执行后端设计

## 概述

为算子开发 workflow 提供统一的执行抽象层，使编译/运行/验证步骤在不同执行环境（本地、远程）下使用完全相同的调用方式。Workflow 不感知执行后端的类型。

## 问题

当前 workflow 中编译/运行/验证命令直接通过 shell 执行，隐含假设本地有 CANN SDK 和 NPU 设备。在 CloudIDE 等无 NPU 环境下，需要通过隧道转发到远程服务器执行。但这不应该改变 workflow 的逻辑——agent 应该用相同的方式执行命令，由底层决定在哪里跑。

## 设计原则

**Workflow 不感知后端**：workflow 只描述"做什么"（编译、运行、验证），不关心"在哪做"。同一条命令，local 模式直接 subprocess 执行，remote 模式自动处理文件同步、docker cp、tunnel 转发。

## 三种执行后端

| 后端 | 适用场景 | 入口 |
|------|---------|------|
| `local` | 本地有 CANN + NPU（如开发机） | subprocess |
| `remote` | NPU 在远程（如 CloudIDE → Ascend 服务器） | HTTP tunnel |
| `cannsim` | 本地 CANN 仿真（仅 ascend950） | 独立 skill，不纳入本设计 |

## 语义化接口

核心设计变更：**不暴露 `--docker`、`--env` 等机制细节，而是提供语义化的操作。**

### Python API

```python
class ExecBackend(ABC):
    """统一执行后端。Workflow 通过此接口执行所有命令。"""

    @abstractmethod
    def compile(self, cmd: str, *, timeout: int = 180) -> ExecResult:
        """编译算子。
        
        语义：在有 CANN 工具链的环境中执行编译命令。
        - local: subprocess + source CANN env
        - remote: SSH 到宿主机 + source CANN env
        """

    @abstractmethod
    def run(self, cmd: str, *, timeout: int = 60) -> ExecResult:
        """运行算子 kernel。
        
        语义：在有 NPU 设备的环境中执行命令。
        - local: subprocess（本机有 NPU）
        - remote: docker exec 到容器（容器有 NPU 设备挂载）
        """

    @abstractmethod
    def verify(self, cmd: str, *, timeout: int = 60) -> ExecResult:
        """验证精度。
        
        语义：在有 Python + numpy 且能访问输出文件的环境中执行。
        - local: subprocess
        - remote: docker exec（结果文件在容器内）
        """

    @abstractmethod
    def sync(self, local_dir: str, remote_dir: str) -> None:
        """同步项目文件到执行环境。
        
        - local: no-op（或 cp，如果路径不同）
        - remote: SFTP 上传到宿主机
        """

    @abstractmethod
    def sync_file(self, local_path: str, remote_path: str) -> None:
        """同步单个文件。用于 debugger 修改后增量更新。"""

    @abstractmethod
    def fetch(self, remote_path: str, local_path: str) -> None:
        """从执行环境取回文件（如精度测试结果）。"""

    @abstractmethod
    def health_check(self) -> bool:
        """检查后端是否可用。"""
```

### 3. 两个实现

#### LocalBackend

| 方法 | 行为 |
|------|------|
| `compile(cmd)` | `subprocess.run(f"bash -c 'source {cann}/set_env.sh && {cmd}'")` |
| `execute(cmd)` | `subprocess.run(f"bash -c '{cmd}'")` |
| `verify(cmd)` | `subprocess.run(f"bash -c '{cmd}'")` |
| `sync(local, remote)` | `shutil.copytree` 或 no-op（如果路径相同） |
| `sync_file(local, remote)` | `shutil.copy2` 或 no-op |
| `fetch(remote, local)` | `shutil.copy2` 或 no-op |

#### RemoteBackend

| 方法 | 行为 |
|------|------|
| `compile(cmd)` | `sync` → POST `/exec {"cmd": cmd, "env": true}` |
| `execute(cmd)` | `docker_cp` → POST `/exec {"cmd": cmd, "docker": true, "env": true}` |
| `verify(cmd)` | POST `/exec {"cmd": cmd, "docker": true}` |
| `sync(local, remote)` | POST `/deploy` |
| `sync_file(local, remote)` | POST `/upload` (base64) |
| `fetch(remote, local)` | POST `/download` → 写本地文件 |

关键：RemoteBackend 的 `compile()` 自动先同步文件，`execute()` 自动先 `docker cp`。调用方无需关心这些。

### 4. CLI 接口

```bash
# 语义化命令——workflow 中使用这些
python -m scripts.fusion_ops.exec_backend compile "cd /tmp/my_op && cmake .. && make -j"
python -m scripts.fusion_ops.exec_backend execute "./build/my_op"
python -m scripts.fusion_ops.exec_backend verify  "python3 scripts/verify_result.py"

# 文件操作——供 Agent 在修改代码后同步
python -m scripts.fusion_ops.exec_backend sync ./output/my_op /tmp/my_op
python -m scripts.fusion_ops.exec_backend sync-file ./my_op.cpp /tmp/my_op/my_op.cpp
python -m scripts.fusion_ops.exec_backend fetch /tmp/my_op/output/z.bin ./z.bin

# 诊断
python -m scripts.fusion_ops.exec_backend health
```

### 5. 各 backend 对 CLI 命令的处理

| CLI 命令 | LocalBackend | RemoteBackend |
|----------|-------------|---------------|
| `compile "cmd"` | `bash -c "source $CANN/set_env.sh && cmd"` | POST `/exec {"cmd", "env": true}` |
| `execute "cmd"` | `bash -c "cmd"` | docker cp → POST `/exec {"cmd", "docker": true, "env": true}` |
| `verify "cmd"` | `bash -c "cmd"` | POST `/exec {"cmd", "docker": true}` |
| `sync dir remote` | copytree（或 no-op 如果同路径） | POST `/deploy` |
| `sync-file f r` | copy（或 no-op） | POST `/upload` |
| `fetch r l` | copy（或 no-op） | POST `/download` |
| `health` | 检查 CANN 路径是否存在 | GET `/health` |

## 模块结构

```
scripts/fusion_ops/exec_backend/
├── __init__.py              # create_backend(config_path?) -> ExecBackend
├── base.py                  # ExecBackend(ABC), ExecResult, ExecError
├── local_backend.py         # LocalBackend(ExecBackend)
├── remote_backend.py        # RemoteBackend(ExecBackend)
├── config.py                # load_config(), find_config()
└── __main__.py              # argparse CLI
```

## 接口定义

```python
@dataclass
class ExecResult:
    stdout: str
    stderr: str
    returncode: int

    @property
    def ok(self) -> bool:
        return self.returncode == 0

    def check(self) -> "ExecResult":
        if not self.ok:
            raise ExecError(self)
        return self


class ExecBackend(ABC):
    """统一执行后端。"""

    @abstractmethod
    def compile(self, cmd: str, *, timeout: int = 180) -> ExecResult:
        """在编译环境中执行命令（有 CANN env）。"""

    @abstractmethod
    def execute(self, cmd: str, *, timeout: int = 90) -> ExecResult:
        """在运行环境中执行命令（有 NPU 设备）。"""

    @abstractmethod
    def sync(self, local_dir: str, remote_dir: str) -> None:
        """将本地目录同步到执行环境。"""

    @abstractmethod
    def sync_file(self, local_path: str, remote_path: str) -> None:
        """将单个文件同步到执行环境。"""

    @abstractmethod
    def fetch(self, remote_path: str, local_path: str) -> None:
        """从执行环境取回文件。"""

    @abstractmethod
    def health_check(self) -> bool:
        """检查后端是否可用。"""
```

### 关键设计决策

**compile vs run vs verify 而非通用 exec：**

三个方法对应 workflow 中的三种语义场景，后端可以针对每种场景做不同处理：
- `compile`：需要 CANN SDK → local 用 subprocess，remote 用 SSH 到宿主机
- `execute`：需要 NPU 设备 → local 直接跑，remote 先 docker cp 再 docker exec
- `verify`：需要 Python 环境 + 输出文件 → 同 execute

**sync（文件同步）是显式操作：**

exec_backend 不自动同步文件。Agent 在修改代码后显式调用 `sync`，在需要结果时显式调用 `fetch`。原因：
- 自动同步需要 diff 检测，引入复杂度
- Agent 知道自己改了什么，显式 sync 更可靠
- local 模式下 sync 是 no-op，不影响性能

**docker 是 remote 的实现细节，不暴露给调用方：**

调用方说 `execute("./build/my_op")`，RemoteBackend 内部决定是否需要 docker cp + docker exec。这是 remote 的实现细节，LocalBackend 不需要关心。

## LocalBackend 实现

```python
class LocalBackend(ExecBackend):
    def __init__(self, cann_home: str):
        self.cann_home = cann_home

    def compile(self, cmd, *, timeout=180):
        full_cmd = f"source {self.cann_home}/set_env.sh && {cmd}"
        return self._exec(full_cmd, timeout)

    def execute(self, cmd, *, timeout=60):
        return self._exec(cmd, timeout)

    def verify(self, cmd, *, timeout=30):
        return self._exec(cmd, timeout)

    def sync(self, local_dir, remote_dir):
        if os.path.abspath(local_dir) != os.path.abspath(remote_dir):
            shutil.copytree(local_dir, remote_dir, dirs_exist_ok=True)

    def sync_file(self, local_path, remote_path):
        if os.path.abspath(local_path) != os.path.abspath(remote_path):
            shutil.copy2(local_path, remote_path)

    def fetch(self, remote_path, local_path):
        if os.path.abspath(remote_path) != os.path.abspath(local_path):
            shutil.copy2(remote_path, local_path)

    def health_check(self):
        return os.path.exists(os.path.join(self.cann_home, "set_env.sh"))

    def _exec(self, cmd, timeout=120):
        r = subprocess.run(["bash", "-c", cmd], capture_output=True, text=True, timeout=timeout)
        return ExecResult(r.stdout, r.stderr, r.returncode)
```

### RemoteBackend

```python
class RemoteBackend(ExecBackend):
    def __init__(self, tunnel_url, token, container, cann_path, project_base="/tmp"):
        self.tunnel_url = tunnel_url
        self.token = token
        self.container = container
        self.cann_path = cann_path
        self.project_base = project_base

    def run(self, cmd, timeout=300, docker=False, env=False):
        """底层 HTTP 调用，compile/run/verify 内部使用。"""
        payload = {"cmd": cmd, "docker": docker, "env": env, "timeout": timeout}
        resp = self._post("/exec", payload, timeout=timeout + 10)
        return ExecResult(resp["stdout"], resp["stderr"], resp["returncode"])

    def compile(self, cmd, *, timeout=180):
        return self.run(cmd, timeout=timeout, docker=False, env=True)

    def execute(self, cmd, *, timeout=60):
        # 先 docker cp 同步文件到容器，再执行
        project = self._current_project
        if project:
            self.run(f"docker cp {project} {self.container}:/tmp/", timeout=30)
        return self.run(cmd, timeout=timeout, docker=True, env=True)

    def verify(self, cmd, *, timeout=30):
        return self.run(cmd, timeout=timeout, docker=True, env=False)

    def sync(self, local_dir, remote_dir):
        # POST /deploy 全量上传
        ...

    def sync_file(self, local_path, remote_path):
        # POST /upload base64 上传
        ...

    def fetch(self, remote_path, local_path):
        # POST /download 下载
        ...

    def health_check(self):
        try:
            resp = self._get("/health")
            return resp.get("status") == "ok"
        except:
            return False
```

## 配置

### 配置文件

`skills/ascendc-remote-exec/remote-exec.json`：

```json
{
  "backend": "remote",
  "tunnel_url": "https://sixiang.de5.net",
  "token": "ascend950-dev",
  "container": "chendunyang",
  "cann_path": "/home/zhulei/ascend-toolkit/latest",
  "project_base": "/tmp",
  "timeouts": {
    "compile": 120,
    "execute": 60,
    "verify": 30,
    "sync": 60
  }
}
```

不存在此文件时，默认使用 LocalBackend。

### 配置查找顺序

1. CLI `--config` 参数
2. `skills/ascendc-remote-exec/remote-exec.json`
3. 当前目录 `./remote-exec.json`
4. 未找到 → LocalBackend（使用 `config.yaml` 的 `cann.home`）

## Workflow 适配

### 环境检测（CLAUDE.md 新增第 6 步）

```
6. 检查执行后端
   - 运行 exec_backend health
   - 输出后端类型和状态
   - 例：「执行后端: remote (https://sixiang.de5.net) ✓」
   - 例：「执行后端: local (/home/developer/Ascend/cann) ✓」
```

### Workflow 命令变更

| 步骤 | 之前 | 之后 |
|------|------|------|
| 代码写完后 | 无 | `exec_backend sync ./output/op/ /tmp/op/` |
| 编译 | `bash -c "source env && cmake && make"` | `exec_backend compile "cd /tmp/op && cmake .. && make -j"` |
| 运行 | `./build/op` | `exec_backend run --docker --env "./build/op"` |
| 验证 | `python3 verify_result.py` | `exec_backend verify "python3 scripts/verify_result.py"` |
| 取回结果 | 无 | `exec_backend fetch /tmp/op/output/z.bin ./output/z.bin` |

关键：workflow 只调用 `compile` / `execute` / `verify` / `sync` / `fetch`，**不写 `--docker`，不写 `source env`，不写 `docker cp`**。这些细节由后端内部处理。

### compile-debugger 适配

```
之前：
  1. 读取 stderr 错误信息
  2. 修改本地代码
  3. Bash("cmake && make")

之后：
  1. 读取 stderr 错误信息（ExecResult.stderr）
  2. 修改本地代码
  3. exec_backend sync_file ./modified.cpp /tmp/op/modified.cpp
  4. exec_backend compile "cd /tmp/op && cmake .. && make -j"
```

## 文件同步

### 时机

| 操作 | 谁负责 | 方法 |
|------|--------|------|
| 首次部署代码到远端 | Agent（skeleton 生成后） | `sync(local_dir, remote_dir)` |
| debugger 修改单文件后 | Agent（debugger 修改后） | `sync_file(local, remote)` |
| 获取运行结果 | Agent（verify 后） | `fetch(remote, local)` |

### LocalBackend 行为

所有 sync/fetch 在 local 模式下是 no-op（文件已在本地），或者是简单的 `shutil.copy`（如果 output 路径不同）。

### RemoteBackend 行为

- `sync` → 调用 `/deploy` API（遍历目录，跳过 build/等）
- `sync_file` → 调用 `/upload` API（单文件 base64）
- `fetch` → 调用 `/download` API（base64 返回）
- `execute` 内部自动做 `docker cp`（从宿主机到容器）

## 错误处理

### ExecResult

```python
@dataclass
class ExecResult:
    stdout: str
    stderr: str
    returncode: int

    @property
    def ok(self) -> bool:
        return self.returncode == 0
```

所有方法统一返回 ExecResult。Agent 检查 `result.ok` 决定下一步。

### 超时

超时返回 `ExecResult(returncode=-1, stderr="timeout after Ns")`。

### 连接中断

RemoteBackend 连接失败时 `health()` 返回 False。`create_backend()` 会先调用 `health()`，失败则抛出 `BackendUnavailableError`，Agent 提示用户检查隧道。**不自动降级到 local。**

### 与 compile-debugger 的交互

compile-debugger 不需要改变行为：
1. 收到编译失败的 ExecResult
2. 分析 stderr，修改本地代码
3. 调用 `sync_file` 上传修改的文件（local 模式下是 no-op）
4. 调用 `compile` 重新编译
5. 检查结果

## CLI 接口

```bash
# 语义化命令
python -m scripts.fusion_ops.exec_backend compile "cmake .. && make -j"
python -m scripts.fusion_ops.exec_backend execute "./build/my_op"
python -m scripts.fusion_ops.exec_backend verify "python3 verify_result.py"

# 文件操作
python -m scripts.fusion_ops.exec_backend sync ./local_dir /tmp/remote_dir
python -m scripts.fusion_ops.exec_backend sync-file ./local.asc /tmp/op/local.asc
python -m scripts.fusion_ops.exec_backend fetch /tmp/op/output/z.bin ./z.bin

# 状态
python -m scripts.fusion_ops.exec_backend health
python -m scripts.fusion_ops.exec_backend info   # 输出当前 backend 类型和配置
```

## 不在范围内

- cannsim 仿真集成（保持独立 skill）
- experiment framework 的 EvalBackend 统一（后续阶段）
- 多远程服务器负载均衡
- 自动文件变更检测和同步

## 实现计划

### Phase 1：核心模块
- base.py：ExecBackend ABC、ExecResult
- local_backend.py：LocalBackend
- remote_backend.py：RemoteBackend
- config.py：配置加载
- __main__.py：CLI 入口

### Phase 2：Workflow 适配
- 更新 SKILL.md
- 更新 CLAUDE.md 环境检测
- 更新 workflow 模板中的命令示例

### Phase 3：Agent 适配
- compile-debugger 通过 exec_backend 编译
- precision-debugger 通过 exec_backend 运行和验证
