# Execution Backend Abstraction Design

## Problem

当前系统有三种执行方式，但没有统一的抽象层：

1. **本地执行** — 开发机上直接跑 bash 命令（编译+运行）
2. **cannsim 仿真** — 本地 cannsim 模拟器（仅 ascend950）
3. **远程真机** — 通过 cloudflared tunnel 连接远程 Ascend 950

每种方式散落在 workflow、SKILL、agent 各处，Agent 需要 case-by-case 判断该怎么执行命令。增加新后端（如新增一台远程机器）需要改多处代码。

## Decision

引入 `ExecBackend` 抽象，作为 Python 模块放在 `scripts/fusion_ops/exec_backend/`。所有编译、运行、文件传输操作通过统一接口完成。

## Architecture

```
scripts/fusion_ops/exec_backend/
├── __init__.py          # create_backend() factory
├── base.py              # ExecBackend 抽象基类
├── local.py             # LocalBackend — subprocess
├── remote.py            # RemoteBackend — tunnel API
└── config.py            # 配置加载
```

### 接口设计

```python
class ExecBackend(ABC):
    """统一执行后端接口"""

    @abstractmethod
    def run(self, cmd: str, timeout: int = 300,
            env: bool = False, docker: bool = False) -> ExecResult:
        """执行 shell 命令，返回 (stdout, stderr, returncode)"""

    @abstractmethod
    def upload(self, local_path: str, remote_path: str) -> None:
        """上传文件到执行环境"""

    @abstractmethod
    def download(self, remote_path: str, local_path: str) -> None:
        """从执行环境下载文件"""

    @abstractmethod
    def deploy_dir(self, local_dir: str, remote_dir: str) -> int:
        """上传整个目录，返回文件数"""

@dataclass
class ExecResult:
    stdout: str
    stderr: str
    returncode: int
```

### 两个实现

**LocalBackend** — 直接 `subprocess.run()`，upload/download 就是 `shutil.copy`。

**RemoteBackend** — 读取 `remote-exec.json`，通过 HTTP API 调用 tunnel。

### 工厂函数

```python
def get_backend(config_path=None) -> ExecBackend:
    """根据配置返回合适的 backend"""
    # 如果有 remote-exec.json 且 tunnel 可用 → RemoteBackend
    # 否则 → LocalBackend
```

## 与 workflow 的集成

### 当前流程中的使用点

算子开发 workflow 中有三类需要执行的操作：

1. **编译** — `cmake && make` 或 `build.sh`
2. **运行** — 执行编译产物，跑算子
3. **验证** — 跑 verify_result.py 检查精度

这三处目前在 workflow 里是直接写 bash 命令。统一后改为通过 exec_backend 调用。

### workflow 适配

在 CLAUDE.md / workflow 文件中，将执行步骤改为：

```
编译步骤：
  python scripts/fusion_ops/exec_backend exec --env \
    "cd /tmp/<op> && rm -rf build && mkdir build && cd build && cmake .. && make -j"

运行步骤：
  python scripts/fusion_ops/exec_backend.py exec --docker --env \
    "cd /tmp/<op> && ./build/<op>"

验证步骤：
  python scripts/fusion_ops/exec_backend.py exec --docker \
    "cd /tmp/<op> && python3 scripts/verify_result.py"
```

### 三种执行后端对比

| 维度 | local | cannsim | remote-device |
|------|-------|---------|---------------|
| 适用场景 | 本地有 CANN + NPU | 本地有 CANN，无 NPU | 远程有 NPU |
| 编译位置 | 本地 | 本地 | 远程宿主机 |
| 运行位置 | 本地 | 本地 cannsim | 远程 Docker 容器 |
| 精度验证 | 本地 | cannsim 输出 | 远程容器 |
| 文件传输 | 无需 | 无需 | 需上传/下载 |
| 配置 | 无 | CANN 路径 | tunnel URL + token |

### 配置方式

统一在 `remote-exec.json` 中：

```json
{
  "backend": "remote",
  "tunnel_url": "https://sixiang.de5.net",
  "token": "ascend950-dev",
  "container": "chendunyang",
  "cann_path": "/home/zhulei/ascend-toolkit/latest",
  "project_dir": "/tmp"
}
```

`backend` 字段可选值：`local` | `remote`。cannsim 走独立的 skill。

### exec_backend.py CLI 接口

```
# 执行命令
python exec_backend.py exec "hostname"
python exec_backend.py exec --docker "ls /tmp"
python exec_backend.py exec --env "cmake .. && make -j4"
python exec_backend.py exec --docker --env "cd /tmp/my_op && ./build/my_op"

# 文件操作
python exec_backend.py upload local.asc /tmp/my_op/main.asc
python exec_backend.py download /tmp/my_op/output/z.bin ./z.bin
python exec_backend.py deploy ./my_op/ /tmp/my_op/
```

### Agent 侧的变化

当前 SKILL.md 里写的是裸 curl 命令。引入 exec_backend.py 后，Agent 在 workflow 中只需调用：

```bash
python scripts/fusion_ops/exec_backend.py exec --env "cd /tmp/<op> && cmake .. && make -j"
```

无需关心 backend 是 local 还是 remote。

### 配置

统一使用 `skills/ascendc-remote-exec/remote-exec.json`：

```json
{
  "backend": "remote",
  "tunnel_url": "https://xxx.trycloudflare.com",
  "token": "ascend950-dev",
  "container": "chendunyang",
  "cann_path": "/home/zhulei/ascend-toolkit/latest",
  "npu_arch": "dav-3510",
  "project_base": "/tmp"
}
```

`backend` 字段决定行为：
- `"local"` — 本地 subprocess
- `"remote"` — 通过 tunnel API

### 不改什么

- `cannsim` skill 保持独立，不纳入 exec_backend（cannsim 是仿真，不是真机执行，流程完全不同）
- experiment framework 的 `EvalBackend` 暂不改动（experiment 可以后续接入 exec_backend）
- Windows 端 `local_api.py` 不改，它是远端服务，exec_backend.py 是客户端

现在的问题是：**你觉得这个设计方向对吗？有什么需要调整的？**