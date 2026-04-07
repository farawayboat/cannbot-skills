# Knowledge Base Overhaul Design Spec

**Date:** 2026-04-07
**Scope:** 知识库清洗、重组、验证工具、Obsidian 管理体系
**Out of scope:** Agent 架构改造、workflow 修改、prompt 修改

---

## 1. 背景与问题

当前知识库（`docs/knowledge/`）存在两个根本问题：

1. **质量不可靠** — 62 个 MD 文件，大部分是 AI 生成/提取的，未经人工验证。标注了"三源交叉验证"但验证本身也是 AI 做的。
2. **没被实际使用** — Agent 系统设计了 knowledge agent、knowledge_match.py、HARD-GATE checklist 等机制，但实际执行时 AI agent 跳过这些步骤，直接用预训练知识。

根本矛盾：用 AI 生成的知识来约束 AI，等于没有约束。

## 2. 设计原则

- 知识只有两种状态：**verified**（可用）和 **draft**（不可用），没有中间态
- verified 的判定必须有客观依据（SDK 头文件、真实 case、官方文档原文）
- AI 只消费 verified/ 目录，永远不读 draft/
- 人工通过 Obsidian 管理 draft → verified 的审核流程
- 本次不修改任何 agent prompt、workflow 文件或 knowledge_match.py

## 3. 目录结构

```
docs/knowledge/
├── verified/                         # AI 生产知识库（3-5 个文件，≤2000 行）
│   ├── api_whitelist_950_regbase.md  # 经 SDK 头文件验证的 API 清单
│   ├── api_whitelist_910b_membase.md # 经 SDK 头文件验证的 API 清单
│   ├── pitfalls.md                   # 每条有真实 case 的踩坑经验
│   ├── hardware_spec.md              # 来源标注 SDK 或官方文档的硬件约束
│   └── VERIFICATION.md               # 验证标准说明
│
├── draft/                            # Obsidian 工作区（未验证素材）
│   ├── 950/                          # 现有 950/*.md 迁移
│   │   ├── regbase/
│   │   └── dag/
│   ├── 910b/                         # 现有 910b/*.md 迁移
│   ├── common/                       # 现有 common/*.md 迁移
│   └── operator_cards/               # 现有 operator_cards/ 迁移
│
├── .obsidian/                        # Obsidian 配置（在 .gitignore 中）
└── INDEX.md                          # Vault 入口（Obsidian 首页）
```

## 4. 验证标准

每条知识必须满足至少一个：

| 标准 | 判定方法 | 适用于 |
|------|---------|--------|
| SDK 头文件可验证 | `$ASCEND_HOME_PATH/include/` 中 grep 到对应声明 | api_whitelist |
| 真实编译验证 | 有实际编译通过/失败的记录 | pitfalls |
| 真实精度 case | 有具体算子的精度测试结果佐证 | pitfalls |
| 官方文档原文 | 直接引用 CANN 官方文档，附路径 | hardware_spec |

## 5. verified/ 文件格式

### 5.1 api_whitelist_*.md

```markdown
## §A 基础计算 API

### Abs
- **声明**: `template<typename T> void Abs(LocalTensor<T>& dst, const LocalTensor<T>& src, uint32_t count)`
- **SDK 来源**: `$ASCEND_HOME_PATH/include/aclnn/xxx.h:123`
- **支持 dtype**: float16, float32
- **验证状态**: confirmed (2026-04-07)

### SomeApiThatDoesNotExist
- **验证状态**: not_found — 未在 SDK 头文件中找到，已从白名单移除
```

每个 API 条目必须有 `SDK 来源` 和 `验证状态` 字段。

### 5.2 pitfalls.md

```markdown
## P001: ReduceSum mask 参数必须 32 字节对齐

**平台**: ascend950 regbase
**症状**: 编译通过但运行时结果全零
**case**: sample_permute 算子开发中发现 (commit abc1234)
**原因**: mask 未对齐导致硬件静默忽略
**修复**: 确保 mask buffer 地址 32B 对齐

## P002: (无 case 的条目不收录)
```

每条 pitfall 必须有 `case` 字段。没有真实 case 的留在 draft/。

### 5.3 hardware_spec.md

```markdown
## ascend950

- **UB 大小**: 256KB (来源: $ASCEND_HOME_PATH/include/xxx.h)
- **向量对齐**: 32B (来源: CANN 官方文档 §x.x)
- ...

## ascend910b

- **UB 大小**: 192KB (来源: ...)
- ...
```

每条必须有 `来源` 标注。

## 6. 自动验证工具

### 6.1 verify_whitelist.py

