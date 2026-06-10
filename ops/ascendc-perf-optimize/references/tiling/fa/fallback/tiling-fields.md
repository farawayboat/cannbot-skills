# FA 族 — TilingData 字段语义

> FA 类算子 Tiling 各阶段涉及的字段分类、定义和推导出处。
>
> 字段名因具体算子（FIA / IFA / `flash_attention_score` 等）而异，下表给出**通用分类关键词**，执行者在目标算子源码中匹配等价字段。

---

## 1. Base Shape 字段

算子输入的基本形状参数，host 侧 tiling 推导的输入端。

| 关键词 | 含义 | 说明 |
|--------|------|------|
| `batchsize` / `bsize` | Batch 维度大小 | B |
| `seqsize` / `s1size` | Q 序列长度 | S_q |
| `s2size` | KV 序列长度 | S_kv |
| `qseqsize` | Q 序列长度（显式） | 同 `s1size` |
| `headsize` / `headdim` | Head 维度 | D |
| `kvheadnum` | KV head 数 | N_kv |
| `qheadnum` | Q head 数 | N_q |
| `n2size` | Head 数相关 | 视具体算子 |
| `gsize` | Group 数 | GQA 下 N_q / N_kv |
| `nnumofqinonegroup` | 单组 Q head 数 | 同 gsize |

---

## 2. Outer Split 字段（核间切分）

决定多核间任务分配的核心字段，是 split 档调优的主要目标。

| 关键词 | 含义 | 说明 |
|--------|------|------|
| `coresidxend` | 核索引结束数组 | 通用核间分配 |
| `bn2end` | Batch×N 维核分配结束点 | B×N 方向每核处理范围 |
| `gs1end` | Group×S1 维核分配结束点 | G×S_q 方向每核处理范围 |
| `s2end` | S2 维核分配结束点 | S_kv 方向每核处理范围（规约时） |
| `formercorenum` | 前段核数 | 负载不均时的核分配 |
| `usedcorenum` | 实际使用核数 | ≤ aic_num |
| `corebend` | Batch 维核结束点 | Batch 方向每核范围 |
| `cores1outerend` | S1 外层核结束点 | S_q 外层方向 |
| `cores2end` | S2 核结束点 | S_kv 方向 |

> **调优重点**：这些字段是核间分配算法的直接输出。重写核间分配算法（§2.1 算法重写）会改变这些数组的内容。

---

## 3. Inner Q Split 字段（单核 Q 方向分块）

决定单核内 Q 方向的分块大小，影响 L0A 占用和 block_sq。

| 关键词 | 含义 | 说明 |
|--------|------|------|
| `s1splitsize` | S1 方向切分块大小 | Q 方向基本块 |
| `mbasesize` | M 方向基本块大小 | block_sq 的主要决定因素 |
| `groupsplitsize` | Group 方向切分大小 | GQA 下 group 内 Q 切分 |
| `singleprocesssoutersize` | 单核 S_outer 处理大小 | Q 外层方向 |

---

## 4. Inner KV Split 字段（单核 KV 方向分块）

决定单核内 KV 方向的分块大小，影响 inner_loop 次数和 buffer 利用率。

| 关键词 | 含义 | 说明 |
|--------|------|------|
| `s2basesize` | S2 方向基本块大小 | block_skv 的主要决定因素 |
| `sinnersize` | S 内层块大小 | 单核 KV 方向基本块（不带 tail） |
| `singleprocesssinnersize` | 单核 S 内层处理大小 | 单核 KV 方向（不带 tail） |
| `sinnerlooptimes` | S 内层循环次数 | inner_loop = S_kv / block_skv |

> **调优重点**：`s2basesize` / `sinnersize` 是单核 KV 分块公式的直接输出。调整这些值会改变 inner_loop 次数，影响 buffer 复用效率和 scalar 开销。

---

## 5. Reduction 字段（跨核规约）

控制 KV 维度跨核规约（FlashDecode / SplitKV）的启用与参数。

