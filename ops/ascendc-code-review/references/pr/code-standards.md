# 代码规范检查清单

本文档提供全面的代码审查标准，按优先级和类型组织。

---

## 目录

1. [安全性检查（最高优先级）](#安全性检查)
2. [正确性检查](#正确性检查)
3. [性能检查](#性能检查)
4. [可维护性检查](#可维护性检查)
5. [语言特定检查](#语言特定检查)
6. [配置文件检查](#配置文件检查)

---

## 安全性检查

### 输入验证

- [ ] 所有外部输入都经过验证和清理
- [ ] 文件路径检查防止目录遍历
- [ ] 用户输入长度限制
- [ ] 类型检查和转换安全

### 注入防护

| 类型 | 检查点 |
|------|--------|
| SQL 注入 | 使用参数化查询，禁止字符串拼接 SQL |
| 命令注入 | 避免直接执行用户输入，使用白名单 |
| XSS | 输出编码，使用安全的模板引擎 |
| 路径遍历 | 验证和规范化文件路径 |

### 敏感信息

- [ ] 无硬编码密码、API Key、Token
- [ ] 敏感配置使用环境变量或密钥管理
- [ ] 日志不输出敏感信息
- [ ] 错误信息不暴露系统细节

### 权限和认证

- [ ] 关键操作有权限检查
- [ ] 认证逻辑完整
- [ ] 会话管理安全

---

## 正确性检查

### 逻辑正确性

- [ ] 条件判断逻辑正确
- [ ] 循环边界正确（off-by-one 错误）
- [ ] 递归有正确的终止条件
- [ ] 状态转换合法

### 边界条件

- [ ] 空输入处理
- [ ] 空集合/数组处理
- [ ] 最大值/最小值边界
- [ ] 并发边界（竞态条件）

### 错误处理

```python
# 好的做法
def read_file(path):
    if not os.path.exists(path):
        raise FileNotFoundError(f"文件不存在: {path}")
    try:
        with open(path, 'r') as f:
            return f.read()
    except IOError as e:
        logger.error(f"读取文件失败: {e}")
        raise

# 不好的做法
def read_file(path):
    f = open(path, 'r')  # 可能失败，未处理
    return f.read()       # 资源未关闭
```

- [ ] 异常类型具体，非笼统的 Exception
- [ ] 错误信息清晰有用
- [ ] 资源正确释放（使用 with/try-finally）
- [ ] 失败时有适当的回滚或恢复

---

## 性能检查

### 算法效率

- [ ] 时间复杂度可接受
- [ ] 避免不必要的嵌套循环
- [ ] 使用合适的数据结构
- [ ] 避免重复计算（缓存/记忆化）

### 资源使用

| 资源 | 检查点 |
|------|--------|
| 内存 | 避免大对象复制，及时释放 |
| 连接 | 使用连接池，及时关闭 |
| 文件 | 批量读写，避免频繁 IO |
| 网络 | 减少请求次数，使用缓存 |

### 常见性能问题

```python
# 问题：循环中重复查询
for user in users:
    data = db.query(f"SELECT * FROM profile WHERE id={user.id}")  # N+1 问题

# 改进：批量查询
user_ids = [u.id for u in users]
profiles = db.query(f"SELECT * FROM profile WHERE id IN ({user_ids})")
```

- [ ] 无 N+1 查询问题
- [ ] 数据库查询有索引支持
- [ ] 大数据处理使用流式/分批
- [ ] 缓存策略合理

---

## 可维护性检查

### 命名规范

| 元素 | 规范 | 示例 |
|------|------|------|
| 变量 | 有意义、描述性 | `userCount` 而非 `uc` |
| 函数 | 动词开头、表意图 | `getUserById()` |
| 类 | 名词、PascalCase | `UserAccount` |
| 常量 | 全大写+下划线 | `MAX_RETRY_COUNT` |

### 函数设计

- [ ] 单一职责（一个函数做一件事）
- [ ] 长度适中（通常 < 50 行）
- [ ] 参数数量合理（通常 < 4 个，否则用对象）
- [ ] 避免深层嵌套（> 3 层考虑重构）

### 代码组织

- [ ] 相关代码放在一起
- [ ] 避免重复代码（DRY 原则）
- [ ] 模块边界清晰
- [ ] 依赖关系明确

### 注释质量

```python
# 好的注释：解释为什么
# 使用指数退避重试，因为第三方 API 可能有临时故障
for i in range(MAX_RETRIES):
    ...

# 不好的注释：重复代码内容
# 循环 3 次
for i in range(3):
    ...
```

- [ ] 注释解释 "为什么" 而非 "是什么"
- [ ] 复杂逻辑有说明
- [ ] 公共 API 有文档
- [ ] TODO 有追踪编号

---

## 语言特定检查

### Python

| 检查项 | 要求 |
|--------|------|
| 字符串格式化 | 使用 f-string |
| 资源管理 | 使用 `with` 语句 |
| 类型提示 | 关键函数添加类型注解 |
| 导入 | 避免 `from module import *` |
| 默认参数 | 避免可变默认参数 `def f(l=[])` |

```python
# 危险：可变默认参数
def add_item(item, items=[]):  # items 在调用间共享！
    items.append(item)
    return items

# 安全
def add_item(item, items=None):
    if items is None:
        items = []
    items.append(item)
    return items
```

### C/C++

| 检查项 | 要求 |
|--------|------|
| 内存管理 | 检查 malloc 返回值，成对 free |
| 缓冲区 | 检查边界，使用安全函数 |
| 资源 | 使用 RAII 模式 |
| 指针 | 避免裸指针，使用智能指针 |

```cpp
// 安全的资源管理
auto ptr = std::make_unique<Resource>();
// 自动释放，无需手动 delete
```

**AscendC 算子代码**：当 C/C++ 代码包含 `__aicore__`、`__global__`、`GM_ADDR`、`LocalTensor`、`TPipe` 等特征时，对该类文件改用 [ascendc-code-review](../../ascendc-code-review/SKILL.md) skill 进行领域专项审查（同步、内存对齐、Tiling、Matmul 等 NPU 特有问题），必要时结合 [ascendc-api-best-practices](../../ascendc-api-best-practices/SKILL.md) 查阅 API 约束。**领域规范与基本 C/C++ 规范同时执行，不可偏废。**

---

## 配置文件检查

### CMake

- [ ] 变量作用域正确（PARENT_SCOPE）
- [ ] 依赖版本明确指定
- [ ] 条件编译逻辑正确
- [ ] 路径使用跨平台方式

### JSON/YAML

- [ ] 语法正确
- [ ] 无敏感信息
- [ ] 键名一致
- [ ] 必填字段完整

### Shell 脚本

- [ ] 使用 `set -e` 或显式错误处理
- [ ] 变量加引号 `"$VAR"`
- [ ] 避免使用 `eval`
- [ ] 路径处理兼容不同系统

---

## 审查优先级

按严重程度排序审查意见：

1. **🔴 阻塞**：安全漏洞、数据丢失风险、系统崩溃
2. **🟠 严重**：功能 bug、严重性能问题
3. **🟡 中等**：潜在 bug、代码质量问题
4. **🟢 建议**：风格改进、小优化
