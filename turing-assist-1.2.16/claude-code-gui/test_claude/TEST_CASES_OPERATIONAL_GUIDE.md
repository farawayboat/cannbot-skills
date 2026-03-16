# Claude Code GUI 性能提升测试用例操作文档

## 文档信息

| 项目 | 内容 |
|------|------|
| 文档版本 | v1.0 |
| 创建日期 | 2026-01-28 |
| 适用版本 | Claude Code GUI v1.5.12+ |
| 测试负责人 | 待定 |
| 审核人 | 待定 |

---

## 测试环境信息

### 硬件环境要求

| 组件 | 配置要求 | 实际配置 |
|------|----------|----------|
| CPU | Intel Core i7-11800H 或同等性能 | _________________ |
| 内存 | 32GB DDR4 | _________________ |
| 存储 | NVMe SSD 1TB | _________________ |
| 操作系统 | Windows 11 Pro | _________________ |

### 软件环境要求

| 组件 | 版本要求 | 实际版本 |
|------|----------|----------|
| Node.js | 22.21.1 | _________________ |
| VS Code | 1.94.0+ | _________________ |
| Claude CLI | 最新版本 | _________________ |
| TypeScript | 5.6+ | _________________ |

### 测试配置

```json
{
  "claudeCodeGui.performance.processPoolSize": 3,
  "claudeCodeGui.performance.idleTimeout": 300000,
  "claudeCodeGui.performance.maxContextTokens": 2000,
  "claudeCodeGui.timeout": 180000,
  "claudeCodeGui.claude.model": "claude-sonnet-4-5-20250929",
  "claudeCodeGui.performance.enableProcessPool": true,
  "claudeCodeGui.performance.enableContextCompression": true,
  "claudeCodeGui.performance.sessionSyncEnabled": true,
  "claudeCodeGui.performance.cacheL1Size": 50,
  "claudeCodeGui.performance.cacheL2Size": 200,
  "claudeCodeGui.performance.cacheL3Size": 500,
  "claudeCodeGui.performance.cacheTTLMinutes": 60,
  "claudeCodeGui.performance.sessionSyncInterval": 1000
}
```

---

## 测试用例列表

### 1. 进程池复用机制测试

#### TC-PP-001: 进程池初始化测试

| 项目 | 内容 |
|------|------|
| 用例ID | TC-PP-001 |
| 测试模块 | 进程池复用机制 |
| 测试类型 | 功能测试 |
| 优先级 | P0 |
| 预估时间 | 5分钟 |

**前置条件:**
- 已安装 Claude Code GUI 扩展
- VS Code 配置中 `enableProcessPool` 设置为 `true`
- `processPoolSize` 设置为 `3`

**操作步骤:**
1. 打开 VS Code
2. 按 `Ctrl+Shift+P` 打开命令面板
3. 执行 `Open Claude Code GUI` 命令
4. 打开 VS Code 输出通道（View > Output > 选择 "Claude Code GUI"）
5. 观察输出通道中的初始化日志，验证以下内容：
   - 扩展激活成功
   - 性能配置信息显示正确（Process Pool Enabled、Process Pool Size 等）
   - ClaudeService 初始化成功
6. 在聊天界面发送一个测试消息："Hello"
7. 观察输出通道中是否有进程池相关的日志信息：
   - "========== PROCESS POOL MODE =========="
   - "Process pool enabled, using process pool for message sending"
   - "========== PROCESS POOL INITIALIZATION =========="
   - "Process pool configuration"
   - "Creating new process instance"
   - "Process created with PID"

**预期结果:**
- VS Code 输出通道显示扩展成功激活
- 输出通道中显示 "All services initialized" 消息
- 聊天界面成功打开
- 发送测试消息后，输出通道中显示进程池初始化日志（如果启用）
- 输出通道无错误日志

**实际结果:**
- [ ] VS Code 输出通道显示扩展成功激活
- [ ] 输出通道中显示 "All services initialized" 消息
- [ ] 聊天界面成功打开
- [ ] 发送测试消息后，输出通道中显示进程池初始化日志（如果启用）
- [ ] 输出通道无错误日志

**测试人员签名:** _________________  **测试日期:** _________________

---

#### TC-PP-002: 进程复用验证测试

| 项目 | 内容 |
|------|------|
| 用例ID | TC-PP-002 |
| 测试模块 | 进程池复用机制 |
| 测试类型 | 功能测试 |
| 优先级 | P0 |
| 预估时间 | 10分钟 |

**前置条件:**
- 进程池已成功初始化
- 至少有一个空闲进程实例

**操作步骤:**
1. 在 Claude Code GUI 聊天界面发送第一个请求："写一个简单的 Python Hello World 函数"
2. 打开 VS Code 输出通道（View > Output > 选择 "Claude Code GUI"）
3. 在日志中查找以下信息，记录处理该请求的进程实例 ID：
   - "[ProcessInstance] ========== SENDING MESSAGE =========="
   - "[ProcessInstance] Instance ID: process-XXXXX"
4. 等待第一个请求完成
5. 立即发送第二个请求："解释 React Hooks 的工作原理"
6. 在日志中查找第二个请求的进程实例 ID
7. 重复步骤 5-6，发送第三个请求："如何优化数据库查询性能？"
8. 对比三个请求使用的进程实例 ID
9. 验证日志中是否显示进程复用：
   - "[ProcessPool] ✅ Returning existing instance: process-XXXXX"
   - 没有 "[ProcessPool] Creating new process instance" 的日志

**预期结果:**
- 所有三个请求都由同一个进程实例处理（进程复用）
- 进程实例 ID 保持一致
- 日志显示 "✅ Returning existing instance" 而非 "Creating new process instance"
- 没有创建新的进程实例
- 所有请求都成功完成
- 日志中显示会话计数递增："[ProcessInstance] Session count updated: 1, 2, 3"

**实际结果:**
- [ ] 进程复用成功
- [ ] 进程实例 ID 一致
- [ ] 日志显示 "Returning existing instance"
- [ ] 无新进程创建
- [ ] 所有请求成功
- [ ] 会话计数递增正确

**测试人员签名:** _________________  **测试日期:** _________________

---

#### TC-PP-003: 进程池负载均衡测试

| 项目 | 内容 |
|------|------|
| 用例ID | TC-PP-003 |
| 测试模块 | 进程池复用机制 |
| 测试类型 | 功能测试 |
| 优先级 | P1 |
| 预估时间 | 15分钟 |

**前置条件:**
- 进程池已成功初始化，配置为 3 个进程实例
- 所有进程实例处于空闲状态

**操作步骤:**
1. 打开 VS Code 输出通道（View > Output > 选择 "Claude Code GUI"）
2. 同时发送 5 个并发请求（使用多个浏览器标签页或脚本）
   - 请求1: "写一个快速排序算法"
   - 请求2: "解释 JavaScript 闭包"
   - 请求3: "创建一个 React 组件"
   - 请求4: "编写单元测试"
   - 请求5: "优化 SQL 查询"
3. 在日志中记录每个请求分配到的进程实例 ID：
   - 查找 "[ProcessInstance] ========== SENDING MESSAGE =========="
   - 记录每个请求的 "[ProcessInstance] Instance ID: process-XXXXX"
4. 观察进程池的负载分配情况：
   - 查找 "[ProcessPool] Getting available process instance..."
   - 查找 "[ProcessPool] Current pool size: X / 3"
   - 查找 "[ProcessPool] Instance process-X: active, session count = Y"
5. 验证日志中是否显示进程池初始化：
   - "[ProcessPool] ========== PROCESS POOL INITIALIZATION =========="
   - "[ProcessPool] Configuration: {maxInstances: 3, ...}"
   - "[ProcessPool] ✅ Process pool initialized successfully"
6. 等待所有请求完成

**预期结果:**
- 5 个请求被分配到 3 个进程实例上
- 每个进程实例处理的请求数量相对均衡（1-2个）
- 日志显示进程池初始化成功
- 日志显示每个进程实例的会话计数
- 没有进程实例被过度分配（超过 3 个请求）
- 所有请求都成功完成
- 日志显示 "[ProcessPool] ✅ Created and returning new instance" 或 "[ProcessPool] ✅ Returning existing instance"

**实际结果:**
- [ ] 负载分配均衡
- [ ] 进程池初始化日志正确
- [ ] 会话计数显示正确
- [ ] 无过度分配
- [ ] 所有请求成功
- [ ] 进程分配日志正确

**测试人员签名:** _________________  **测试日期:** _________________