```
路径: scripts/fusion_ops/verify_whitelist.py

输入:
  - verified/api_whitelist_*.md（或 draft 中的旧 api_whitelist.md）
  - $ASCEND_HOME_PATH/include/

输出:
  - 验证报告（stdout / JSON）
  - 每个 API: confirmed（附头文件路径:行号）/ not_found / signature_mismatch

用法:
  python scripts/fusion_ops/verify_whitelist.py \
    --whitelist docs/knowledge/verified/api_whitelist_950_regbase.md \
    --include-dir $ASCEND_HOME_PATH/include/

可选 --fix 模式: 自动在 md 文件中追加/更新验证状态注释

API 名解析规则:
  - 从 md 文件中提取反引号包裹的标识符（如 `Abs`, `ReduceSum`）
  - 在头文件中搜索模式: "void {API}(" 或 "auto {API}(" 或 "inline.*{API}("
  - 匹配时忽略命名空间前缀（AscendC:: 等）
```

### 6.2 classify_knowledge.py

```
路径: scripts/fusion_ops/classify_knowledge.py

输入: docs/knowledge/**/*.md（现有全部知识文件）

输出: 分类报告（stdout / JSON），每个文件的建议处置

逻辑:
  1. 检测 @source 标签 → 记录来源类型
  2. 提取文件中的 API 名 → 和 CANN 头文件交叉比对 → 算出"可验证率"
  3. 和 docs/ascendc_dev_guide/ 做文本相似度比对 → 标记"官方文档重复"
  4. 建议处置: verified / duplicate / draft / delete

用法:
  python scripts/fusion_ops/classify_knowledge.py \
    --knowledge-dir docs/knowledge/ \
    --include-dir $ASCEND_HOME_PATH/include/ \
    --guide-dir docs/ascendc_dev_guide/
```

## 7. 迁移方案

### 7.1 文件迁移规则

| 现有路径 | 去向 | 条件 |
|---------|------|------|
| `950/regbase/api_whitelist.md` | verify_whitelist.py 验证 → confirmed 条目进 `verified/api_whitelist_950_regbase.md` | not_found 条目留 draft 备注 |
| `910b/api_whitelist.md` | 同上 → `verified/api_whitelist_910b_membase.md` | |
| `950/hardware_spec.md` + `910b/hardware_spec.md` | 人工审核 → 合并进 `verified/hardware_spec.md`，按平台分节 | |
| `*/pitfalls_*.md`（6 个文件） | 有真实 case 的条目 → `verified/pitfalls.md`；无 case 的留 draft | |
| 与 `ascendc_dev_guide/` 高度重复的文件 | classify_knowledge.py 标记 → 删除 | 标题+关键词重合率 >70% 视为重复，人工确认后删除 |
| 其余所有文件 | → `draft/` 对应子目录，保留原有结构 | |

### 7.2 兼容性

现有 CLAUDE.md、agent prompt、workflow 中的路径引用（如 `docs/knowledge/950/regbase/api_whitelist.md`）**本次不修改**。

- `draft/` 保留原有子目录结构，旧路径移到 draft 下后需要更新
- 但这属于 agent 架构改造的范围，不在本次 scope 内
- 本次迁移后，旧路径会失效 → **这是已知的临时状态**，在后续 agent 架构改造中统一切到 `verified/`。在此之前，现有 agent 系统的知识加载功能会中断，这是可接受的（因为它本来也没被有效使用）

### 7.3 不动的部分

- `docs/ascendc_dev_guide/` — 官方文档原文
- `docs/op_dev_tool_guide/` — 工具指南
- `scripts/fusion_ops/knowledge_match.py` — agent 消费侧
- 所有 agent prompt 和 workflow 文件

## 8. Obsidian 配置

- 打开 `docs/knowledge/` 作为 Vault
- `.obsidian/` 加入项目 `.gitignore`
- `draft/` 文件用 Obsidian tag 标记验证进度：`#unverified`、`#verifying`、`#verified`
- 验证通过的条目提取到 `verified/` 对应文件后，在 draft 原文标记 `#migrated`
- `INDEX.md` 作为 Vault 首页，列出 verified/ 和 draft/ 的概览

## 9. 交付物清单

| 交付物 | 说明 |
|--------|------|
| `docs/knowledge/verified/` 目录 | 3-5 个经过验证的核心知识文件 |
| `docs/knowledge/draft/` 目录 | 现有文件迁移后的工作区 |
| `docs/knowledge/VERIFICATION.md` | 验证标准文档 |
| `docs/knowledge/INDEX.md` | Obsidian Vault 首页 |
| `scripts/fusion_ops/verify_whitelist.py` | API 白名单自动验证脚本 |
| `scripts/fusion_ops/classify_knowledge.py` | 知识文件自动分类脚本 |
| `.gitignore` 更新 | 添加 `.obsidian/` |
| 分类报告 | classify_knowledge.py 的运行结果，供人工审阅 |
| 验证报告 | verify_whitelist.py 的运行结果 |
