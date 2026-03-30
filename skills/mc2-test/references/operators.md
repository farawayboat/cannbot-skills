# MC2 支持算子与 xlsx 映射表

根据用户提到的算子名，查找对应的 `--xlsx` 参数值。

## 算子分类

### 通信 + Matmul 基础融合

| 算子名 | 说明 | --xlsx |
|--------|------|--------|
| aclnnMatmulAllReduce | Matmul + AllReduce 融合 | `david_excel/aclnnMatmulAllReduce.xlsx` |
| aclnnMatmulAllReduceV2 | Matmul + AllReduce V2 | `david_excel/aclnnMatmulAllReduceV2.xlsx` |
| aclnnMatmulReduceScatter | Matmul + ReduceScatter 融合 | `david_excel/aclnnMatmulReduceScatter.xlsx` |
| aclnnAllGatherMatmul | AllGather + Matmul 融合 | `david_excel/aclnnAllGatherMatmul.xlsx` |
| aclnnAllGatherMatmulV2 | AllGather + Matmul V2 | `david_excel/aclnnAllGatherMatmulV2.xlsx` |

### 量化融合算子

| 算子名 | 说明 | --xlsx |
|--------|------|--------|
| aclnnQuantMatmulAllReduce | 量化Matmul + AllReduce | `david_excel/aclnnQuantMatmulAllReduce.xlsx` |
| aclnnQuantMatmulAllReduceV2 | 量化Matmul + AllReduce V2 | `david_excel/aclnnQuantMatmulAllReduceV2.xlsx` |
| aclnnQuantMatmulAllReduceV3 | 量化Matmul + AllReduce V3 | `david_excel/aclnnQuantMatmulAllReduceV3.xlsx` |
| aclnnWeightQuantMatmulAllReduce | 权重量化Matmul + AllReduce | `david_excel/aclnnWeightQuantMatmulAllReduce.xlsx` |
| aclnnQuantReduceScatter | 量化ReduceScatter | `david_excel/aclnnQuantReduceScatter.xlsx` |
| aclnnQuantAllReduce | 量化AllReduce | `david_excel/aclnnQuantAllReduce.xlsx` |
| aclnnAllGatherQuantBatchMatMul | AllGather + 量化BatchMatMul | `david_excel/aclnnAllGatherQuantBatchMatMul.xlsx` |

### MoE 相关融合算子

| 算子名 | 说明 | --xlsx |
|--------|------|--------|
| aclnnAlltoAllAllGatherBatchMatMul | AlltoAll + AllGather + BatchMatMul | `david_excel/aclnnAlltoAllAllGatherBatchMatMul.xlsx` |
| aclnnBatchMatMulReduceScatterAlltoAll | BatchMatMul + ReduceScatter + AlltoAll | `david_excel/aclnnBatchMatMulReduceScatterAlltoAll.xlsx` |
| aclnnGroupedMatMulAllReduce | GroupedMatMul + AllReduce | `david_excel/aclnnGroupedMatMulAllReduce.xlsx` |
| aclnnGroupedMatMulAlltoAllv | GroupedMatMul + AlltoAllv | `david_excel/aclnnGroupedMatMulAlltoAllv.xlsx` |
| aclnnAlltoAllvGroupedMatMul | AlltoAllv + GroupedMatMul | `david_excel/aclnnAlltoAllvGroupedMatMul.xlsx` |

### 使用方式

当用户提到某个算子（如 "跑一下 MatmulAllReduce"），按以下步骤匹配：

1. 在上表中搜索用户提到的关键词
2. 找到对应的 `--xlsx` 值
3. 组装完整命令

如果用户没有指定具体算子，可以询问用户要测试哪个算子，并列出常用选项。