---

#### TC-PP-004: 进程空闲超时清理测试

| 项目 | 内容 |
|------|------|
| 用例ID | TC-PP-004 |
| 测试模块 | 进程池复用机制 |
| 测试类型 | 功能测试 |
| 优先级 | P1 |
| 预估时间 | 10分钟 |

**前置条件:**
- 进程池已成功初始化
- `idleTimeout` 配置为 60000ms（1分钟，用于测试）

**操作步骤:**
1. 打开 VS Code 设置（Ctrl+,），找到 Claude Code GUI 配置
2. 修改 `claudeCodeGui.performance.idleTimeout` 设置为 60000（1分钟）
3. 重启 VS Code 使配置生效
4. 打开 VS Code 输出通道（View > Output > 选择 "Claude Code GUI"）
5. 发送一个请求："Hello"，激活一个进程实例
6. 在日志中验证进程创建：
   - "[ProcessInstance] ========== CREATING NEW PROCESS INSTANCE =========="
   - "[ProcessInstance] ✅ Process created with PID: XXXXX"
   - "[ProcessPool] ✅ Instance created and added to pool: instance-1"
7. 等待请求完成
8. 在日志中记录当前活跃的进程实例数量：
   - 查找 "[ProcessPool] Current pool size: X / 3"
9. 等待 1 分 10 秒（超过 idleTimeout）
10. 再次检查活跃的进程实例数量
11. 查看进程池清理日志：
    - 查找 "[ProcessPool] Instance ended, removing from pool: instance-X"
    - 验证 "[ProcessPool] Current pool size" 是否减少

**预期结果:**
- 1 分钟后空闲进程实例被清理
- 日志显示 "[ProcessPool] Instance ended, removing from pool"
- 活跃进程实例数量减少
- 进程池保持最少实例数量（至少 1 个）
- 清理操作记录在日志中
- 日志显示进程创建和移除的完整生命周期

**实际结果:**
- [ ] 空闲进程被清理
- [ ] 日志显示移除操作
- [ ] 保持最少实例
- [ ] 清理日志记录正确
- [ ] 进程生命周期日志完整

**测试人员签名:** _________________  **测试日期:** _________________

---

#### TC-PP-005: 进程故障转移测试

| 项目 | 内容 |
|------|------|
| 用例ID | TC-PP-005 |
| 测试模块 | 进程池复用机制 |
| 测试类型 | 稳定性测试 |
| 优先级 | P1 |
| 预估时间 | 15分钟 |

**前置条件:**
- 进程池已成功初始化
- 至少有 2 个活跃的进程实例

**操作步骤:**
1. 打开 VS Code 输出通道（View > Output > 选择 "Claude Code GUI"）
2. 发送一个请求："写一个 Python 函数"，激活进程实例 A
3. 在日志中记录进程实例 A 的 ID 和 PID：
   - 查找 "[ProcessInstance] ========== SENDING MESSAGE =========="
   - 记录 "[ProcessInstance] Instance ID: process-XXXXX"
   - 记录 "[ProcessInstance] ✅ Process created with PID: XXXXX"
4. 在请求处理过程中，手动终止进程实例 A（通过任务管理器或 kill 命令）
5. 观察日志中的错误信息：
   - 查找 "Claude process closed with code" 或 "Claude process error"
   - 查找 "[ProcessPool] Instance ended, removing from pool: instance-X"
6. 立即发送一个新的请求："解释 JavaScript 闭包"
7. 观察系统如何处理故障：
   - 查找 "[ProcessPool] Getting available process instance..."
   - 验证是否分配到其他进程实例或创建新实例
8. 检查新请求是否被分配到其他进程实例：
   - 查找 "[ProcessPool] ✅ Returning existing instance" 或 "[ProcessPool] ✅ Created and returning new instance"
9. 查看故障转移日志：
   - 验证 "[ProcessPool] Current pool size" 的变化
   - 验证新请求的进程实例 ID 与故障实例不同

**预期结果:**
- 系统检测到进程实例 A 故障（日志显示进程关闭或错误）
- 新请求被自动分配到其他健康的进程实例或创建新实例
- 日志显示 "[ProcessPool] Instance ended, removing from pool"
- 日志显示新进程的创建或现有进程的复用
- 故障进程实例被标记为不可用并从池中移除
- 系统自动创建新的进程实例以维持进程池大小
- 故障转移过程对用户透明
- 新请求成功完成

**实际结果:**
- [ ] 故障检测成功（日志显示进程错误）
- [ ] 请求重新分配
- [ ] 日志显示实例移除
- [ ] 日志显示新进程创建或复用
- [ ] 进程池自动恢复
- [ ] 对用户透明
- [ ] 新请求成功完成

**测试人员签名:** _________________  **测试日期:** _________________

---

### 2. 提示词优化测试

#### TC-PO-001: Token 消耗对比测试

| 项目 | 内容 |
|------|------|
| 用例ID | TC-PO-001 |
| 测试模块 | 提示词优化 |
| 测试类型 | 性能测试 |
| 优先级 | P0 |
| 预估时间 | 20分钟 |

**前置条件:**
- 已准备好原始提示词和优化后提示词的配置
- 能够访问 Claude API 的 token 统计信息

**操作步骤:**
1. 配置使用原始提示词版本
2. 发送测试请求："写一个简单的 Python Hello World 函数"
3. 记录输入 tokens 数量（通过 Claude CLI 日志或 API 响应）
4. 记录响应时间和响应质量
5. 配置使用优化后提示词版本
6. 发送相同的测试请求
7. 记录输入 tokens 数量
8. 记录响应时间和响应质量
9. 对比两次测试的结果

**预期结果:**
- 优化后提示词的输入 tokens 减少至少 30%（从 442 降至 300 以内）
- 响应时间无显著增加（±10%）
- 响应质量保持一致（质量评分差异 < 5%）
- 响应内容完整，包含所有必要信息

**实际结果:**
- [ ] Token 消耗减少 ≥30%
- [ ] 响应时间无明显变化
- [ ] 响应质量保持一致
- [ ] 内容完整

**测试人员签名:** _________________  **测试日期:** _________________

---

#### TC-PO-002: 响应质量验证测试

| 项目 | 内容 |
|------|------|
| 用例ID | TC-PO-002 |
| 测试模块 | 提示词优化 |
| 测试类型 | 功能测试 |
| 优先级 | P0 |
| 预估时间 | 30分钟 |

**前置条件:**
- 已配置使用优化后提示词

**操作步骤:**
1. 发送请求："写一个简单的 Python Hello World 函数"
2. 验证响应包含：
   - [ ] Python 代码
   - [ ] 代码注释
   - [ ] 中文解释
   - [ ] 完整的函数定义
3. 发送请求："解释 React Hooks 的工作原理"
4. 验证响应包含：
   - [ ] 详细的技术解释
   - [ ] 代码示例
   - [ ] 中文说明
   - [ ] 结构化的 Markdown 格式
5. 发送请求："调试这个 JavaScript 错误: ReferenceError: x is not defined"
6. 验证响应包含：
   - [ ] 问题分析
   - [ ] 根本原因
   - [ ] 解决方案
   - [ ] 验证方法
   - [ ] 中文说明

**预期结果:**
- 所有响应都使用中文（技术术语除外）
- 所有代码都包含语言标识和文件名注释
- 响应结构清晰，使用 Markdown 格式
- 调试响应遵循 "问题 → 根本原因 → 解决方案 → 验证" 格式
- 响应内容全面且详细

**实际结果:**
- [ ] 中文响应
- [ ] 代码注释完整
- [ ] Markdown 格式正确
- [ ] 调试格式符合要求
- [ ] 内容全面详细

**测试人员签名:** _________________  **测试日期:** _________________

---

#### TC-PO-003: 多轮对话上下文保持测试

| 项目 | 内容 |
|------|------|
| 用例ID | TC-PO-003 |
| 测试模块 | 提示词优化 |
| 测试类型 | 功能测试 |
| 优先级 | P1 |
| 预估时间 | 15分钟 |

**前置条件:**
- 已配置使用优化后提示词
- 聊天界面已打开

**操作步骤:**
1. 发送第一轮请求："创建一个 React Todo 应用"
2. 等待响应完成
3. 发送第二轮请求："添加本地存储功能"
4. 验证响应是否基于第一轮的 Todo 应用
5. 发送第三轮请求："优化性能，添加防抖"
6. 验证响应是否基于之前的 Todo 应用和本地存储功能
7. 发送第四轮请求："添加单元测试"
8. 验证响应是否基于之前所有功能

