# 算子间关系（7 个核心算子）

## 一、版本演进（2 组 V1→V2 + 3 个独立算子）

### 组 1：all_gather_matmul 系列

```
all_gather_matmul (FP16/BF16)
  └→ all_gather_matmul_v2 (+FP8/INT8/INT4/HIFLOAT8, perblock quant)
```

V1 在 950 上委托给 V2。V2 新增 x1_scale, x2_scale, quant_scale 输入和 amax_out 输出。

### 组 2：matmul_reduce_scatter 系列

```
matmul_reduce_scatter (FP16/BF16)
  └→ matmul_reduce_scatter_v2 (+FP8/INT8/INT4/HIFLOAT8, All2All+VecReduce 算法)
```

V1 在 950 上委托给 V2。V2 新增 All2All+VecReduce 通信算法选项。

### 组 3：无 V2 的独立算子

| 算子 | 说明 |
|------|------|
| `matmul_all_reduce` | 无 V2 版本，自身通过 arch32/arch35 分支支持 950 和量化 |
| `allto_all_matmul` | 无 V2 版本，自身通过内部 arch 分支支持 950 |
| `matmul_allto_all` | 无 V2 版本，自身通过内部 arch 分支支持 950 |

## 二、CMake 依赖图

算子间的编译依赖通过 `op_host/CMakeLists.txt` 的 `set(xxx_depends ...)` 声明：

```
all_gather_matmul ──→ all_gather_matmul_v2
matmul_reduce_scatter ──→ matmul_reduce_scatter_v2
allto_all_matmul ──→ matmul_allto_all
```

无额外算子依赖的（仅依赖 common + 3rd）：
- `matmul_all_reduce`, `all_gather_matmul_v2`, `matmul_reduce_scatter_v2`, `matmul_allto_all`

## 三、共享基础设施

### common/ — 跨算子共享代码

`mc2/common/` 提供所有算子共用的基础设施：

| 子目录 | 内容 | 关键文件 |
|--------|------|---------|
| `op_kernel/` | 共享 kernel header | `mc2_common_def.h`, `mc2_matmul_compute.h`, 量化工具, ND→NZ 转换 |
| `op_host/op_tiling/` | 共享 tiling 工具 | `hccl_formulaic_tiling`, `matmul_formulaic_tiling`, `mc2_tiling_utils` |
| `op_graph/` | 图级工具 | `mc2_gen_task_ops_utils`, `mc2_a5_gen_task_utils` |
| `op_api/` | 共享 aclnn 工具 | `mc2_aclnn_util` |

### 3rd/ — 基础计算模板

`mc2/3rd/` 提供底层 matmul 的 kernel + tiling 模板。算子通过 `#include` 引用这些模板，避免重复实现矩阵乘法的底层逻辑。详见 [template-usage.md](template-usage.md)。
