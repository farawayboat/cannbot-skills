# GitCode PR 代码检视流程示例

本文档展示完整的 PR 代码检视流程，包含用户逐个确认机制。

## 流程概览

```
用户请求检视 → 解析PR → 获取文件变更 → 调用检视skill → 
生成检视列表 → 用户逐个确认 → 提交检视意见 → 生成报告
```

## 完整示例：检视 PR #4408

### 步骤 1：用户发起检视请求

**用户输入**：
```
请检视 https://gitcode.com/cann/ops-nn/pull/4408
```

### 步骤 2：解析 PR 信息

**系统执行**：
```python
owner = "cann"
repo = "ops-nn"
number = 4408
token = os.environ.get("GITCODE_TOKEN")
```

### 步骤 3：获取文件变更列表

**API 调用**：
```bash
GET https://api.gitcode.com/api/v5/repos/cann/ops-nn/pulls/4408/files.json
```

**返回数据**：
- 文件总数：23
- 主要变更文件：
  - conv3d_bp_intf_base.h（新增 bias 相关接口）
  - conv_bp_sub_func.h（修改 bias 计算逻辑）
  - aclnn_convolution.cpp（移除 host 侧 bias add）

### 步骤 4：调用检视 skill

**调用 ascendc-code-review skill**：
- 读取 cpp-secure.md（安全编码规范）
- 读取 ascendc-topk.md（TOPK 问题清单）
- 对关键代码片段进行假设检验检视

**假设检验示例**：

```markdown
原假设 H0：Init 函数参数变更不影响已有代码
备择假设 H1：Init 函数参数变更破坏向后兼容性
自信值：0%

证据收集：
1. ✅ 规范违反（+40%）：违反 cpp-secure.md 规范 10.5
2. ✅ 上下文防御缺失（+30%）：未提供旧版本接口
3. ✅ 函数调用链风险（+25%）：所有调用点需修改

自信值计算：40% + 30% + 25% = 95% > 60%
判定结果：⚠️ FAIL（需修复）
```

### 步骤 5：生成检视意见列表

**检视意见 #1**：
```json
{
  "severity": "high",
  "emoji": "🔴",
  "issue_type": "API 向后兼容性破坏",
  "location": {
    "file": "conv3d_bp_intf_base.h",
    "line": 49,
    "commit_id": "c33da9c..."
  },
  "violation": "cpp-secure.md 规范 10.5",
  "description": "Init 函数新增 hasBias_ 参数改变函数签名...",
  "suggestion": "提供两个版本的 Init 函数保持向后兼容...",
  "code_snippet": "__aicore__ inline void Init(..., const bool hasBias_=false)"
}
```

**检视意见 #2**：
```json
{
  "severity": "high",
  "emoji": "🔴",
  "issue_type": "架构条件编译移除风险",
  "location": {
    "file": "conv3d_bp_intf_base.h",
    "line": 82
  },
  ...
}
```

（共生成 7 条检视意见：5 高风险 + 1 中风险 + 1 低风险）

### 步骤 6：用户逐个确认（关键步骤）

#### 检视意见 #1 确认

**系统展示**：
```
检视意见 #1 / 7

🔴 高风险 - API 向后兼容性破坏
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
文件：conv3d_bp_intf_base.h
行号：49
违反规范：cpp-secure.md 规范 10.5 - 外部接口变更必须考虑兼容性

问题说明：
Init 函数新增 hasBias_ 参数改变了函数签名，未提供旧版本接口或迁移文档，
可能导致已有调用代码编译失败。

建议修复：
1. 提供两个版本的 Init 函数（旧版本和新版本）保持向后兼容
2. 或在文档中明确说明这是破坏性改动，列出所有需要修改的调用点
3. 若仅内部使用，需确认所有调用点已同步更新

问题代码：
__aicore__ inline void Init(const conv_bp_v2_kernel::TConv3DInputV2Tiling * tiling, 
                             const bool hasBias_=false)
```

**使用 question tool 询问用户**：
```json
{
  "questions": [{
    "question": "是否提交此检视意见到 PR？",
    "header": "检视意见确认",
    "options": [
      {
        "label": "提交此检视意见",
        "description": "将检视意见提交到 PR 的对应代码行（conv3d_bp_intf_base.h:49）"
      },
      {
        "label": "跳过此检视意见",
        "description": "不提交此检视意见，继续下一个"
      },
      {
        "label": "修改检视内容",
        "description": "自定义检视意见内容后再提交"
      },
      {
        "label": "查看更多细节",
        "description": "查看完整的假设检验过程、证据链和自信值计算"
      },
      {
        "label": "暂停检视流程",
        "description": "停止检视，保存当前进度（已确认 1/7）"
      }
    ]
  }]
}
```