**预期结果:**
- 每轮对话都能正确引用之前的上下文
- 代码逐步完善，功能叠加正确
- 没有上下文丢失或混淆
- 最终的 Todo 应用包含所有添加的功能

**实际结果:**
- [ ] 上下文正确保持
- [ ] 功能叠加正确
- [ ] 无上下文丢失
- [ ] 最终功能完整

**测试人员签名:** _________________  **测试日期:** _________________

---

### 3. 会话管理优化测试

#### TC-CM-001: 上下文压缩触发测试

| 项目 | 内容 |
|------|------|
| 用例ID | TC-CM-001 |
| 测试模块 | 会话管理优化 |
| 测试类型 | 功能测试 |
| 优先级 | P0 |
| 预估时间 | 20分钟 |

**前置条件:**
- `enableContextCompression` 设置为 `true`
- `maxContextTokens` 设置为 2000

**操作步骤:**
1. 打开 VS Code 设置（Ctrl+,），验证配置：
   - `claudeCodeGui.performance.enableContextCompression` 设置为 `true`
   - `claudeCodeGui.performance.maxContextTokens` 设置为 2000
2. 重启 VS Code 使配置生效
3. 打开 VS Code 输出通道（View > Output > 选择 "Claude Code GUI"）
4. 创建一个新的会话
5. 发送第 1 轮请求："开始一个关于 Python 编程的对话"
6. 在日志中验证进程池模式：
   - 查找 "[ClaudeService] ========== PROCESS POOL MODE =========="
   - 查找 "[ClaudeService] Context compression enabled"
7. 继续发送请求，每轮记录 token 数量和日志信息：
   - 第 2-5 轮：简单的问答
   - 第 6-10 轮：包含代码的请求
   - 第 11-15 轮：复杂的代码生成
   - 第 16-20 轮：代码调试和优化
8. 当 token 数量超过 2000 时，观察是否触发压缩：
   - 查找日志中的压缩相关信息
   - 查找 "[ProcessInstance] Found cached context" 或 "[ProcessInstance] No cached context found"
9. 查看压缩日志：
   - 验证是否有上下文压缩相关的日志输出
   - 查找会话 ID 和缓存查找的日志
10. 验证压缩后的内容（通过响应质量）

**预期结果:**
- 日志显示进程池模式已启用
- 日志显示上下文压缩已启用
- 当 token 数量超过 2000 时，自动触发上下文压缩
- 压缩日志显示压缩操作或缓存查找
- 日志显示缓存上下文的查找结果
- 关键信息（代码、文件路径、配置）完整保留
- 非关键信息（问候语、确认）被移除
- 压缩后 token 数量显著减少（至少减少 30%）
- 响应质量保持一致

**实际结果:**
- [ ] 进程池模式日志正确
- [ ] 上下文压缩日志正确
- [ ] 压缩自动触发
- [ ] 缓存查找日志正确
- [ ] 关键信息保留
- [ ] 非关键信息移除
- [ ] Token 数量减少 ≥30%
- [ ] 响应质量保持一致

**测试人员签名:** _________________  **测试日期:** _________________

---

#### TC-CM-002: 会话 ID 映射测试

| 项目 | 内容 |
|------|------|
| 用例ID | TC-CM-002 |
| 测试模块 | 会话管理优化 |
| 测试类型 | 功能测试 |
| 优先级 | P0 |
| 预估时间 | 10分钟 |

**前置条件:**
- 统一存储架构已启用
- 前端和后端会话存储已配置

**操作步骤:**
1. 创建一个新的会话
2. 在前端开发者工具中查看会话元数据：
   ```javascript
   console.log('Conversation Metadata:', window.vscode?.getState?.()?.conversation);
   ```
3. 验证元数据包含：
   - [ ] conversationId（前端生成的 UUID）
   - [ ] sessionId（Claude CLI 生成的 sessionId）
   - [ ] claudeModel（使用的模型）
   - [ ] createdAt（创建时间戳）
   - [ ] lastAccessed（最后访问时间戳）
4. 发送一个请求
5. 更新 lastAccessed 时间戳
6. 关闭并重新打开 VS Code
7. 验证会话元数据是否正确恢复

**预期结果:**
- 会话元数据包含所有必需字段
- conversationId 和 sessionId 正确映射
- 时间戳准确记录
- 会话恢复后元数据完整

**实际结果:**
- [ ] 元数据完整
- [ ] ID 映射正确
- [ ] 时间戳准确
- [ ] 会话恢复成功

**测试人员签名:** _________________  **测试日期:** _________________

---

#### TC-CM-003: 存储架构统一测试

| 项目 | 内容 |
|------|------|
| 用例ID | TC-CM-003 |
| 测试模块 | 会话管理优化 |
| 测试类型 | 功能测试 |
| 优先级 | P1 |
| 预估时间 | 15分钟 |

**前置条件:**
- 统一存储架构已启用
- 前端缓存机制已配置

**操作步骤:**
1. 创建一个新的会话
2. 发送多个请求，构建会话历史
3. 在前端开发者工具中查看前端缓存：
   ```javascript
   console.log('Frontend Cache:', localStorage.getItem('claude-conversations'));
   ```
4. 在 VS Code 扩展日志中查看后端存储路径
5. 验证后端存储文件存在
6. 修改前端缓存中的某个消息
7. 刷新页面
8. 验证前端缓存是否从后端重新加载

**预期结果:**
- 后端文件系统是唯一数据源
- 前端只缓存最近使用的会话元数据
- 前端缓存修改不影响后端数据
- 刷新后前端缓存从后端重新加载
- 前后端数据保持一致

**实际结果:**
- [ ] 后端为唯一数据源
- [ ] 前端缓存正确
- [ ] 数据一致性保证
- [ ] 刷新后数据正确

**测试人员签名:** _________________  **测试日期:** _________________

---

#### TC-CM-004: 会话恢复测试

| 项目 | 内容 |
|------|------|
| 用例ID | TC-CM-004 |
| 测试模块 | 会话管理优化 |
| 测试类型 | 功能测试 |
| 优先级 | P1 |
| 预估时间 | 10分钟 |

**前置条件:**
- 已存在一个有历史记录的会话

**操作步骤:**
1. 打开 Claude Code GUI
2. 在历史记录中选择一个之前的会话
3. 验证会话历史是否完整加载
4. 验证上下文是否正确恢复
5. 发送一个新请求
6. 验证新请求是否能正确引用历史上下文
7. 查看会话元数据中的 lastAccessed 时间戳是否更新

**预期结果:**
- 会话历史完整加载
- 上下文正确恢复
- 新请求能正确引用历史
- lastAccessed 时间戳更新
- 无数据丢失或损坏

**实际结果:**
- [ ] 历史完整加载
- [ ] 上下文正确恢复
- [ ] 新请求正确引用
- [ ] 时间戳更新
- [ ] 无数据丢失

**测试人员签名:** _________________  **测试日期:** _________________

---

### 4. 会话状态同步测试

#### TC-SS-001: 实时状态同步测试

| 项目 | 内容 |
|------|------|
| 用例ID | TC-SS-001 |
| 测试模块 | 会话状态同步 |
| 测试类型 | 功能测试 |
| 优先级 | P0 |
| 预估时间 | 15分钟 |

**前置条件:**
- `sessionSyncEnabled` 设置为 `true`
- `sessionSyncInterval` 设置为 1000ms
- 进程池中有多个进程实例

**操作步骤:**
1. 打开 VS Code 设置（Ctrl+,），验证配置：
   - `claudeCodeGui.performance.sessionSyncEnabled` 设置为 `true`
   - `claudeCodeGui.performance.sessionSyncInterval` 设置为 1000
   - `claudeCodeGui.performance.enableProcessPool` 设置为 `true`
2. 重启 VS Code 使配置生效
3. 打开 VS Code 输出通道（View > Output > 选择 "Claude Code GUI"）
4. 验证扩展激活日志：
   - 查找 "[Extension] ========== PERFORMANCE CONFIGURATION =========="
   - 查找 "[Extension] Session Sync Enabled: true"
   - 查找 "[Extension] Process Pool Enabled: true"
5. 创建一个新会话
6. 在进程实例 A 中发送请求："写一个 Python 函数"
7. 在日志中验证进程池和会话同步：
   - 查找 "[ClaudeService] ========== PROCESS POOL MODE =========="
   - 查找 "[ProcessPool] Getting available process instance..."
   - 查找 "[ProcessInstance] ========== SENDING MESSAGE =========="
   - 查找 "[ProcessInstance] Session ID: XXXXX"
