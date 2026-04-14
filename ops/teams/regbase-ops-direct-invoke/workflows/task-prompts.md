# Task Prompts

## Step 2：设计

- 先读 `references/knowledge/`
- 若任务带参考算子，再读 `references/reference-ops/`
- 输出中必须记录平台、kernel_mode、融合边界

## Step 3：开发

- 保持 regbase-first
- 若是融合任务，先确认哪些部分复用、哪些部分重写
- 输出仍落在 `ops/{operator_name}/`

## Step 4：审查

- 基础审查读 `review-checklist.md`
- 融合任务额外读 `fusion-review-checklist.md`
