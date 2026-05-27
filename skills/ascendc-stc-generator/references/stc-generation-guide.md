# STC 用例生成完整指南

本文档基于 `wiki_ai_stc_generation.md` 整理，提供完整的 STC 用例生成方法论。

## 目录

1. [提示词编写](#提示词编写)
2. [注意事项](#注意事项)
3. [调整与修正](#调整与修正)
4. [与测试框架对接](#与测试框架对接)
5. [常见问题与对策](#常见问题与对策)
6. [最佳实践](#最佳实践)

---

## 提示词编写

### 提示词结构模板

一份高效的 STC 生成提示词应包含以下五部分：

| 部分 | 内容 | 必要性 |
|------|------|--------|
| **① 算子描述** | 算子名称、功能、aclnn 接口名 | 必需 |
| **② 参数规格** | 各参数的取值范围、类型约束、互斥规则 | 必需 |
| **③ 用例命名规则** | 用例 key 的命名模板 | 必需 |
| **④ 场景覆盖要求** | 需覆盖的场景类别列表 | 必需 |
| **⑤ 输出格式约束** | Python 字典格式、列表包裹规则 | 必需 |

### 完整提示词示例（Flash Attention FIA）

```
请为 FlashAttention 算子的 FIA（FusedInferAttentionScore）场景生成 STC 测试用例。

## 算子信息
- 算子接口：aclnnFusedInferAttentionScoreV5
- 功能：支持 MHA/GQA/MQA 的 Flash Attention 计算，含变长序列（TND）和 Paged Attention（PA）

## 参数规格
| 参数     | 类型         | 取值范围/说明                                              | 必选 |
|----------|-------------|-----------------------------------------------------------|------|
| layout_q | str         | BNSD, BSND, TND                                           | 是   |
| layout_kv| str         | BNSD, BSND, TND, PA_BBND, PA_BNBD                        | 否，默认=layout_q |
| layout_out| str        | BNSD, BSND, TND                                           | 否，默认=layout_q |
| Dtype    | str         | fp16, bf16                                                | 是   |
| B        | int         | 1~64，PA/TND 场景可更大                                    | 是（TND下可选）|
| N1       | int         | 1~128（GQA时 N1 > N2）                                    | 是   |
| N2       | int         | 1~128，N2 <= N1（MHA: N2=N1, GQA: N2<N1, MQA: N2=1）    | 否，默认=N1 |
| S1       | int         | 1~4096（decode场景 S1=1）                                 | 是（TND下可选）|
| S2       | int         | 1~4096                                                   | 否，默认=S1 |
| D        | int         | 64, 128, 256                                              | 是   |
| DV       | int         | 与D相同或不同                                             | 否，默认=D |
| mask_mode| int         | 0(BAND), 1(NO_MASK), 2(CAUSAL), 3(RIGHT_DOWN_CAUSAL), 4(BAND_CAUSAL), 5(PREFIX) | 否，默认=0 |
| q_range  | (float,float)| (-5,5) 或 (-10,10)                                       | 否，默认固定值10 |
| k_range  | (float,float)| 同 q_range                                                | 否   |
| v_range  | (float,float)| 同 q_range                                                | 否   |

### 参数互斥与联动规则
1. layout_q=TND 时：B/S1/S2 省略，必须提供 cu_seqlens_q / cu_seqlens_kv
2. layout_kv=PA_BBND 或 PA_BNBD 时：必须提供 block_size、seqused_kv、block_table_shape
3. GQA 场景：N1 必须能被 N2 整除（每个 KV head 对应 N1/N2 个 Q head）
4. Decode 场景：S1=1，S2 较大（如 1024~4096）
5. mask_mode=0(BAND) 时需配合 winLeft/winRight；mask_mode=3(CAUSAL) 不需要

## 用例命名规则
命名模板：`aclnnFusedInferAttentionScoreV5_FIA_{B}_{N1}_{N2}_{S1}_{S2}_case{编号}`
- 编号从 1 开始递增
- TND 场景命名：`aclnnFusedInferAttentionScoreV5_FIA_TND_{N1}_{N2}_case{编号}`
- PA 场景命名：`aclnnFusedInferAttentionScoreV5_FIA_PA_{B}_{N1}_{N2}_{S1}_{S2}_case{编号}`

## 场景覆盖要求
请覆盖以下场景类别，每个类别至少生成 2 个用例：
1. MHA 基础场景（N1=N2，BNSD/BSND layout）
2. GQA 场景（N1 > N2，如 N1=64 N2=4）
3. MQA 场景（N2=1）
4. Decode 场景（S1=1, S2 大）
5. TND 变长场景（cu_seqlens）
6. PA Paged Attention 场景（PA_BBND/PA_BNBD + seqused_kv）
7. CAUSAL mask 场景（mask_mode=3）
8. fp16 + bf16 交叉覆盖
9. 小 shape（B=1~4）+ 大 shape（B=16~64）
10. layout 转换场景（layout_q ≠ layout_out）

## 输出格式要求
- Python 字典格式，变量名为 TestCasesFIA
- **所有参数值必须用列表包裹**：如 `'B': [8]`，`'Dtype': ['fp16']`
- 列表类参数用双列表包裹：如 `'seqused_kv': [[1357,1085,35,1091]]`，`'cu_seqlens_q': [[0,128,256,512]]`
- 文件末尾添加 `TestCases = TestCasesFIA`
- 用例之间不要有空行间隔
- 不要生成注释（除非是参数说明块）
```

### 精简版提示词（快速生成少量用例）

```
请为 FlashAttention FIA 算子补充 5 个 GQA decode 场景的 STC 用例。

参数约束：S1=1, N2 < N1 且 N1%N2==0, S2=1024~4096, mask_mode=3, Dtype 混合 fp16/bf16。

输出格式：Python 字典，所有值用列表包裹。命名规则：aclnnFusedInferAttentionScoreV5_FIA_{B}_{N1}_{N2}_{S1}_{S2}_case{N}

参考已有用例格式：
（粘贴 test_case_fia_STC.py 中一个已有用例作为模板）
```

**关键技巧：粘贴一个已有用例作为模板**，让 AI 严格遵循现有格式，避免风格偏差。

### 进阶：指定模型配置生成

```
请根据以下大模型配置生成 FlashAttention FIA STC 用例，每个模型至少 3 个用例（prefill + decode + varlen）：

| 模型      | N1  | N2  | D   | Dtype | S2_max | mask_mode |
|-----------|-----|-----|-----|-------|--------|-----------|
| LLaMA-7B  | 32  | 32  | 128 | fp16  | 2048   | 3(CAUSAL) |
| LLaMA-70B | 64  | 8   | 128 | bf16  | 4096   | 3(CAUSAL) |
| GPT-3 175B| 96  | 96  | 128 | fp16  | 2048   | 0(BAND)   |

输出格式要求同前（Python 字典，列表包裹值）。
```

---

## 注意事项

### 格式合规性（最常见错误）

| 错误 | 正确 | 说明 |
|------|------|------|
| `'B': 8` | `'B': [8]` | 所有值必须列表包裹 |
| `'Dtype': 'fp16'` | `'Dtype': ['fp16']` | 字符串也需要列表 |
| `'seqused_kv': [128,128]` | `'seqused_kv': [[128,128]]` | 列表类参数双层包裹 |
| `'cu_seqlens_q': [0,128,256]` | `'cu_seqlens_q': [[0,128,256]]` | 累积序列长度双层包裹 |
| `'mask_mode': "CAUSAL"` | `'mask_mode': [3]` | mask_mode 使用整数值 |

### 参数联动与互斥

| 规则 | 说明 | 常见错误 |
|------|------|---------|
| TND → 必须有 cu_seqlens | layout_q=TND 时，B/S1/S2 从 cu_seqlens 推导，不应手动指定 | 同时给出 B=4 和 cu_seqlens，导致冲突 |
| PA → 必须有 block_size/seqused_kv | layout_kv=PA_* 时，block_size 和 seqused_kv 是必选参数 | 遗漏 seqused_kv |
| GQA → N1 % N2 == 0 | 每个 KV head 服务 N1/N2 个 Q head | 给出 N1=32 N2=7（不整除） |
| cu_seqlens 长度 = B+1 | 累积序列长度数组长度必须等于 batch_size+1 | 给出长度不匹配的 cu_seqlens |
| seqused 长度 = B | 实际序列长度数组长度必须等于 batch_size | 同上 |
| block_table_shape → block_num 计算 | block_num = ceil(max(seqused_kv)/block_size) | 给出不一致的值 |

### shape 合理性检查

| 检查项 | 规则 | 不合理的例子 |
|--------|------|-------------|
| B × N1 × S1 × D 总元素量 | Prefill: 建议 < 50M；Decode(S1=1): < 100K/batch | B=64, N1=128, S1=4096, D=256 → 839M |
| S2 与 block_size 关系 | PA 场景下 S2 = block_table_shape[1] | S2=4096 但 block_table_shape=[16,1536] |
| N2 与 N1 比值 | GQA 比值通常为 2:1, 4:1, 8:1, 16:1 | N1=128, N2=3 → 比值异常 |
| D 取值 | 实际模型中 D 通常为 64, 96, 128, 256 | D=200 → 非标准 |

---

## 调整与修正

### 格式修正流程

```
1. 列表包裹检查 → 所有值是否被 [] 包裹
2. 双层列表检查 → seqused/cu_seqlens/block_table 等是否被 [[]] 包裹
3. 参数联动检查 → TND 是否有 cu_seqlens，PA 是否有 block_size/seqused_kv
4. shape 合理性检查 → 总元素量是否过大，GQA 比值是否整除
5. 命名规则检查 → key 是否符合命名模板
```

### 微调单个用例

| 微调项 | 方法 | 示例 |
|--------|------|------|
| 调整 shape | 直接修改数值 | `'B': [8]` → `'B': [16]` |
| 切换 dtype | 修改 Dtype 字段 | `'Dtype': ['fp16']` → `'Dtype': ['bf16']` |
| 切换 layout | 修改 layout_q/kv/out | `'layout_q': ['BNSD']` → `'layout_q': ['BSND']` |
| 调整 mask | 修改 mask_mode | `'mask_mode': [0]` → `'mask_mode': [3]` |
| 组合展开 | 单值→多值 | `'B': [8]` → `'B': [1, 4, 8, 16]` |
| 添加 PA 参数 | 补充 block_size/seqused_kv/block_table_shape | 手动添加 PA 相关字段 |
| 调整值域 | 修改 q_range/k_range/v_range | `'q_range': [(-5,5)]` → `'q_range': [(-10,10)]` |

### 组合展开技巧

```python
# 原始：1个用例覆盖1种配置
'B': [4], 'Dtype': ['fp16'], 'mask_mode': [0]

# 优化：1个用例覆盖 3×2×2 = 12 种配置
'B': [1, 4, 16], 'Dtype': ['fp16', 'bf16'], 'mask_mode': [0, 3]
```

建议：高优先级参数（dtype、mask_mode）放多值，低优先级参数保持单值，展开组合控制在 8~16 以内。

---

## 与测试框架对接

### 文件放置

STC 用例文件应放置在算子的 `tests/pytests/` 目录下。

### 注册到测试框架

新增文件后需将模块名加入测试框架的 `_DEFAULT_CASE_FILES` 列表。

### 运行验证

```bash
# 运行单个用例
python test_flash_attn.py --case fia --case_id aclnnFusedInferAttentionScoreV5_FIA_15_36_4_630_3072_case3

# 运行全部 FIA STC 用例
python test_flash_attn.py --case fia

# GPU 模式验证（无需 NPU 环境）
python test_flash_attn.py --case fia --use_gpu
```

---

## 常见问题与对策

| 问题 | 原因 | 对策 |
|------|------|------|
| 参数值未用列表包裹 | AI 忽略了格式要求 | 在提示词中反复强调；使用验证脚本 |
| cu_seqlens 长度不匹配 | AI 不理解 B+1 规则 | 在提示词中明确说明"长度=B+1" |
| GQA N1/N2 不整除 | AI 未考虑整除约束 | 在提示词中加入"N1 必须能被 N2 整除"的硬约束 |
| PA 参数遗漏 | AI 不了解 PA 场景的必选参数 | 在提示词中列出 PA 的完整必选参数清单 |
| shape 过大导致 OOM | AI 未考虑实际硬件限制 | 在提示词中限定总元素量上限 |
| 命名不符合规则 | AI 不知道项目命名模板 | 在提示词中给出命名模板和示例 |
| 生成了 YAML/JSON 格式 | AI 默认使用常见配置格式 | 强调"输出必须是 Python 字典格式" |
| 混用 torch.float16 和 'fp16' | 不同文件使用不同 dtype 表示 | STC 文件统一使用字符串 'fp16'/'bf16' |

---

## 最佳实践

### 提示词编写原则

1. 提供参数规格表：明确取值范围、类型、必选/可选
2. 给出命名模板：避免 AI 自创命名规则
3. 粘贴已有用例：让 AI 严格模仿现有格式
4. 反复强调列表包裹：这是最易犯的错误
5. 限定场景覆盖范围：不要让 AI 自行决定场景

### 生成后必做检查

1. 格式合规性：列表包裹、双层列表、dtype 字符串
2. 参数联动性：TND/PA 场景的必选参数
3. shape 合理性：总元素量、GQA 整除
4. 运行验证：至少在 CPU/GPU 模式下跑一次

### 渐进式生成

不要一次性生成大量用例，推荐流程：

```
1. 先生成 5~10 个基础场景用例 → 验证格式和运行
2. 修正格式问题 → 确认 AI 理解了规范
3. 分批生成特殊场景用例（TND/PA/GQA decode）
4. 逐批验证运行
5. 合并到最终文件
```

### 增量追加 vs 全量替换

推荐**增量追加**，避免覆盖已有经过验证的用例。