8. 在进程实例 B 中查看会话状态（通过开发者工具）
9. 验证会话状态是否在 1 秒内同步到进程实例 B
10. 在进程实例 B 中修改会话状态
11. 在进程实例 A 中验证状态是否同步
12. 记录同步延迟时间（通过日志时间戳）

**预期结果:**
- 扩展激活日志显示性能配置正确
- 日志显示进程池模式已启用
- 日志显示会话同步已启用
- 会话状态在进程实例间实时同步
- 同步延迟 < 100ms
- 日志显示会话 ID 和进程实例 ID
- 状态一致性保证
- 无状态丢失或冲突

**实际结果:**
- [ ] 性能配置日志正确
- [ ] 进程池模式日志正确
- [ ] 会话同步日志正确
- [ ] 实时同步成功
- [ ] 同步延迟 <100ms
- [ ] 会话 ID 和进程 ID 正确
- [ ] 状态一致性保证
- [ ] 无状态冲突

**测试人员签名:** _________________  **测试日期:** _________________

---

#### TC-SS-002: 会话切换性能测试

| 项目 | 内容 |
|------|------|
| 用例ID | TC-SS-002 |
| 测试模块 | 会话状态同步 |
| 测试类型 | 性能测试 |
| 优先级 | P0 |
| 预估时间 | 10分钟 |

**前置条件:**
- 至少有 3 个不同的会话
- 会话状态同步已启用

**操作步骤:**
1. 打开会话 A
2. 记录切换到会话 B 的时间（从点击到完全加载）
3. 记录切换到会话 C 的时间
4. 重复切换 10 次，记录每次切换时间
5. 计算平均切换时间
6. 验证切换过程中是否有延迟或卡顿

**预期结果:**
- 会话切换时间 < 100ms
- 切换过程流畅，无卡顿
- 上下文正确加载
- 无状态丢失

**实际结果:**
- [ ] 切换时间 <100ms
- [ ] 切换流畅
- [ ] 上下文正确
- [ ] 无状态丢失

**测试人员签名:** _________________  **测试日期:** _________________

---

#### TC-SS-003: 故障恢复测试

| 项目 | 内容 |
|------|------|
| 用例ID | TC-SS-003 |
| 测试模块 | 会话状态同步 |
| 测试类型 | 稳定性测试 |
| 优先级 | P1 |
| 预估时间 | 15分钟 |

**前置条件:**
- 会话状态同步已启用
- 有活跃的会话正在进行

**操作步骤:**
1. 打开 VS Code 输出通道（View > Output > 选择 "Claude Code GUI"）
2. 创建一个会话并发送多个请求
3. 在日志中验证会话同步和进程池：
   - 查找 "[Extension] Session Sync Enabled: true"
   - 查找 "[ClaudeService] ========== PROCESS POOL MODE =========="
   - 查找 "[ProcessInstance] Session ID: XXXXX"
4. 在请求处理过程中，手动终止一个进程实例（通过任务管理器或 kill 命令）
5. 观察日志中的故障检测：
   - 查找 "Claude process closed with code" 或 "Claude process error"
   - 查找 "[ProcessPool] Instance ended, removing from pool: instance-X"
6. 观察系统如何处理故障：
   - 查找 "[ProcessPool] Getting available process instance..."
   - 查找 "[ProcessPool] ✅ Created and returning new instance" 或 "[ProcessPool] ✅ Returning existing instance"
7. 验证会话状态是否自动恢复：
   - 查找新请求的 "[ProcessInstance] Session ID: XXXXX"
   - 验证会话 ID 是否与故障前一致
8. 发送一个新的请求："继续之前的对话"
9. 验证请求是否能正常处理：
   - 查找 "[ProcessInstance] ✅ Message sent to process"
   - 验证响应是否基于之前的上下文
10. 查看故障恢复日志：
    - 验证 "[ProcessPool] Current pool size" 的变化
    - 验证新进程实例的创建和分配

**预期结果:**
- 系统检测到进程故障（日志显示进程关闭或错误）
- 日志显示 "[ProcessPool] Instance ended, removing from pool"
- 会话状态自动恢复
- 日志显示新进程的创建或现有进程的复用
- 新请求正常处理
- 会话 ID 保持一致
- 故障恢复过程对用户透明
- 恢复日志记录完整

**实际结果:**
- [ ] 故障检测成功（日志显示进程错误）
- [ ] 日志显示实例移除
- [ ] 状态自动恢复
- [ ] 日志显示新进程创建或复用
- [ ] 请求正常处理
- [ ] 会话 ID 保持一致
- [ ] 对用户透明
- [ ] 日志记录完整

**测试人员签名:** _________________  **测试日期:** _________________

---

#### TC-SS-004: 会话冲突解决测试

| 项目 | 内容 |
|------|------|
| 用例ID | TC-SS-004 |
| 测试模块 | 会话状态同步 |
| 测试类型 | 功能测试 |
| 优先级 | P1 |
| 预估时间 | 15分钟 |

**前置条件:**
- 会话状态同步已启用
- 有多个进程实例

**操作步骤:**
1. 创建一个会话
2. 在进程实例 A 中同时发送请求 X
3. 在进程实例 B 中同时发送请求 Y（针对同一会话）
4. 观察系统如何处理并发请求
5. 验证是否会话冲突
6. 查看冲突解决日志
7. 验证最终会话状态是否正确

**预期结果:**
- 系统检测到会话冲突
- 冲突解决机制正常工作
- 最终会话状态正确
- 无数据损坏或丢失
- 冲突解决日志记录完整

**实际结果:**
- [ ] 冲突检测成功
- [ ] 解决机制正常
- [ ] 最终状态正确
- [ ] 无数据损坏
- [ ] 日志记录完整

**测试人员签名:** _________________  **测试日期:** _________________

---

### 5. 高级缓存策略测试

#### TC-AC-001: L1 缓存测试

| 项目 | 内容 |
|------|------|
| 用例ID | TC-AC-001 |
| 测试模块 | 高级缓存策略 |
| 测试类型 | 功能测试 |
| 优先级 | P0 |
| 预估时间 | 15分钟 |

**前置条件:**
- `cacheL1Size` 设置为 50
- 缓存策略已启用

**操作步骤:**
1. 创建 10 个不同的会话
2. 访问这 10 个会话
3. 在开发者工具中查看 L1 缓存：
   ```javascript
   console.log('L1 Cache:', window.vscode?.getState?.()?.cache?.L1);
   ```
4. 验证缓存中包含 10 个会话
5. 创建 50 个新会话并访问
6. 验证 L1 缓存是否达到最大大小（50）
7. 访问第一个创建的会话
8. 验证该会话是否仍在缓存中（LRU 策略）

**预期结果:**
- L1 缓存正确存储最近访问的会话
- 缓存大小不超过配置的最大值（50）
- LRU 策略正确淘汰最少使用的会话
- 缓存命中率高

**实际结果:**
- [ ] 缓存存储正确
- [ ] 大小限制生效
- [ ] LRU 策略正确
- [ ] 缓存命中率高

**测试人员签名:** _________________  **测试日期:** _________________

---

#### TC-AC-002: L2 缓存测试

| 项目 | 内容 |
|------|------|
| 用例ID | TC-AC-002 |
| 测试模块 | 高级缓存策略 |
| 测试类型 | 功能测试 |
| 优先级 | P1 |
| 预估时间 | 20分钟 |

**前置条件:**
- `cacheL2Size` 设置为 200
- L2 缓存目录已配置

**操作步骤:**
1. 创建 100 个不同的会话
2. 访问这 100 个会话
3. 检查 L2 缓存目录中的文件数量
4. 验证文件数量 ≤ 200
5. 创建 150 个新会话并访问
6. 验证 L2 缓存是否达到最大大小
7. 检查缓存文件的元数据（访问次数、重要性评分）
8. 验证智能驱逐策略是否基于重要性评分

**预期结果:**
- L2 缓存正确持久化会话数据
- 缓存大小不超过配置的最大值（200）
- 智能驱逐策略基于重要性评分
- 缓存文件包含正确的元数据

**实际结果:**
- [ ] 缓存持久化正确
- [ ] 大小限制生效
- [ ] 智能驱逐正确
- [ ] 元数据完整

**测试人员签名:** _________________  **测试日期:** _________________

---

#### TC-AC-003: L3 摘要缓存测试

