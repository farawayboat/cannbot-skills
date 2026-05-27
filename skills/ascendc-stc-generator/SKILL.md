---
name: ascendc-stc-generator
description: Ascend C 算子 STC（System Test Case）Python 字典用例生成技能。基于算子参数规格和场景覆盖要求，生成符合项目规范的 Python 字典格式 STC 测试用例。**触发关键词**：STC用例、系统测试用例、端到端测试、test_case生成、场景覆盖、FIA用例、FlashAttention用例、decode用例、GQA用例、MQA用例、Paged Attention用例、TND用例、CAUSAL mask用例。当用户要求为算子生成 STC 测试用例、补充特定场景的测试用例、设计端到端精度验证用例时使用此技能。与 ascendc-stc-design（YAML/CSV 格式的 L0/L1 测试设计）不同，本技能专注于 Python 字典格式的 STC 用例生成。
---

# Ascend C 算子 STC 用例生成

本技能提供 Ascend C 算子 STC（System Test Case）Python 字典格式用例的完整生成工作流程。

## 核心约定

STC 用例是对算子在实际推理/训练场景下的**端到端精度验证**，采用 **Python 字典**格式定义，所有参数值必须包裹在列表 `[value]` 中，以便测试框架通过 `itertools.product` 进行笛卡尔展开。

## 工作流程

### 第一步：收集算子信息

在生成用例前，必须明确以下信息：

| 信息项 | 说明 | 来源 |
|--------|------|------|
| 算子接口名 | 如 `aclnnFusedInferAttentionScoreV5` | 用户指定或查找算子目录下 `.md` 文件 |
| 参数规格 | 各参数的取值范围、类型、必选/可选 | 查找算子目录下接口文档或 `op_host` 代码 |
| 参数联动规则 | 互斥、必选组合等约束 | 查找接口文档或分析代码逻辑 |
| 已有用例文件 | 项目中已有的 test_case 文件 | 搜索 `tests/pytests/test_case*.py` |
| 命名规则 | 用例 key 的命名模板 | 查看已有用例或参考 [命名规则参考](references/naming-rules.md) |

**信息收集操作**：
1. 搜索算子目录下 `tests/pytests/test_case*.py` 文件，了解已有用例格式和参数字段
2. 读取已有用例文件中的一个用例作为模板，严格遵循其字段顺序和格式
3. 查找算子接口文档（`op_host` 目录下 `.md` 文件），确认参数规格

### 第二步：参数规格确认

根据收集的信息，确认以下参数规格：

**必须确认的规格维度**：

| 维度 | 说明 |
|------|------|
| layout | 支持的 tensor 格式（BNSD/BSND/TND/PA_* 等） |
| dtype | 支持的数据类型（fp16/bf16/float32 等） |
| shape | 各维度的取值范围和典型值 |
| mask | mask_mode 的取值范围及适用场景 |
| 特殊参数 | cu_seqlens/block_table/seqused 等条件参数 |

**参数联动规则**（必须严格遵守）：

| 规则 | 说明 | 违反后果 |
|------|------|----------|
| TND → 必须有 cu_seqlens | layout_q=TND 时，B/S1/S2 从 cu_seqlens 推导，不应手动指定 B | 运行时报错 |
| PA → 必须有 block_size/seqused_kv | layout_kv=PA_* 时需补充 PA 必选参数 | 运行时报错 |
| GQA → N1 % N2 == 0 | 每个 KV head 服务 N1/N2 个 Q head | 数学错误 |
| cu_seqlens 长度 = B+1 | 累积序列长度数组长度必须等于 batch_size+1 | 运行时报错 |
| seqused 长度 = B | 实际序列长度数组长度必须等于 batch_size | 运行时报错 |
| mask_mode=0(BAND) → 需要 winLeft/winRight | BAND 模式需窗口参数 | 语义缺失 |

详细规格参考：[fia-parameters.md](references/fia-parameters.md)

### 第三步：场景覆盖设计

