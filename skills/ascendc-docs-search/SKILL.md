---
name: ascendc-docs-search
description: Ascend C 开发资源搜索与检索。在本地 2132 个 API 文档、340+ 示例代码中高效定位所需信息，找不到时通过在线搜索兜底。当用户询问 Ascend C API 用法、函数签名、参数含义、示例代码、数据类型支持、对齐要求，或需要查找某个功能"怎么实现"、"有没有现成的 API"时触发。即使用户只说"怎么搬数据"、"有没有 Softmax"、"Add 怎么用"，只要涉及 Ascend C 编程，都应使用此技能。
---

# Ascend C 开发资源搜索

## 核心理念

**先搜本地，再查在线。** 本地有 2132 个 API 文档和 340+ 示例代码，覆盖绝大多数开发场景。搜索的关键不是"有什么"，而是**怎么搜**——用正确的命令在正确的目录里找到答案。

## 搜索决策树

拿到一个问题后，按此顺序检索：

```
问题类型判断
├── "某个 API 怎么用 / 参数是什么 / 支持什么类型"
│   → 步骤 1：按名称搜 API 文档
│     ls asc-devkit/docs/api/context/ | grep -i "APIName"
│   → 步骤 2：必须检查变体（见下方"变体搜索"）
│   → 步骤 3：读取匹配文件，关注"函数原型"和"参数说明"
│
├── "怎么实现某个功能 / 有没有现成 API"
│   → 步骤 1：按功能关键词搜文档内容
│     grep -rl "关键词" asc-devkit/docs/api/context/ | head -10
│   → 步骤 2：在示例代码中搜索用法
│     grep -rn "关键词" asc-devkit/examples/ --include="*.asc" | head -10
│   → 步骤 3：找不到则查在线文档
│
├── "某个示例 / 最佳实践 / 怎么写双缓冲"
│   → 直接查示例代码（见 references/example-catalog.md）
│     grep -rl "关键词" asc-devkit/examples/ --include="*.asc" | head -10
│
└── 以上都找不到
    → 在线搜索兜底（见下方"在线搜索"）
```

## Quick Search Examples

### 1. 查找某个 API 的所有文档

```bash
# 查找 DataCopy 相关的所有 API 文档
ls asc-devkit/docs/api/context/ | grep -i "DataCopy"
# 结果可能有：DataCopy.md, DataCopy-25.md, DataCopy-77.md ...
# 必须逐一查看，不同变体功能可能完全不同！
```

### 2. 按功能搜索（不知道 API 名字时）

```bash
# 搜索数据搬运相关 API
grep -rl "数据搬运\|数据拷贝" asc-devkit/docs/api/context/ | head -10

# 搜索类型转换相关 API
grep -rl "类型转换\|Cast" asc-devkit/docs/api/context/ | head -10

# 搜索同步相关 API
grep -rl "同步\|Barrier\|Sync" asc-devkit/docs/api/context/ | head -10
```

### 3. 按硬件平台过滤

```bash
# 查找 A3 服务器（950PR）支持的 Add API
grep -l "Ascend 950PR" asc-devkit/docs/api/context/Add*.md

# 查找 A2 服务器支持的 API
grep -l "Atlas A2" asc-devkit/docs/api/context/Gather*.md
```

### 4. 在示例中搜索某个 API 的用法

```bash
# 搜索 DataCopy 在示例中的实际用法
grep -rn "DataCopy" asc-devkit/examples/ --include="*.asc" | head -10

# 搜索双缓冲的实现示例
grep -rl "bufNum\|DoubleBuffer\|double.*buffer" asc-devkit/examples/ --include="*.asc"

# 搜索流水线相关示例
grep -rn "EnQue\|DeQue\|TPipe" asc-devkit/examples/ --include="*.asc" | head -10
```

### 5. 查找某个数据类型支持哪些 API

```bash
# 查找支持 bfloat16 的 API
grep -rl "bfloat16" asc-devkit/docs/api/context/ | head -20
```

### 6. 查找对齐要求

```bash
# 查找某个 API 的对齐约束
grep -A 5 "对齐\|alignment\|Restriction" asc-devkit/docs/api/context/DataCopy.md
```

## API 变体搜索（强制步骤）

Ascend C 有 **240+ 个带数字后缀的 API 变体**，同名 API 的不同变体功能可能完全不同。这是最容易出错的地方。

**每次查找 API 时，必须执行以下步骤：**

1. **列出所有变体**：
   ```bash
   ls asc-devkit/docs/api/context/ | grep -iE "^APIName"
   ```

2. **逐一确认功能**：读取每个变体的"功能说明"和"函数原型"，确认哪个是需要的

3. **常见变体差异**：
   - 不同重载形式（mask 模式 vs 连续模式）
   - 不同输入类型组合
   - 不同硬件平台支持

**示例**：查找 Add 的所有变体
```bash
ls asc-devkit/docs/api/context/ | grep -iE "^Add"
# 可能输出：Add.md, Add-25.md, Add-91.md ...
# 每个文件对应不同的函数重载，必须逐一确认
```

## 单个 API 文档的结构

每个 API 文档（`asc-devkit/docs/api/context/*.md`）遵循固定结构：

```
1. 产品支持情况（表格：哪些型号支持此 API）
2. 功能说明（一段话描述 API 做什么）
3. 函数原型（C++ 模板函数签名，可能有多个重载）
4. 参数说明（表格：模板参数 + 函数参数）
5. 返回值（如有）
6. 约束说明 / Restriction（对齐要求、数据类型限制等）
7. 调用示例（代码片段）
```

**阅读建议**：快速定位时先看"功能说明"和"函数原型"，确认是否匹配需求后再看参数细节。

## 在线搜索

仅在本地资源找不到时使用。

```bash
# 基础搜索（推荐中文关键词）
python skills/ascendc-docs-search/scripts/ascend_search_client.py "Ascend C 临时内存申请" --max_results 5

# 带版本过滤
python skills/ascendc-docs-search/scripts/ascend_search_client.py "Ascend C API" --version "8.5.0"

# 获取搜索结果的详细内容
python skills/ascendc-docs-search/scripts/ascend_content_fetcher.py <URL>
```

**依赖安装**：`pip install -r skills/ascendc-docs-search/requirements.txt`

## 参考资料

| 文件 | 内容 | 何时查阅 |
|------|------|---------|
| [API 文档索引](references/api-index.md) | API 分类总览 + 搜索策略 | 需要了解 API 全景或按分类搜索时 |
| [示例代码目录](references/example-catalog.md) | 示例代码索引 + 按场景检索 | 需要找示例代码或最佳实践时 |
| [环境兼容性表](references/compatibility.md) | 版本、硬件、对齐要求 | 确认 API 兼容性时 |