| 项目 | 内容 |
|------|------|
| 用例ID | TC-AC-003 |
| 测试模块 | 高级缓存策略 |
| 测试类型 | 功能测试 |
| 优先级 | P1 |
| 预估时间 | 20分钟 |

**前置条件:**
- `cacheL3Size` 设置为 500
- 上下文压缩已启用

**操作步骤:**
1. 创建一个长对话（>20轮）
2. 触发上下文压缩
3. 验证 L3 缓存中是否生成摘要
4. 检查摘要内容：
   - [ ] 对话摘要
   - [ ] 关键信息提取
   - [ ] 压缩上下文
   - [ ] 压缩级别标记
5. 创建 500 个不同的长对话
6. 验证 L3 缓存大小限制
7. 访问一个已压缩的会话
8. 验证是否能正确恢复上下文

**预期结果:**
- L3 缓存正确生成对话摘要
- 摘要包含所有必需信息
- 压缩级别标记正确
- 缓存大小不超过配置的最大值（500）
- 上下文能正确恢复

**实际结果:**
- [ ] 摘要生成正确
- [ ] 信息完整
- [ ] 压缩级别正确
- [ ] 大小限制生效
- [ ] 上下文恢复成功

**测试人员签名:** _________________  **测试日期:** _________________

---

#### TC-AC-004: 缓存命中率测试

| 项目 | 内容 |
|------|------|
| 用例ID | TC-AC-004 |
| 测试模块 | 高级缓存策略 |
| 测试类型 | 性能测试 |
| 优先级 | P0 |
| 预估时间 | 15分钟 |

**前置条件:**
- 三级缓存已启用
- 有足够的测试数据

**操作步骤:**
1. 创建 100 个会话
2. 访问这 100 个会话（填充缓存）
3. 重复访问这 100 个会话 10 次
4. 记录每次访问的缓存命中情况
5. 计算缓存命中率
6. 记录平均访问时间

**预期结果:**
- L1 缓存命中率 > 80%
- L2 缓存命中率 > 70%
- L3 缓存命中率 > 60%
- 平均访问时间显著减少（相比无缓存）

**实际结果:**
- [ ] L1 命中率 >80%
- [ ] L2 命中率 >70%
- [ ] L3 命中率 >60%
- [ ] 访问时间减少

**测试人员签名:** _________________  **测试日期:** _________________

---

#### TC-AC-005: 重要性评分测试

| 项目 | 内容 |
|------|------|
| 用例ID | TC-AC-005 |
| 测试模块 | 高级缓存策略 |
| 测试类型 | 功能测试 |
| 优先级 | P1 |
| 预估时间 | 15分钟 |

**前置条件:**
- 重要性评分算法已启用
- 有不同类型的会话数据

**操作步骤:**
1. 创建一个包含代码的会话
2. 创建一个纯文本对话的会话
3. 创建一个长对话（>50轮）的会话
4. 创建一个最近活跃的会话
5. 查看每个会话的重要性评分
6. 验证评分是否符合预期：
   - [ ] 包含代码的会话评分更高
   - [ ] 长对话评分更高
   - [ ] 最近活跃的会话评分更高
7. 触发缓存驱逐
8. 验证低评分的会话是否优先被淘汰

**预期结果:**
- 重要性评分算法正确工作
- 评分基于多个因子（代码、长度、活跃度）
- 缓存驱逐优先淘汰低评分会话
- 高评分会话优先保留

**实际结果:**
- [ ] 评分算法正确
- [ ] 多因子评分
- [ ] 驱逐策略正确
- [ ] 高评分保留

**测试人员签名:** _________________  **测试日期:** _________________

---

### 6. 配置管理测试

#### TC-CM-001: 动态配置更新测试

| 项目 | 内容 |
|------|------|
| 用例ID | TC-CM-001 |
| 测试模块 | 配置管理 |
| 测试类型 | 功能测试 |
| 优先级 | P0 |
| 预估时间 | 15分钟 |

**前置条件:**
- VS Code 已打开
- Claude Code GUI 扩展已激活

**操作步骤:**
1. 打开 VS Code 输出通道（View > Output > 选择 "Claude Code GUI"）
2. 打开 VS Code 设置（Ctrl+,）
3. 找到 Claude Code GUI 配置
4. 修改 `claudeCodeGui.performance.processPoolSize` 从 3 改为 5
5. 等待 1 秒
6. 在日志中验证配置是否立即生效：
   - 查找 "[Extension] ========== PERFORMANCE CONFIGURATION =========="
   - 查找 "[Extension] Process Pool Size: 5"
   - 如果重新激活，查找 "[ProcessPool] Configuration: {maxInstances: 5, ...}"
7. 修改 `claudeCodeGui.performance.idleTimeout` 从 300000 改为 60000
8. 验证配置是否立即生效：
   - 查找 "[Extension] ========== PERFORMANCE CONFIGURATION =========="
   - 查找 "[Extension] Idle Timeout: 60000"
9. 修改 `claudeCodeGui.performance.enableProcessPool` 从 true 改为 false
10. 验证进程池是否立即停止：
    - 查找 "[ClaudeService] Process pool disabled, using single process mode"
    - 或查找 "[ProcessPool] disposed" 相关日志
11. 发送一个测试请求，验证是否使用单进程模式

**预期结果:**
- 配置修改立即生效（延迟 < 1秒）
- 日志显示性能配置更新
- 进程池大小动态调整（日志显示新的配置）
- 空闲超时动态调整（日志显示新的配置）
- 功能开关实时生效（日志显示模式切换）
- 无需重启 VS Code
- 日志显示配置变化的详细信息

**实际结果:**
- [ ] 配置立即生效
- [ ] 日志显示配置更新
- [ ] 进程池动态调整
- [ ] 超时动态调整
- [ ] 开关实时生效
- [ ] 无需重启
- [ ] 日志显示配置详情

**测试人员签名:** _________________  **测试日期:** _________________

---

#### TC-CM-002: 配置组合兼容性测试

| 项目 | 内容 |
|------|------|
| 用例ID | TC-CM-002 |
| 测试模块 | 配置管理 |
| 测试类型 | 功能测试 |
| 优先级 | P1 |
| 预估时间 | 20分钟 |

**前置条件:**
- VS Code 已打开
- Claude Code GUI 扩展已激活

**操作步骤:**
1. 测试配置组合 1：
   - `processPoolSize: 1`, `idleTimeout: 60000`, `enableProcessPool: true`
2. 验证系统正常运行
3. 测试配置组合 2：
   - `processPoolSize: 5`, `idleTimeout: 600000`, `enableProcessPool: true`
4. 验证系统正常运行
5. 测试配置组合 3：
   - `enableProcessPool: false`, `enableContextCompression: true`
6. 验证系统正常运行
7. 测试配置组合 4：
   - `enableProcessPool: true`, `enableContextCompression: false`
8. 验证系统正常运行
9. 测试极端配置：
   - `processPoolSize: 10`（超过最大值）
10. 验证系统是否正确处理

**预期结果:**
- 所有配置组合都能正常工作
- 极端配置值被正确处理
- 配置冲突时有优先级处理
- 系统稳定性不受影响

**实际结果:**
- [ ] 组合1正常
- [ ] 组合2正常
- [ ] 组合3正常
- [ ] 组合4正常
- [ ] 极端配置处理正确

**测试人员签名:** _________________  **测试日期:** _________________

---

#### TC-CM-003: 配置持久化测试

| 项目 | 内容 |
|------|------|
| 用例ID | TC-CM-003 |
| 测试模块 | 配置管理 |
| 测试类型 | 功能测试 |
| 优先级 | P1 |
| 预估时间 | 10分钟 |

**前置条件:**
- VS Code 已打开
- Claude Code GUI 扩展已激活

**操作步骤:**
1. 修改配置：
   - `processPoolSize: 5`
   - `idleTimeout: 120000`
   - `enableProcessPool: true`
2. 关闭 VS Code
3. 重新打开 VS Code
4. 验证配置是否保持
5. 检查配置文件（settings.json）
6. 验证配置是否正确保存

**预期结果:**
- 配置正确保存到 settings.json
- 重启后配置正确恢复
- 配置值与修改前一致
- 无配置丢失或损坏

**实际结果:**
- [ ] 配置正确保存
- [ ] 重启后恢复
- [ ] 配置值一致
- [ ] 无丢失损坏

**测试人员签名:** _________________  **测试日期:** _________________

---

### 7. 部署策略测试

#### TC-DS-001: 功能开关测试