**用户选择**：`提交此检视意见`

**系统执行**：
```bash
POST https://api.gitcode.com/api/v5/repos/cann/ops-nn/pulls/4408/comments

Body:
{
  "body": "🔴 **API 向后兼容性破坏**\n\n**违反规范**：cpp-secure.md 规范 10.5 - 外部接口变更必须考虑兼容性\n\n**风险说明**：\nInit 函数新增 hasBias_ 参数改变了函数签名，未提供旧版本接口或迁移文档，可能导致已有调用代码编译失败。\n\n**建议修复**：\n1. 提供两个版本的 Init 函数（旧版本和新版本）保持向后兼容\n2. 或在文档中明确说明这是破坏性改动，列出所有需要修改的调用点\n3. 若仅内部使用，需确认所有调用点已同步更新",
  "commit_id": "c33da9c...",
  "path": "conv3d_bp_intf_base.h",
  "position": 49
}

返回：
{
  "id": 170668752,
  "note_id": null,
  "created_at": "2026-05-08T17:33:12+08:00",
  "comment_type": "diff_comment"
}
```

**系统反馈**：
```
✅ 已提交检视意见 #1（评论ID：170668752）
```

#### 检视意见 #2 确认

（重复步骤 6 的流程...）

**用户选择**：`提交此检视意见`

**系统反馈**：
```
✅ 已提交检视意见 #2（评论ID：170668774）
```

#### 检视意见 #3 确认

**用户选择**：`查看更多细节`

**系统展示**：
```
## 假设检验过程（完整证据链）

### 原假设 H0
computeBiasOnce_ 在使用前已正确初始化

### 备择假设 H1
computeBiasOnce_ 可能未初始化导致未定义行为

### 证据收集过程

**证据 1：规范违反（+40%）**
- 违反 cpp-secure.md 规范 3.1：禁止使用未初始化的变量
- Kernel 模板类成员变量必须在 Init() 函数中初始化

**证据 2：上下文防御缺失（+30%）**
- 搜索 computeBiasOnce_ 关键词，未发现初始化代码
- 使用 grep 搜索结果：
  ```
  conv_bp_sub_func.h:59: if (...&& !self->ctx.computeBiasOnce_)  # 使用
  conv_bp_sub_func.h:66: self->ctx.computeBiasOnce_ = true;      # 赋值
  conv3d_bp_large_attribute_func.h:104: if (!self->ctx.computeBiasOnce_...) # 使用
  ```
- 未找到 `computeBiasOnce_ = false` 初始化语句

**证据 3：函数调用链风险（+25%，存疑）**
- 需查看 Init 函数确认初始化位置
- 可能存在但未在 diff 中展示

### 自信值计算
40% + 30% + 25%（存疑） = 95% > 60%

### 最终判定
⚠️ FAIL（需确认初始化位置）

### 建议操作
请使用 grep 搜索 computeBiasOnce_ 初始化位置，确认是否在 Init 函数中初始化为 false。
```

**重新询问用户**：
```
是否提交此检视意见？
选项：
1. 提交此检视意见
2. 跳过此检视意见
...
```

**用户选择**：`提交此检视意见`

**系统反馈**：
```
✅ 已提交检视意见 #3（评论ID：170668806）
```

#### 检视意见 #7 确认（低风险）

**系统展示**：
```
检视意见 #7 / 7

🟢 低风险 - 参数命名建议优化
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
文件：conv3d_bp_intf_base.h
行号：176

问题说明：
参数名 fullLoadBiasFlag_ 和 freeBiasFlag_ 使用了尾随下划线 _，
这通常用于成员变量而非参数。

建议修复：
bool fullLoadBiasFlag=false, bool freeBiasFlag=false
// 或使用更清晰的命名
bool enableFullLoadBias=false, bool enableFreeBias=false
```

**用户选择**：`跳过此检视意见`

**系统反馈**：
```
⏭️ 已跳过检视意见 #7（低风险建议，不强制要求）
```

### 步骤 7：生成检视报告

