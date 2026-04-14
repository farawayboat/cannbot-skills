---
name: ascendc-remote-exec
description: Execute AscendC operator build/run/test on a remote Ascend 950 NPU device via HTTP relay (cloudflared tunnel). Use when the dev environment cannot SSH directly to the Ascend server.
---

# Remote Execution on Ascend Device

通过 cloudflared 隧道在远程 Ascend 950 设备上编译、运行和验证算子。

## Architecture

```
CloudIDE  ──curl──>  cloudflared tunnel  ──>  Windows local_api.py  ──SSH──>  Ascend 950
                                                                               ├─ Host: compile
                                                                               └─ Docker: run
```

## Step 0: 读取配置并确认（必须先做）

配置文件路径：`skills/ascendc-remote-exec/remote-exec.json`

读取后向用户确认：

```
远程执行配置：
  隧道: https://sixiang.de5.net
  Token: ascend950-dev
  服务器: 123.60.114.41:40012
  SSH 用户: qianzehong
  容器: chendunyang

是否使用此配置？隧道地址是否有变化？
```

用户确认后再执行后续步骤。

## Step 0.5: 统一健康检查入口（推荐）

优先通过统一 backend 入口检查远端可用性，而不是手工 curl / ssh 试错：

```bash
python -m scripts.fusion_ops.exec_backend health
```

结果解释：
- `OK: RemoteBackend`：远程后端可用，可以继续走远程上传/编译/运行
- `OK: LocalBackend`：远端不可用，backend 已自动降级到本地；本轮任务应直接切到本地执行
- `FAIL:*` 或命令超时：按远端不可用处理，不再继续人工探测 tunnel / ssh

规则：
- 一旦降级到本地，本轮任务内保持本地模式，除非用户明确要求重新尝试远程
- 远端不可用不是任务失败，只是执行后端切换

## API 接口

所有请求需带 `Authorization: Bearer <token>` 头。

### POST /exec — 远程执行命令

```bash
curl -s -m 120 -X POST "$TUNNEL/exec" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN" \
  -d '{"cmd": "<command>", "docker": false, "env": false, "timeout": 300}'
```

- `docker: true` → 自动包装为 `docker exec <container> bash -c '...'`
- `env: true` → 自动在命令前加 `source <cann_path>/set_env.sh`

### POST /upload — 上传文件（base64）

```bash
B64=$(base64 -w0 local_file)
curl -s -X POST "$TUNNEL/upload" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN" \
  -d "{\"remote_path\":\"/tmp/my_op/file\",\"content_base64\":\"$B64\"}"
```

### POST /download — 下载文件（返回 base64）

```bash
curl -s -X POST "$TUNNEL/download" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN" \
  -d '{"remote_path": "/tmp/my_op/output/z.bin"}'
```

### GET /health — 健康检查（无需 token）

## 标准开发流程

```bash
TUNNEL="https://sixiang.de5.net"
TOKEN="ascend950-dev"
AUTH="Authorization: Bearer $TOKEN"

# 1. 上传代码
for f in *.asc CMakeLists.txt scripts/*.py; do
  B64=$(base64 -w0 "$f")
  curl -s -X POST "$TUNNEL/upload" -H "$AUTH" -H "Content-Type: application/json" \
    -d "{\"remote_path\":\"/tmp/<op>/$(basename $f)\",\"content_base64\":\"$B64\"}"
done

# 2. 编译（宿主机 + CANN 环境）
curl -s -m 120 -X POST "$TUNNEL/exec" -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"cmd":"cd /tmp/<op> && rm -rf build && mkdir build && cd build && cmake .. && make -j","env":true,"timeout":120}'

# 3. 拷贝到容器
curl -s -X POST "$TUNNEL/exec" -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"cmd":"docker cp /tmp/<op> chendunyang:/tmp/"}'

# 4. 运行（容器内）
curl -s -m 60 -X POST "$TUNNEL/exec" -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"cmd":"cd /tmp/<op> && ./build/<binary>","docker":true,"env":true}'

# 5. 验证
curl -s -m 30 -X POST "$TUNNEL/exec" -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"cmd":"cd /tmp/<op> && python3 scripts/verify_result.py","docker":true}'
```

## 配置

唯一配置文件：`skills/ascendc-remote-exec/remote-exec.json`

支持的 SSH 凭据写法：
- `server.user` + `server.password`
- 顶层 `user` + `password`
- `ssh.user` + `ssh.pass`

Codex 当前实现会把以上任意一种配置归一化为 `/exec` 请求中的 `ssh` 字段。

```json
{
  "tunnel_url": "https://sixiang.de5.net",
  "token": "ascend950-dev",
  "server": {
    "host": "123.60.114.41",
    "port": 40012,
    "user": "qianzehong",
    "password": "qianzehong",
    "container": "chendunyang"
  },
  "cann_path": "/home/zhulei/ascend-toolkit/latest",
  "npu_arch": "dav-3510",
  "project_base": "/tmp"
}
```

## 关键约束

- **宿主机编译，容器运行** — 宿主机有 CANN SDK，容器有 NPU 设备
- **编译后需 docker cp** — 宿主机编译产物要拷贝到容器
- **curl 必须加 `--max-time`** — 隧道链路长，建议编译 120s，运行 60s
- **认证** — 所有请求（除 /health）需带 `Authorization: Bearer <token>`
- **隧道地址固定** — `https://sixiang.de5.net` 是自定义域名，不会变

## 故障排查

| 现象 | 原因 | 解决 |
|------|------|------|
| SSL handshake failure | 证书未生效或代理拦截 | 等几分钟重试，或用 `--resolve` 绕 DNS |
| 401 Unauthorized | token 不对 | 检查 remote-exec.json 的 token 字段 |
| `libascendcl.so: cannot open` | 容器内未加载 CANN 环境 | 加 `"env": true` |
| curl 超时 | 隧道链路长 | 加大 `--max-time` |