| 项目 | 内容 |
|------|------|
| 用例ID | TC-DS-001 |
| 测试模块 | 部署策略 |
| 测试类型 | 功能测试 |
| 优先级 | P0 |
| 预估时间 | 15分钟 |

**前置条件:**
- VS Code 已打开
- Claude Code GUI 扩展已激活

**操作步骤:**
1. 打开 VS Code 输出通道（View > Output > 选择 "Claude Code GUI"）
2. 打开 VS Code 设置（Ctrl+,），设置 `claudeCodeGui.performance.enableProcessPool` 为 true
3. 发送请求："写一个 Python 函数"
4. 在日志中验证进程池功能：
   - 查找 "[ClaudeService] ========== PROCESS POOL MODE =========="
   - 查找 "[ProcessPool] ========== PROCESS POOL INITIALIZATION =========="
   - 查找 "[ProcessInstance] ✅ Process created with PID: XXXXX"
5. 设置 `claudeCodeGui.performance.enableProcessPool` 为 false
6. 发送请求："写一个 JavaScript 函数"
7. 在日志中验证是否回退到单进程模式：
   - 查找 "[ClaudeService] Process pool disabled, using single process mode"
   - 查找 "[ClaudeService] ========== SINGLE PROCESS MODE =========="
8. 设置 `claudeCodeGui.performance.enableContextCompression` 为 true
9. 创建长对话（发送 20 轮请求），验证压缩功能：
   - 查找 "[ClaudeService] Context compression enabled"
   - 查找 "[ProcessInstance] Found cached context" 或 "[ProcessInstance] No cached context found"
10. 设置 `claudeCodeGui.performance.enableContextCompression` 为 false
11. 创建长对话，验证是否禁用压缩：
    - 查找 "[ClaudeService] Context compression disabled"

**预期结果:**
- 功能开关正确控制功能启用/禁用
- 日志显示进程池模式的启用和禁用
- 日志显示单进程模式的启用
- 日志显示上下文压缩的启用和禁用
- 切换过程对用户透明
- 无系统崩溃或错误
- 配置立即生效
- 日志记录所有模式切换

**实际结果:**
- [ ] 开关控制正确
- [ ] 进程池模式日志正确
- [ ] 单进程模式日志正确
- [ ] 上下文压缩日志正确
- [ ] 对用户透明
- [ ] 无崩溃错误
- [ ] 配置立即生效
- [ ] 模式切换日志完整

**测试人员签名:** _________________  **测试日期:** _________________

---

#### TC-DS-002: 回滚机制测试

| 项目 | 内容 |
|------|------|
| 用例ID | TC-DS-002 |
| 测试模块 | 部署策略 |
| 测试类型 | 稳定性测试 |
| 优先级 | P1 |
| 预估时间 | 20分钟 |

**前置条件:**
- 新版本已安装
- 有旧版本备份

**操作步骤:**
1. 启用所有新功能
2. 创建一个活跃会话
3. 模拟新功能异常（通过代码注入或配置错误）
4. 观察系统是否自动检测异常
5. 验证是否自动回退到旧版本
6. 验证数据完整性是否保持
7. 记录回滚时间

**预期结果:**
- 系统检测到异常
- 自动回退到旧版本
- 数据完整性保持
- 回滚时间 < 5秒
- 对用户透明

**实际结果:**
- [ ] 异常检测成功
- [ ] 自动回退
- [ ] 数据完整
- [ ] 回滚时间 <5s
- [ ] 对用户透明

**测试人员签名:** _________________  **测试日期:** _________________

---

#### TC-DS-003: 监控告警测试

| 项目 | 内容 |
|------|------|
| 用例ID | TC-DS-003 |
| 测试模块 | 部署策略 |
| 测试类型 | 功能测试 |
| 优先级 | P1 |
| 预估时间 | 15分钟 |

**前置条件:**
- 监控系统已启用
- 告警阈值已配置

**操作步骤:**
1. 发送大量并发请求（触发高 CPU 使用）
2. 验证是否触发 CPU 告警
3. 创建大量会话（触发高内存使用）
4. 验证是否触发内存告警
5. 模拟进程故障
6. 验证是否触发故障告警
7. 检查告警日志

**预期结果:**
- 性能异常正确检测
- 告警及时触发
- 告警信息准确
- 告警日志完整

**实际结果:**
- [ ] 异常检测正确
- [ ] 告警及时触发
- [ ] 告警信息准确
- [ ] 日志记录完整

**测试人员签名:** _________________  **测试日期:** _________________

---

### 8. 性能对比测试

#### TC-PC-001: 响应时间对比测试

| 项目 | 内容 |
|------|------|
| 用例ID | TC-PC-001 |
| 测试模块 | 性能对比 |
| 测试类型 | 性能测试 |
| 优先级 | P0 |
| 预估时间 | 30分钟 |

**前置条件:**
- 已准备好优化前和优化后的版本
- 测试环境配置一致

**操作步骤:**
1. 使用优化前版本，执行以下测试用例：
   - "实现一个高效的阶乘函数"
   - "调试这个 JavaScript 错误: ReferenceError: x is not defined"
   - "为斐波那契函数添加完整的 JSDoc 文档"
   - "创建一个完整的 React Todo 应用，包含 CRUD 操作"
2. 记录每个请求的响应时间
3. 计算平均响应时间
4. 使用优化后版本，执行相同的测试用例
5. 记录每个请求的响应时间
6. 计算平均响应时间
7. 对比两个版本的响应时间

**预期结果:**
- 优化后平均响应时间 ≤ 60秒
- 优化后响应时间减少 ≥ 50%
- 所有请求都成功完成
- 响应质量保持一致

**实际结果:**
- [ ] 优化后响应 ≤60s
- [ ] 响应时间减少 ≥50%
- [ ] 所有请求成功
- [ ] 质量保持一致

**测试人员签名:** _________________  **测试日期:** _________________

---

#### TC-PC-002: 成功率对比测试

| 项目 | 内容 |
|------|------|
| 用例ID | TC-PC-002 |
| 测试模块 | 性能对比 |
| 测试类型 | 性能测试 |
| 优先级 | P0 |
| 预估时间 | 30分钟 |

**前置条件:**
- 已准备好优化前和优化后的版本
- 测试环境配置一致

**操作步骤:**
1. 使用优化前版本，执行 100 个测试请求
2. 记录成功和失败的请求数量
3. 计算成功率
4. 使用优化后版本，执行 100 个测试请求
5. 记录成功和失败的请求数量
6. 计算成功率
7. 对比两个版本的成功率

**预期结果:**
- 优化后成功率 ≥ 95%
- 优化后成功率提升 ≥ 90%
- 失败请求主要由于网络或 API 限制
- 无系统崩溃或错误

**实际结果:**
- [ ] 优化后成功率 ≥95%
- [ ] 成功率提升 ≥90%
- [ ] 失败原因合理
- [ ] 无系统崩溃

**测试人员签名:** _________________  **测试日期:** _________________

---

#### TC-PC-003: 资源消耗对比测试

| 项目 | 内容 |
|------|------|
| 用例ID | TC-PC-003 |
| 测试模块 | 性能对比 |
| 测试类型 | 性能测试 |
| 优先级 | P1 |
| 预估时间 | 30分钟 |

**前置条件:**
- 已准备好优化前和优化后的版本
- 资源监控工具已启用

**操作步骤:**
1. 使用优化前版本，执行 50 个测试请求
2. 记录资源使用情况：
   - [ ] CPU 使用率（平均和峰值）
   - [ ] 内存占用（平均和峰值）
   - [ ] 磁盘 I/O
3. 使用优化后版本，执行 50 个测试请求
4. 记录资源使用情况
5. 对比两个版本的资源消耗

**预期结果:**
- 优化后 CPU 使用率减少 ≥ 30%
- 优化后内存占用减少 ≥ 50%
- 磁盘 I/O 增加（由于会话持久化）
- 资源使用更加平稳

**实际结果:**
- [ ] CPU 减少 ≥30%
- [ ] 内存减少 ≥50%
- [ ] 磁盘 I/O 增加
- [ ] 使用更平稳

**测试人员签名:** _________________  **测试日期:** _________________

---

### 9. 压力测试

#### TC-ST-001: 高并发测试

| 项目 | 内容 |
|------|------|
| 用例ID | TC-ST-001 |
| 测试模块 | 压力测试 |
| 测试类型 | 压力测试 |
| 优先级 | P0 |
| 预估时间 | 30分钟 |

**前置条件:**
- 系统已优化
- 负载测试工具已准备

