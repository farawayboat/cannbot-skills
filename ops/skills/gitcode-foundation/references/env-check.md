# 环境预检（Step 0）

GitCode 相关 skill 在执行任何业务步骤之前，必须先完成环境预检。预检失败时应**立即**停止并通过 AskUserQuestion 询问用户，而不是带着不完整的环境继续往下走（否则常见症状：API 401、网络超时、克隆卡死、行号偏移等问题会延迟暴露，浪费排查成本）。

预检遵循一个原则：**能本地解决的不打扰用户，缺了用户才知道的关键输入立刻问**。

---

## 预检项

### 1. Token（必检）

按以下顺序探测：

1. 用户当前消息中是否直接提供了 token（关键词：`token=...`、`access_token=...`、形如 `gitcode_pat_*` 或 32+ 位字母数字串）
2. 环境变量 `GITCODE_TOKEN`：`echo "${GITCODE_TOKEN:+set}"`（只判断是否存在，不打印明文）
3. 都没有 → 通过 AskUserQuestion 询问用户

询问示例：

```
问题: 未检测到 GitCode Token，需要你提供以继续。
选项:
  - 我现在提供 token（在下一条消息中输入）
  - 已配置环境变量，让我重试一次
  - 取消本次操作
```

拿到 token 后**只在当前会话临时使用**，不写入任何文件、不写入日志明文。日志中只记录"已获取 token（来源：env / user / arg）"。

### 2. Git 与基础工具（必检）

```bash
command -v git >/dev/null 2>&1 || echo "MISSING: git"
command -v curl >/dev/null 2>&1 || echo "MISSING: curl"
command -v python3 >/dev/null 2>&1 || echo "MISSING: python3"
```

任一缺失 → AskUserQuestion 告知用户需要安装，并询问是否继续。

### 3. 网络与代理（按需）

GitCode 在国内通常**无需走代理**，且代理常导致 git clone 卡住或 401。预检时：

```bash
# 仅检查是否设置了代理，不主动改全局环境
env | grep -iE '^(http|https|all)_proxy=' || echo "no proxy in env"
```

如果检测到 `http_proxy` / `https_proxy` 指向非 GitCode 可达地址，在执行 `git clone` 前临时禁用：

```bash
unset http_proxy https_proxy HTTP_PROXY HTTPS_PROXY
git -c http.proxy= -c https.proxy= clone --depth=500 https://gitcode.com/{owner}/{repo}.git ...
```

> 这是已经通过用户反馈固化下来的实践（git clone 不使用网络代理），无需再就此询问用户。

### 4. 临时目录（必检）

确认 `/tmp` 可写：

```bash
test -w /tmp || echo "MISSING: /tmp not writable"
```

不可写 → AskUserQuestion 询问替代路径（如 `~/tmp`）。

### 5. 输出目录（仅 pr-to-design-doc / 需要落盘的 skill）

确认目标输出目录（如 `./docs/`、用户指定路径）的父目录存在且可写。不存在则 `mkdir -p` 创建，无权限则 AskUserQuestion 询问替代路径。

---

## 预检报告格式

预检完成后，向用户输出一段简短的可视化报告（不要 AskUserQuestion，除非有项目失败）：

```
环境预检
  ✅ Token: 已获取（来源：env GITCODE_TOKEN）
  ✅ Git: git version 2.39.2
  ✅ Curl: 可用
  ✅ Python: python3 3.10.12
  ✅ /tmp: 可写
  ✅ 代理: 未设置（git clone 将直连 gitcode.com）
预检通过，开始执行 ...
```

任一项失败时，必须**先通过 AskUserQuestion 解决该项**，不要带着失败项继续。

---

## 何时复用预检

- 同一会话内首次执行 GitCode skill 时必检
- 后续 skill 调用如果是同一 token、同一会话，可跳过 token 询问，但仍打印一行"沿用上次会话 token"以便用户知情
- 如果中途出现 401 / 403，立即重新走预检的"询问用户提供新 token"分支，而不是反复重试

---

## 反模式

- ❌ 跳过预检直接 `curl ... ?access_token=$GITCODE_TOKEN`，让 401 自然暴露
- ❌ 把多个预检失败项打包到一条 AskUserQuestion 里（违反"一次只问一个"的原则）
- ❌ 在日志中打印 token 明文
- ❌ 自动写入 token 到 `~/.bashrc` 或任何持久化文件
- ❌ 检测到代理后没有临时禁用就开始 git clone
