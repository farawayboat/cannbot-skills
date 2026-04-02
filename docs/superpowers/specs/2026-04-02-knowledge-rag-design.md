# Knowledge RAG System Design Spec

## 概述

将知识库从"文件+硬编码路径"升级为 agentic RAG 系统。两个组件互补：
- `knowledge_match.py`（轻量脚本）：子 Agent 启动时自动跑，基于 @keywords 元数据快速匹配
- `ascendc-fusion-ops-knowledge`（知识检索 Agent）：MasterAgent 按需调用，处理复杂查询

## 不改变的部分

- `${PLATFORM_DIR}` 引用机制
- 子 Agent 的知识加载方式（仍用 knowledge_match.py 做 proactive）
- 知识文件目录结构（刚整理完的 common/910b/950/operator_cards）
- 不引入向量数据库

---

## 组件 1：知识检索 Agent（`ascendc-fusion-ops-knowledge`）

### 角色

知识库专家。接收自然语言问题或结构化查询，从知识库中找到精确答案并附出处。只读，不修改任何文件。

### 调用者

仅 MasterAgent 调用。子 Agent 不直接调用（避免二级调度）。

### 输入

MasterAgent 在 Task prompt 中传入：
- `query`：自然语言问题（如"ascend950 regbase 上怎么做 fp32→fp8 Cast"）
- `platform_dir`：目标平台知识目录（如 `docs/knowledge/950/`）
- `context`（可选）：spec.json 或 design.md 路径，用于上下文理解

### 内部工作流

1. 从 query 提取搜索关键词（中英文、API 名、错误信息）
2. Read `docs/knowledge/INDEX.md` 定位候选文件范围
3. Grep 候选文件搜索关键词（按相关度排序）
4. Read 匹配的章节（精确到行号范围）
5. 如果没找到：
   - 扩展同义词重搜（rsqrt ↔ 倒数平方根、fp8 ↔ e4m3 等）
   - 搜索 `docs/knowledge/common/` 平台无关文件
   - 搜索 CANN 官方文档（`docs/ascendc_dev_guide/`、`docs/op_dev_tool_guide/`）
6. 组装答案返回

### 输出格式

```json
{
  "answers": [
    {
      "question": "fp32→fp8 Cast 怎么做",
      "answer": "使用 Cast<fp8e4m3_t, float, CAST_B32_TO_B8_FP8>(dst, src, mask)，仅支持 CAST_RINT",
      "source": "docs/knowledge/950/regbase/api_whitelist.md:L142-L155",
      "confidence": "high"
    }
  ],
  "not_found": ["未找到：xxx 的相关信息"],
  "suggested_keywords": ["fp8e4m3_t", "CAST_B32_TO_B8_FP8"]
}
```

### confidence 级别

- `high`：知识库有明确答案，引用了具体章节
- `medium`：知识库有相关信息但不完全匹配，需要推理
- `not_found`：知识库没有覆盖，明确告知 MasterAgent（避免 MasterAgent 用预训练知识猜）

### Agent 定义

```yaml
name: ascendc-fusion-ops-knowledge
description: "知识库检索。根据自然语言问题从知识库中查找精确答案，返回答案+出处+置信度。"
model: sonnet
disallowedTools: Edit, Write, NotebookEdit
```

Prompt 结构遵循 S1-S7 标准模板：
- S1：角色（知识检索专家）+ 边界（❌ 不修改文件、❌ 不猜测知识库没有的信息、❌ 不执行代码）
- S2-S3：共享行为准则和纪律（与其他 agent 一致）
- S4：资源协议（INDEX.md 为入口，按 platform_dir 搜索）
- S5：搜索工作流（上述 6 步）
- S6：输出规范（上述 JSON 格式）
- S7：Agent 特有纪律（HARD-GATE：必须先读 INDEX.md；Red Flag：搜不到不猜）

### 4 个触发场景