| 关键词 | 含义 | 说明 |
|--------|------|------|
| `splitkv` | KV 切分标志 | 是否启用 KV 维度规约 |
| `numoffdhead` | FlashDecode head 数 | 规约时的 head 切分数 |
| `gs1basesizeoffd` | FlashDecode 的 S1 基本块 | 规约场景下 Q 方向块大小 |
| `fdaccumoutsize` | FlashDecode 累积输出大小 | 规约中间结果 buffer |
| `accumoutsize` | 累积输出大小 | 规约中间结果 |
| `logsumexpsize` | LogSumExp 大小 | 在线 softmax 状态 buffer |
| `kvsplitpart` | KV 切分部分 | 规约时的 KV 分段信息 |

> **硬约束**：`reduction_enabled` 但 S_q ≠ 1 → 不可用；`reduction_head_num > max_core_array_len` → 不可用。

---

## 6. Workspace 字段

控制 mm1/mm2/规约累积所需的 workspace 分配。

| 关键词 | 含义 | 说明 |
|--------|------|------|
| `mmresubsize` | MM 结果 UB 大小 | mm 中间结果 buffer |
| `bmm2resubsize` | BMM2 结果 UB 大小 | 第二次矩阵乘结果 |
| `mm1ressize` | MM1 结果大小 | Q·Kᵀ 中间结果 |
| `mm2ressize` | MM2 结果大小 | softmax·V 中间结果 |
| `workspacesize` | 总 workspace 大小 | 所有 workspace 之和 |

---

## 7. Mask / Sparse 字段

控制 attention mask 和稀疏模式。

| 关键词 | 含义 | 说明 |
|--------|------|------|
| `attenmask` | Attention mask 配置 | mask 类型与参数 |
| `sparsemode` | 稀疏模式 | 稀疏 attention 策略 |
| `pretoken` | 前向 token 数 | causal mask 的前向范围 |
| `nexttoken` | 后向 token 数 | causal mask 的后向范围 |
| `slidingflag` | 滑动窗口标志 | 是否使用滑动窗口 attention |
| `windowsize` | 窗口大小 | 滑动窗口 attention 的窗口大小 |

---

## 8. Page-Attention 字段

控制 PagedAttention 的 block 管理。

| 关键词 | 含义 | 说明 |
|--------|------|------|
| `blocksize` | 页块大小 | PagedAttention 的 block 粒度 |
| `maxblocknumperbatch` | 每 batch 最大块数 | block_table 的列宽 |
| `totalblocknum` | 总块数 | K/V cache 的总块数 |
| `blocktable` | 块表 | batch → block 的映射表 |

---

## 9. PSE / RoPE 字段

控制位置编码相关参数。

| 关键词 | 含义 | 说明 |
|--------|------|------|
| `pseshift` | PSE 偏移 | 位置编码偏移量 |
| `rope` | RoPE 参数 | 旋转位置编码配置 |
| `position` | 位置信息 | token 位置数组 |

---

## 10. Post-Quant / Output 字段

控制输出量化与格式。

| 关键词 | 含义 | 说明 |
|--------|------|------|
| `outputlayout` | 输出布局 | 输出 tensor 的 layout |
| `isperchnout` | 是否按通道输出 | per-channel 输出标志 |
| `isoutquanttypebf16` | 输出是否 BF16 | 输出量化类型 |
| `needinit` | 是否需要初始化 | workspace 初始化标志 |

---

## 11. 字段分类不匹配处理

不匹配以上任何类别的字段归为 **"uncategorized"**。执行者应记录这些字段并在 Step F（kernel 验证）中验证其消费方式。

---

## 12. Buffer 约束模型

FA 类算子的 buffer 规划受以下约束：

```
L0A:  Q_tile 常驻（不流式更新）
      size = block_sq × D × sizeof(dtype_q)
      约束: ≤ L0A_SIZE (64KB)

L0B:  K_tile / V_tile 流式（每 inner_loop 换一片）
      size = block_skv × D × sizeof(dtype_kv)
      约束: ≤ L0B_SIZE (64KB)；有 stepK 时可分批

L0C:  累加器（MM1 输出 + MM2 输出）
      size = block_sq × block_skv × sizeof(float32)
      约束: ≤ L0C_SIZE (128KB)

UB:   workspace + scale + mask 等
      约束: ≤ UB_SIZE (192KB)

L1:   更大的驻留缓冲（可选）
      约束: ≤ L1_SIZE (512KB)
```

> **注**：具体算子的 buffer 分配策略由 kernel 实现决定。host 侧的 buffer 估算是初步的，kernel 可能有 stepK / 内分块等机制来吸收溢出。