**系统输出**：
```
## 检视完成报告

### 统计信息
- 总检视意见数：7 条
- 已提交：6 条
- 已跳过：1 条
- 用户自定义：0 条

### 已提交的检视意见列表
| # | 问题类型 | 文件位置 | 行号 | 评论ID | 状态 |
|---|---------|---------|------|--------|------|
| 1 | 🔴 API 兼容性破坏 | conv3d_bp_intf_base.h | 49 | 170668752 | ✅ 已提交 |
| 2 | 🔴 架构条件编译移除 | conv3d_bp_intf_base.h | 82 | 170668774 | ✅ 已提交 |
| 3 | 🔴 状态变量初始化缺失 | conv_bp_sub_func.h | 59 | 170668806 | ✅ 已提交 |
| 4 | 🔴 DAV3510 bias dtype 强制转换 | aclnn_convolution.cpp | 2442 | 170668858 | ✅ 已提交 |
| 5 | 🔴 移除 bias add 代码逻辑 | aclnn_convolution.cpp | 4940 | 170668926 | ✅ 已提交 |
| 6 | 🟡 魔法数字违反编码规范 | conv_bp_sub_func.h | 396 | 170668999 | ✅ 已提交 |
| 7 | 🟢 参数命名建议优化 | conv3d_bp_intf_base.h | 176 | - | ⏭️ 已跳过 |

### 检视意见详情
查看所有检视意见：https://gitcode.com/cann/ops-nn/merge_requests/4408

### PR 链接
https://gitcode.com/cann/ops-nn/merge_requests/4408

### 下一步建议
等待 PR 作者回复处理方案，重点关注：
1. API 兼容性方案（问题 #1）
2. 架构保护恢复或说明（问题 #2）
3. computeBiasOnce_ 初始化位置确认（问题 #3）
4. bias dtype 强制转换的硬件限制说明（问题 #4）
5. bias add 替代方案的数值一致性验证（问题 #5）
```

## 常见问题

### Q1: 用户选择"修改检视内容"后如何处理？

**流程**：
```python
# 1. 询问用户输入自定义内容
custom_body = input("请输入自定义检视意见内容（Markdown 格式）：")

# 2. 提交自定义内容
submit_review(owner, repo, number, item, headers, custom_body=custom_body)

# 3. 记录为"用户自定义"
log_customization(item, custom_body)
```

### Q2: 用户选择"暂停检视流程"后如何恢复？

**保存进度**：
```python
# 1. 保存已确认的检视意见 ID
progress = {
    "submitted_ids": submitted_ids,
    "skipped_indices": skipped_indices,
    "current_index": current_index,
    "total_count": len(review_items)
}

# 2. 保存到临时文件
save_progress_to_file(progress, f"pr_{number}_review_progress.json")
```

**恢复流程**：
```
用户：继续检视 PR #4408

系统：检测到上次检视进度（已完成 5/7）
是否从上次中断位置继续？
1. 继续上次检视（从 #6 开始）
2. 重新开始检视
```

### Q3: 如何处理大量检视意见（超过 20 条）？

**分批确认策略**：
```python
# 1. 先展示统计信息
print(f"检测到 {len(review_items)} 条检视意见")
print(f"高风险：{high_count} 条")
print(f"中风险：{medium_count} 条")
print(f"低风险：{low_count} 条")

# 2. 询问用户是否分批处理
choice = ask_question(
    "检视意见数量较多，建议分批处理。请选择处理方式：",
    options=[
        "优先处理高风险问题（推荐）",
        "逐个处理所有检视意见",
        "仅查看检视报告（不提交）",
        "暂停检视"
    ]
)

# 3. 根据选择执行
if choice == "优先处理高风险问题":
    review_items = filter_by_severity(review_items, "high")
elif choice == "逐个处理所有检视意见":
    # 正常流程
elif choice == "仅查看检视报告":
    display_full_report(review_items)
    return  # 不提交任何检视意见
```

### Q4: 如何避免重复检视同一 PR？

**检查现有检视意见**：
```python
# 1. 获取 PR 当前所有评论
existing_comments = get_pr_comments(owner, repo, number, headers)

# 2. 检查是否已有检视意见
user_comments = filter_by_user(existing_comments, current_user)

# 3. 提示用户
if len(user_comments) > 0:
    print(f"检测到已有 {len(user_comments)} 条检视意见")
    print(f"最近检视时间：{user_comments[0]['created_at']}")
    
    choice = ask_question(
        "是否继续新增检视意见？",
        options=[
            "继续检视（新增检视意见）",
            "查看已有检视意见",
            "停止检视"
        ]
    )
    
    if choice == "查看已有检视意见":
        display_existing_reviews(user_comments)
        return
```

