# FIA (FusedInferAttentionScore) 算子参数规格速查

## 参数完整列表

| 参数 | 必选 | 默认值 | 取值范围 | 列表包裹 |
|------|------|--------|---------|---------|
| B | 是(TND除外) | - | 1~64+ | `[int]` |
| N1 | 是 | - | 1~128+ | `[int]` |
| N2 | 否 | N1 | 1~N1 | `[int]` |
| S1 | 是(TND除外) | - | 1~4096+ | `[int]` |
| S2 | 否 | S1 | 1~4096+ | `[int]` |
| D | 是 | - | 64/96/128/256 | `[int]` |
| DV | 否 | D | 同 D | `[int]` |
| layout_q | 是 | - | BNSD/BSND/TND | `[str]` |
| layout_kv | 否 | layout_q | BNSD/BSND/TND/PA_BBND/PA_BNBD | `[str]` |
| layout_out | 否 | layout_q | BNSD/BSND/TND | `[str]` |
| Dtype | 是 | - | fp16/bf16 | `[str]` |
| mask_mode | 否 | 0 | 0~8 | `[int]` |
| q_range | 否 | 固定值10 | (float, float) | `[(float,float)]` |
| k_range | 否 | 同q_range | (float, float) | `[(float,float)]` |
| v_range | 否 | 同q_range | (float, float) | `[(float,float)]` |
| cu_seqlens_q | TND必选 | - | list[int]，长度=B+1 | `[[int,...]]` |
| cu_seqlens_kv | TND必选 | - | list[int]，长度=B+1 | `[[int,...]]` |
| seqused_q | 否 | - | list[int]，长度=B | `[[int,...]]` |
| seqused_kv | PA必选 | - | list[int]，长度=B | `[[int,...]]` |
| block_size | PA必选 | - | 128/256 | `[int]` |
| block_table_shape | PA必选 | - | [B, max_blocks] | `[[int,int]]` |
| block_num | PA可选 | 计算得出 | ceil(max(seqused_kv)/block_size) | `[int]` |
| winLeft | 否 | '-1.0' | str 或 float | `[str]` |
| winRight | 否 | '-1.0' | str 或 float | `[str]` |
| scale | 否 | 1/sqrt(D) | float | `[float]` |
| keep_prob | 否 | 1 | 0~1 | `[float]` |
| pre_tokens | 否 | 2147483647 | int | `[int]` |
| next_tokens | 否 | 2147483647 | int | `[int]` |

## 参数联动规则详解

### layout 与参数联动

| layout_q | layout_kv | 必须参数 | 不可出现参数 |
|----------|-----------|----------|-------------|
| BNSD/BSND | BNSD/BSND | B, N1, S1, D | - |
| TND | TND | cu_seqlens_q, cu_seqlens_kv, N1, D | B, S1, S2 |
| BNSD/BSND | PA_BBND | B, N1, S1, D, block_size, seqused_kv, block_table_shape | S2 |
| BNSD/BSND | PA_BNBD | B, N1, S1, D, block_size, seqused_kv, block_table_shape | S2 |

### N1/N2 关系

| 模式 | N1/N2 关系 | 说明 |
|------|-----------|------|
| MHA | N1 = N2 | 每个 Q head 对应一个 KV head |
| GQA | N1 > N2, N1%N2==0 | 每 N1/N2 个 Q head 共享一个 KV head |
| MQA | N2 = 1 | 所有 Q head 共享一个 KV head |

### mask_mode 速查

| 值 | 名称 | 需要额外参数 | 适用场景 |
|----|------|-------------|---------|
| 0 | BAND | winLeft/winRight, pre_tokens/next_tokens | 带状窗口 |
| 1 | NO_MASK | 无 | 全 attention |
| 2 | CAUSAL | 无 | 上三角因果 |
| 3 | RIGHT_DOWN_CAUSAL | 无 | 右下因果（推理 decode 常见） |
| 4 | BAND_CAUSAL | winLeft/winRight | 混合 |
| 5 | PREFIX | prefix | 系统前缀 |
| 6 | DILATED | 无 | 膨胀 |
| 7/8 | BAND_KV_SPLIT | winLeft/winRight | KV 分段 |

## shape 合理性检查规则

| 检查项 | 规则 | 不合理示例 |
|--------|------|-----------|
| 总元素量 | Prefill: < 50M; Decode(S1=1): < 100K/batch | B=64, N1=128, S1=4096, D=256 → 839M |
| GQA 比值 | 通常为 2:1, 4:1, 8:1, 16:1 | N1=128, N2=3 → 异常比值 |
| D 取值 | 64, 96, 128, 256 | D=200 → 非标准 |
| S2 与 PA | S2 = block_table_shape[1] | S2=4096 但 block_table_shape=[16,1536] |

## 值域范围推荐

| 场景 | 推荐值域 | 说明 |
|------|---------|------|
| 通用测试 | (-5.0, 5.0) | 默认值域 |
| 大值域测试 | (-10.0, 10.0) | TND/PA 场景 |
| 正值域测试 | (0.0, 5.0) | v_range 模拟 softmax 后 value |
| 小值域测试 | (-1.0, 1.0) | 精度敏感场景 |