根据用户需求和算子特性，设计需要覆盖的场景类别。常见场景：

| 场景 | 关键参数特征 | 适用算子 |
|------|-------------|---------|
| MHA 基础 | N1=N2, BNSD/BSND layout | FIA/FlashAttention |
| GQA | N1>N2, N1%N2==0 | FIA/FlashAttention |
| MQA | N2=1 | FIA/FlashAttention |
| Decode | S1=1, S2 较大(1024~4096) | FIA/FlashAttention |
| Prefill | S1=S2 或 S1 较大 | FIA/FlashAttention |
| TND 变长 | cu_seqlens, layout=TND | FIA/FlashAttention |
| PA Paged Attention | PA_BBND/PA_BNBD + seqused_kv | FIA/FlashAttention |
| CAUSAL mask | mask_mode=3 | FIA/FlashAttention |
| layout 转换 | layout_q ≠ layout_out | FIA/FlashAttention |
| dtype 混合 | fp16 和 bf16 交叉覆盖 | 通用 |

**场景覆盖原则**：
- 每个场景类别至少 2 个用例
- 小 shape（B=1~4）+ 大 shape（B=16~64）均需覆盖
- 优先覆盖高频场景（decode + CAUSAL 在推理中最常见）
- 组合展开控制展开数在 8~16 以内

### 第四步：用例生成

根据以上信息，生成 Python 字典格式的 STC 用例。

**格式规范**（最重要的规则，必须严格遵守）：

1. **所有参数值必须用列表包裹**：`'B': [8]`，`'Dtype': ['fp16']`
2. **列表类参数用双层列表包裹**：`'seqused_kv': [[1357,1085,35]]`，`'cu_seqlens_q': [[0,128,256]]`
3. **mask_mode 使用整数值**：`'mask_mode': [3]`，不用字符串 `"CAUSAL"`
4. **Dtype 使用字符串**：`'Dtype': ['fp16']`，不用 `torch.float16`
5. **文件末尾添加赋值行**：`TestCases = TestCasesFIA`（或对应的变量名）
6. **用例之间不要有空行间隔**
7. **不要生成注释**（除非是参数说明块）

**格式错误对照表**：

| 错误写法 | 正确写法 |
|---------|---------|
| `'B': 8` | `'B': [8]` |
| `'Dtype': 'fp16'` | `'Dtype': ['fp16']` |
| `'seqused_kv': [128,128]` | `'seqused_kv': [[128,128]]` |
| `'mask_mode': "CAUSAL"` | `'mask_mode': [3]` |

**用例模板**（基于已有文件格式）：

```python
{
    'aclnnFusedInferAttentionScoreV5_FIA_{B}_{N1}_{N2}_{S1}_{S2}_case{编号}': {
        'layout_q': ['BNSD'],
        'layout_kv': ['BNSD'],
        'layout_out': ['BNSD'],
        'Dtype': ['fp16'],
        'q_range': [(-5.0, 5.0)],
        'k_range': [(-5.0, 5.0)],
        'v_range': [(-5.0, 5.0)],
        'mask_mode': [3],
        'winLeft': ['-1.0'],
        'winRight': ['-1.0'],
        'B': [8],
        'N1': [32],
        'S1': [1],
        'D': [64],
        'N2': [4],
        'S2': [1024],
    },
}
```

**命名规则参考**：详见 [naming-rules.md](references/naming-rules.md)

### 第五步：格式验证

生成用例后，使用验证脚本检查格式合规性：

```bash
python scripts/validate_stc_cases.py <生成的用例文件路径>
```

**验证脚本检查项**：
1. 所有参数值是否用列表包裹
2. 列表类参数是否用双层列表包裹
3. GQA 场景 N1%N2 是否整除
4. TND 场景是否缺少 cu_seqlens
5. PA 场景是否缺少 block_size/seqused_kv
6. cu_seqlens 长度是否等于 B+1
7. seqused 长度是否等于 B
8. mask_mode 值是否在有效范围内
9. Dtype 值是否为字符串格式