**操作步骤:**
1. 配置并发用户数：1, 3, 5, 10
2. 对每个并发级别，执行以下操作：
   - 发送 100 个并发请求
   - 持续 5 分钟
   - 记录成功率、平均响应时间、资源使用
3. 对比不同并发级别的性能
4. 验证系统稳定性

**预期结果:**
- 所有并发级别成功率 ≥ 95%
- 平均响应时间 ≤ 60秒
- 系统无崩溃或严重错误
- 资源使用在合理范围内

**实际结果:**
- [ ] 成功率 ≥95%
- [ ] 响应时间 ≤60s
- [ ] 无崩溃错误
- [ ] 资源使用合理

**测试人员签名:** _________________  **测试日期:** _________________

---

#### TC-ST-002: 长时间运行测试

| 项目 | 内容 |
|------|------|
| 用例ID | TC-ST-002 |
| 测试模块 | 压力测试 |
| 测试类型 | 压力测试 |
| 优先级 | P1 |
| 预估时间 | 90分钟 |

**前置条件:**
- 系统已优化
- 监控工具已启用

**操作步骤:**
1. 启动长时间运行测试（1小时）
2. 定期发送不同类型请求（每 5 分钟）
3. 监控以下指标：
   - [ ] 内存使用趋势
   - [ ] CPU 使用趋势
   - [ ] 进程池稳定性
   - [ ] 会话状态持久化
4. 检查是否有内存泄漏
5. 验证系统稳定性

**预期结果:**
- 无内存泄漏（内存增长 < 100MB/小时）
- 进程池稳定运行
- 会话状态正确持久化
- 系统无崩溃或严重错误

**实际结果:**
- [ ] 无内存泄漏
- [ ] 进程池稳定
- [ ] 状态持久化
- [ ] 无崩溃错误

**测试人员签名:** _________________  **测试日期:** _________________

---

#### TC-ST-003: 极限配置测试

| 项目 | 内容 |
|------|------|
| 用例ID | TC-ST-003 |
| 测试模块 | 压力测试 |
| 测试类型 | 压力测试 |
| 优先级 | P1 |
| 预估时间 | 20分钟 |

**前置条件:**
- 系统已优化

**操作步骤:**
1. 设置极端配置：
   - `processPoolSize: 10`（超过推荐值）
   - `cacheL1Size: 200`（超过推荐值）
   - `cacheL2Size: 1000`（超过推荐值）
2. 执行正常测试用例
3. 验证系统是否正常运行
4. 监控资源使用情况
5. 检查是否有性能下降

**预期结果:**
- 系统能够处理极端配置
- 资源使用在合理范围内
- 无系统崩溃或严重错误
- 性能下降在可接受范围内

**实际结果:**
- [ ] 处理极端配置
- [ ] 资源使用合理
- [ ] 无崩溃错误
- [ ] 性能下降可接受

**测试人员签名:** _________________  **测试日期:** _________________

---

### 10. 兼容性测试

#### TC-CT-001: 数据迁移测试

| 项目 | 内容 |
|------|------|
| 用例ID | TC-CT-001 |
| 测试模块 | 兼容性测试 |
| 测试类型 | 功能测试 |
| 优先级 | P0 |
| 预估时间 | 20分钟 |

**前置条件:**
- 有旧版本的会话数据
- 新版本已安装

**操作步骤:**
1. 准备旧版本的会话数据
2. 安装新版本
3. 打开 Claude Code GUI
4. 验证旧会话是否正确加载
5. 检查会话元数据是否正确迁移
6. 验证会话内容是否完整
7. 发送新请求，验证是否正常工作

**预期结果:**
- 旧会话数据成功迁移
- 会话元数据正确
- 会话内容完整
- 新功能正常工作
- 无数据丢失或损坏

**实际结果:**
- [ ] 数据迁移成功
- [ ] 元数据正确
- [ ] 内容完整
- [ ] 新功能正常
- [ ] 无数据丢失

**测试人员签名:** _________________  **测试日期:** _________________

---

#### TC-CT-002: 向后兼容性测试

| 项目 | 内容 |
|------|------|
| 用例ID | TC-CT-002 |
| 测试模块 | 兼容性测试 |
| 测试类型 | 功能测试 |
| 优先级 | P0 |
| 预估时间 | 15分钟 |

**前置条件:**
- 新版本已安装
- 旧功能已验证

**操作步骤:**
1. 禁用所有新功能（enableProcessPool, enableContextCompression）
2. 执行旧功能测试用例：
   - [ ] 创建新会话
   - [ ] 发送请求
   - [ ] 查看历史记录
   - [ ] 导出聊天
   - [ ] 清除历史
3. 验证所有旧功能正常工作
4. 启用新功能
5. 验证旧功能仍然正常工作

**预期结果:**
- 所有旧功能正常工作
- 新功能不影响旧功能
- 无功能退化
- 用户体验一致

**实际结果:**
- [ ] 旧功能正常
- [ ] 新功能不影响
- [ ] 无功能退化
- [ ] 体验一致

**测试人员签名:** _________________  **测试日期:** _________________

---

#### TC-CT-003: 跨平台兼容性测试

| 项目 | 内容 |
|------|------|
| 用例ID | TC-CT-003 |
| 测试模块 | 兼容性测试 |
| 测试类型 | 功能测试 |
| 优先级 | P1 |
| 预估时间 | 30分钟 |

**前置条件:**
- 多个测试平台可用（Windows, macOS, Linux）

**操作步骤:**
1. 在 Windows 平台执行核心测试用例
2. 在 macOS 平台执行核心测试用例
3. 在 Linux 平台执行核心测试用例
4. 对比不同平台的测试结果
5. 验证功能一致性

**预期结果:**
- 所有平台功能一致
- 无平台特定错误
- 性能差异在可接受范围内
- 用户体验一致

**实际结果:**
- [ ] 功能一致
- [ ] 无平台错误
- [ ] 性能差异可接受
- [ ] 体验一致

**测试人员签名:** _________________  **测试日期:** _________________

---

## 测试总结

### 测试执行统计

| 测试模块 | 总用例数 | 已执行 | 通过 | 失败 | 阻塞 | 通过率 |
|----------|----------|--------|------|------|------|--------|
| 进程池复用机制 | 5 | 0 | 0 | 0 | 0 | 0% |
| 提示词优化 | 3 | 0 | 0 | 0 | 0 | 0% |
| 会话管理优化 | 4 | 0 | 0 | 0 | 0 | 0% |
| 会话状态同步 | 4 | 0 | 0 | 0 | 0 | 0% |
| 高级缓存策略 | 5 | 0 | 0 | 0 | 0 | 0% |
| 配置管理 | 3 | 0 | 0 | 0 | 0 | 0% |
| 部署策略 | 3 | 0 | 0 | 0 | 0 | 0% |
| 性能对比 | 3 | 0 | 0 | 0 | 0 | 0% |
| 压力测试 | 3 | 0 | 0 | 0 | 0 | 0% |
| 兼容性测试 | 3 | 0 | 0 | 0 | 0 | 0% |
| **总计** | **36** | **0** | **0** | **0** | **0** | **0%** |

### 关键指标达成情况

| 指标 | 目标值 | 实际值 | 达成状态 |
|------|--------|--------|----------|
| 成功率 | ≥95% | _________________ | [ ] 达成 / [ ] 未达成 |
| 平均响应时间 | ≤60s | _________________ | [ ] 达成 / [ ] 未达成 |
| Token 消耗减少 | ≥30% | _________________ | [ ] 达成 / [ ] 未达成 |
| 内存占用减少 | ≥50% | _________________ | [ ] 达成 / [ ] 未达成 |
| CPU 使用率减少 | ≥30% | _________________ | [ ] 达成 / [ ] 未达成 |

### 问题记录

| 问题ID | 严重程度 | 问题描述 | 影响范围 | 状态 |
|--------|----------|----------|----------|------|
| | | | | |

### 测试结论

[ ] 测试通过，可以发布
[ ] 测试未通过，需要修复后重新测试
[ ] 测试部分通过，可以灰度发布

### 测试负责人签名: _________________  **日期:** _________________

### 审核人签名: _________________  **日期:** _________________

---

## 附录

### A. 日志验证指南

本指南帮助测试人员通过日志验证各个功能模块的工作状态。

#### A.1 如何查看日志

1. **打开 VS Code 输出通道**：
   - 按 `Ctrl+Shift+P` 打开命令面板
   - 输入 "Output: Show Output Channels"
   - 选择 "Claude Code GUI"