| 场景 | 工作流位置 | 查询内容 | 目的 |
|------|-----------|---------|------|
| 设计前 | Step 2.1（与 gather 并行） | spec.json 涉及的 pitfalls、tiling 模式、编程约束 | 提前发现风险 |
| 设计后 API 确认 | Step 2.3（design 草稿后） | 计算流程中的每个 API 是否可用 | 确认 API 签名 |
| 调试 | 精度/编译错误调度前 | 错误信息相关的 pitfalls | 缩小根因范围 |
| 咨询 | 模式 3 | 用户的具体技术问题 | 直接回答 |

---

## 组件 2：knowledge_match.py 改进

### 2.1 补全 @keywords 元数据

检查所有知识文件，为缺失 @keywords 的章节补齐标签。

**检查方法**：
```bash
python scripts/fusion_ops/knowledge_match.py --platform-dir docs/knowledge/950 --keywords dummy --format json
# 查看 total_sections_scanned vs 有 keywords 的 section 数
```

**补全规则**：
- 每个 `## N.` 章节必须有 @keywords 行
- 关键词包含：API 名、错误码、dtype 名、中英文术语
- 5-15 个关键词/章节

### 2.2 同义词表

在 knowledge_match.py 中新增同义词扩展：

```python
SYNONYMS = {
    "rsqrt": ["倒数平方根", "Newton-Raphson", "reciprocal_sqrt"],
    "fp8": ["e4m3", "e5m2", "float8", "mxfp8", "fp8e4m3_t"],
    "reduce": ["归约", "ReduceSum", "WholeReduceSum", "累加"],
    "broadcast": ["广播", "BroadcastTo"],
    "cast": ["类型转换", "Cast", "CAST_B16_TO_B32", "dtype转换"],
    "tiling": ["切分", "分片", "TilingData", "tileLength"],
    "contiguous": ["连续", "IgnoreContiguous", "non_contiguous"],
    "double_buffer": ["双缓冲", "TQue", "EnQue", "DeQue"],
}
```

匹配时：用户关键词先扩展同义词，再与 @keywords 匹配。

### 2.3 模糊匹配

现有逻辑是精确子串匹配（`kw_lower in k.lower()`），改进为：
- 子串匹配（保留）
- 前缀匹配：`kw` 是 `keyword` 的前缀时也匹配
- 驼峰/下划线互转：`ReduceSum` 匹配 `reduce_sum`

不引入 Levenshtein（过重，误匹配风险高）。

---

## 实施范围

### 新增文件

| 路径 | 说明 |
|------|------|
| `agents/ascendc-fusion-ops/ascendc-fusion-ops-knowledge.md` | 知识检索 Agent prompt（S1-S7） |

### 修改文件

| 路径 | 变化 |
|------|------|
| `scripts/fusion_ops/knowledge_match.py` | 加同义词表 + 模糊匹配 |
| `teams/ascendc-fusion-ops-team/references/workflows/new_operator.md` | Step 2.1 加知识检索 Agent 调度 |
| `teams/ascendc-fusion-ops-team/CLAUDE.md` | Agent 角色表加 knowledge agent |
| `docs/knowledge/**/*.md` | 补全缺失的 @keywords 标签 |
| `tests/fusion_ops/test_agent_consistency.py` | glob pattern 可能需更新 |

### 不改的文件

- 其他 8 个 agent prompt（它们继续用 knowledge_match.py）
- INDEX.md（结构不变，知识检索 Agent 读它做路由）
- init.sh（新 agent 文件名符合 glob，自动被符号链接）

---

## 验证方案

1. **knowledge_match.py 改进验证**：用同义词查询测试（"rsqrt" 应匹配到 "Newton-Raphson" 章节）
2. **知识检索 Agent 单元测试**：dispatch Agent 问 3 个已知有答案的问题 + 1 个知识库没有的问题
3. **端到端验证**：重新跑 rmsnorm_dynamic_mx_quant 设计阶段，对比有无知识 Agent 的设计质量