**手动检查清单**（脚本未覆盖的）：
- shape 合理性：总元素量是否过大（prefill < 50M, decode < 100K/batch）
- GQA 比值是否为常见值（2:1, 4:1, 8:1, 16:1）
- D 是否为标准值（64, 96, 128, 256）

### 第六步：输出交付

**输出文件放置**：

将生成的用例文件放置在算子的 `tests/pytests/` 目录下：

| 文件类型 | 建议命名 | 说明 |
|---------|---------|------|
| 全量 STC 用例 | `test_case_{算子名}_STC.py` | 包含所有场景的完整用例集 |
| 特定场景补充 | `test_case_{算子名}_STC_{场景描述}.py` | 特定场景的增量补充 |

**增量追加原则**：
- 优先采用增量追加方式，将生成的用例合并到现有文件中
- 避免全量替换已有经过验证的用例
- 新文件的变量名需与已有文件保持一致（如 `TestCasesFIA`）

**注册到测试框架**：
新增文件后需将模块名加入测试框架的 `_DEFAULT_CASE_FILES` 列表。检查 `test_flash_attn.py` 或类似入口文件。

### 第七步：运行验证

生成用例后，建议运行验证：

```bash
# 验证用例格式可被正确加载
python -c "from test_case_fia_STC import TestCases; print(f'Loaded {len(TestCases)} cases')"

# 在 GPU/CPU 模式下运行验证
python test_flash_attn.py --case fia --use_gpu
```

## 特殊场景生成指南

### TND 变长场景

TND 场景需要生成 cu_seqlens 数组。推荐流程：

1. 指定 B 和各 seqlen 范围
2. 生成随机序列长度后计算累积和
3. 验证 cu_seqlens 长度 = B+1

**辅助生成**（在用例中直接使用）：

```python
import random, numpy as np

def generate_cu_seqlens(B, s_min, s_max):
    seqlens = [random.randint(s_min, s_max) for _ in range(B)]
    cu_seqlens = [0] + list(np.cumsum(seqlens))
    return seqlens, cu_seqlens
```

### PA Paged Attention 场景

PA 场景需要关联 block_table 和 seqused_kv：

1. 确定 B、N2、S2、block_size
2. 生成 seqused_kv（每个 batch 的实际 KV 长度）
3. 计算每个 batch 的 block 数量：`num_blocks = ceil(seqused_kv / block_size)`
4. block_table_shape：`[B, max(num_blocks)]`

```python
import math, random

def generate_pa_params(B, block_size, s2_min, s2_max):
    seqused_kv = [random.randint(s2_min, s2_max) for _ in range(B)]
    num_blocks_per_batch = [math.ceil(s / block_size) for s in seqused_kv]
    block_num = sum(num_blocks_per_batch)
    max_blocks = max(num_blocks_per_batch)
    block_table_shape = [B, max_blocks]
    return seqused_kv, block_num, block_table_shape
```

## 组合展开技巧

利用列表包裹的笛卡尔展开机制，可以用少量用例覆盖大量组合：

```python
# 单值：1种配置
'B': [4], 'Dtype': ['fp16'], 'mask_mode': [0]

# 多值：3×2×2 = 12种配置
'B': [1, 4, 16], 'Dtype': ['fp16', 'bf16'], 'mask_mode': [0, 3]
```

**展开控制**：一个用例的展开组合数控制在 8~16 以内，高优先级参数（dtype、mask_mode）放多值。

## 参考文件

- **[fia-parameters.md](references/fia-parameters.md)** — FIA 算子完整参数规格速查
- **[naming-rules.md](references/naming-rules.md)** — 用例命名规则参考
- **[model-configs.md](references/model-configs.md)** — 主流大模型 Attention 配置参考
- **[stc-generation-guide.md](references/stc-generation-guide.md)** — 完整的 STC 生成指南（含提示词模板）

## 自动化工具

- **[validate_stc_cases.py](scripts/validate_stc_cases.py)** — STC 用例格式验证脚本