2. **日志格式说明**：
   - `[Extension]` - 扩展激活和配置相关日志
   - `[ClaudeService]` - Claude 服务相关日志
   - `[ProcessPool]` - 进程池管理相关日志
   - `[ProcessInstance]` - 进程实例相关日志

#### A.2 扩展激活日志验证

**预期日志**：
```
=== CLAUDE CODE GUI EXTENSION ACTIVATING ===
[Extension] Timestamp: 2026-01-28T...
[Extension] ========== PERFORMANCE CONFIGURATION ==========
[Extension] Process Pool Enabled: true
[Extension] Process Pool Size: 3
[Extension] Context Compression Enabled: true
[Extension] Session Sync Enabled: true
[Extension] ================================================
[Extension] Initializing ClaudeService...
```

**验证要点**：
- [ ] 扩展激活成功
- [ ] 性能配置显示正确
- [ ] 所有服务初始化成功

#### A.3 进程池模式日志验证

**预期日志**：
```
[ClaudeService] ========== PROCESS POOL MODE ==========
[ClaudeService] Process pool enabled, using process pool for message sending
[ClaudeService] Initializing new process pool...
[ClaudeService] Process pool configuration: {
  "maxInstances": 3,
  "minInstances": 1,
  "idleTimeout": 300000,
  ...
}
[ClaudeService] ✅ Process pool initialized successfully
```

**验证要点**：
- [ ] 进程池模式已启用
- [ ] 进程池配置正确
- [ ] 进程池初始化成功

#### A.4 进程池初始化日志验证

**预期日志**：
```
[ProcessPool] ========== PROCESS POOL INITIALIZATION ==========
[ProcessPool] Configuration: {
  "maxInstances": 3,
  "minInstances": 1,
  "idleTimeout": 300000,
  "enableSessionSync": false,
  "cacheConfig": {
    "l1Size": 50,
    "l2Size": 200,
    "l3Size": 500
  }
}
[ProcessPool] ✅ Cache adjustment mechanism started
[ProcessPool] ✅ Process pool initialized successfully
[ProcessPool] =================================================
```

**验证要点**：
- [ ] 进程池配置正确
- [ ] 缓存机制已启动
- [ ] 进程池初始化成功

#### A.5 进程实例创建日志验证

**预期日志**：
```
[ProcessPool] Getting available process instance...
[ProcessPool] Current pool size: 0 / 3
[ProcessPool] Pool not full, creating new instance...
[ProcessPool] Creating new process instance: instance-1
[ProcessInstance] ========== CREATING NEW PROCESS INSTANCE ==========
[ProcessInstance] Options: {
  "cwd": "d:\\project\\claude_code_gui",
  "model": "claude-sonnet-4-5-20250929",
  ...
}
[ProcessInstance] Command args: --output-format stream-json --input-format stream-json --verbose --permission-prompt-tool stdio
[ProcessInstance] Using native mode
[ProcessInstance] ✅ Process created with PID: 12345
[ProcessInstance] ✅ Event handlers set up
[ProcessInstance] =================================================
[ProcessPool] ✅ Instance created and added to pool: instance-1
[ProcessPool] Current pool size: 1 / 3
[ProcessPool] ✅ Created and returning new instance: process-12345
```

**验证要点**：
- [ ] 进程实例创建成功
- [ ] 进程 PID 正确
- [ ] 进程池大小正确
- [ ] 事件处理器已设置

#### A.6 消息发送日志验证

**预期日志**：
```
[ProcessInstance] ========== SENDING MESSAGE ==========
[ProcessInstance] Session ID: session-abc123
[ProcessInstance] Message length: 1234
[ProcessInstance] Instance ID: process-12345
[ProcessInstance] Session count updated: 1
[ProcessInstance] Active sessions: 1
[ProcessInstance] Found cached context for session session-abc123
[ProcessInstance] ✅ Message sent to process
[ProcessInstance] ======================================
```

**验证要点**：
- [ ] 会话 ID 正确
- [ ] 消息发送成功
- [ ] 会话计数递增
- [ ] 缓存查找正确

#### A.7 进程复用日志验证

**预期日志**：
```
[ProcessPool] Getting available process instance...
[ProcessPool] Current pool size: 1 / 3
[ProcessPool] Instance instance-1: active, session count = 1
[ProcessPool] ✅ Returning least busy instance: process-12345
```

**验证要点**：
- [ ] 进程实例被复用
- [ ] 没有创建新进程
- [ ] 会话计数正确

#### A.8 上下文压缩日志验证

**预期日志**：
```
[ClaudeService] Context compression enabled
[ProcessInstance] Found cached context for session session-abc123
```

或

```
[ProcessInstance] No cached context found for session session-abc123
```

**验证要点**：
- [ ] 上下文压缩已启用
- [ ] 缓存查找正确
- [ ] 缓存命中或未命中记录正确

#### A.9 进程清理日志验证

**预期日志**：
```
[ProcessPool] Instance ended, removing from pool: instance-1
[ProcessPool] Current pool size: 0 / 3
```

**验证要点**：
- [ ] 空闲进程被清理
- [ ] 进程池大小正确更新

#### A.10 故障转移日志验证

**预期日志**：
```
Claude process closed with code: 1
[ProcessPool] Instance ended, removing from pool: instance-1
[ProcessPool] Getting available process instance...
[ProcessPool] Current pool size: 0 / 3
[ProcessPool] Pool not full, creating new instance...
[ProcessPool] ✅ Created and returning new instance: process-67890
```

**验证要点**：
- [ ] 故障检测成功
- [ ] 故障实例被移除
- [ ] 新实例创建成功
- [ ] 请求重新分配成功

#### A.11 配置更新日志验证

**预期日志**：
```
[Extension] ========== PERFORMANCE CONFIGURATION ==========
[Extension] Process Pool Enabled: true
[Extension] Process Pool Size: 5
[Extension] Context Compression Enabled: true
[Extension] Session Sync Enabled: true
[Extension] ================================================
```

**验证要点**：
- [ ] 配置更新立即生效
- [ ] 配置值正确
- [ ] 无需重启 VS Code

#### A.12 常见日志问题排查

| 问题 | 可能原因 | 解决方案 |
|------|----------|----------|
| 没有看到进程池日志 | 进程池未启用 | 检查 `enableProcessPool` 配置 |
| 进程创建失败 | Claude CLI 不可用 | 检查 Claude CLI 安装和路径 |
| 缓存查找失败 | 缓存未启用 | 检查 `enableContextCompression` 配置 |
| 会话同步延迟 | 同步间隔过大 | 调整 `sessionSyncInterval` 配置 |
| 进程未清理 | 空闲超时过长 | 调整 `idleTimeout` 配置 |

### B. 测试环境配置清单

- [ ] Node.js 22.21.1 已安装
- [ ] VS Code 1.94.0+ 已安装
- [ ] Claude CLI 最新版本已安装
- [ ] TypeScript 5.6+ 已安装
- [ ] 测试配置已正确设置
- [ ] 监控工具已启用
- [ ] 日志记录已启用

### B. 测试数据准备

- [ ] 测试用例数据已准备
- [ ] 旧版本会话数据已准备
- [ ] 性能基准数据已收集
- [ ] 资源监控工具已配置

### C. 测试工具清单

- [ ] VS Code 开发者工具
- [ ] 资源监控工具
- [ ] 负载测试工具
- [ ] 日志分析工具
- [ ] 性能分析工具

### D. 常见问题处理

**问题 1: 进程池初始化失败**
- 检查配置是否正确
- 检查 Claude CLI 是否可用
- 查看错误日志
- 尝试重启 VS Code

**问题 2: 缓存命中率低**
- 检查缓存配置
- 增加缓存大小
- 检查缓存驱逐策略
- 验证缓存实现

**问题 3: 会话状态同步延迟**
- 检查网络连接
- 减少同步间隔
- 检查同步日志
- 验证同步机制

**问题 4: 内存泄漏**
- 检查长时间运行测试
- 分析内存使用趋势
- 检查资源清理逻辑
- 验证缓存驱逐策略

---

## 文档变更记录

| 版本 | 日期 | 修改人 | 修改内容 |
|------|------|--------|----------|
| v1.0 | 2026-01-28 | 初始版本 | 创建完整的测试用例操作文档 |
| v1.1 | 2026-01-28 | 更新 | 基于新增日志更新测试用例，添加详细的日志验证步骤和日志验证指南 |

---

**文档结束**
