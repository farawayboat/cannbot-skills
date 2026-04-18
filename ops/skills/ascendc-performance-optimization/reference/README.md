# ascendc-performance-optimization

ascendc性能优化知识库，根据 bound 类型和算子类型组织性能优化分析知识。由 `ascendc-perf-strategy-expert` 在策略制订阶段查询使用。

## 目录结构

```
ascendc-performance-optimization/
├── README.md
├── SKILL.md
├── reference/
│   ├── no-bound/                  ← 无 bound 场景
│   │   └── matmul_mxfp4/
│   │       └── analysis.md        ← ✅ 已实现
│   └── scalar-bound/              ← scalar bound 场景
│       └── conv2d/
│           └── analysis.md        ← ✅ 已实现
└── scripts/
    └── no-bound/
        └── matmul_mxfp4/
            └── no_bound_analyze.py
```

## 当前支持

| Bound 类型 | 算子 | 状态 |
|-----------|------|------|
| 无 bound | matmul_mxfp4 | ✅ 已实现 |
| SCALAR BOUND | conv2d | ✅ 已实现 |

## 扩展新算子

本知识库按 **bound 类型** × **算子类型** 二维组织。扩展时需确定新算子属于哪种 bound 场景。

### 在已有 bound 类型下新增算子

以在 **无 bound** 场景下新增 `conv` 算子为例：

1. **创建 reference 目录**：
   ```
   reference/no-bound/conv/
   ```

2. **编写 `analysis.md`**，必须包含以下章节：
   - **概述**：该算子在此 bound 场景下的特征描述
   - **第 1 步：分析代码**：针对该算子的代码扫描方法（关注哪些代码模式、关键函数）
   - **第 2 步：查看报告 → 匹配策略类型**：策略判定条件表（指标阈值、优先级）
   - **第 3 步：输出优化策略**：每种策略的具体优化措施和预期收益

3. **编写分析脚本**（如需要）：
   ```
   scripts/no-bound/conv/no_bound_analyze.py
   ```
   脚本应接受 `--report`、`--code-dir`、`--operator` 参数，输出优化建议 Markdown。

4. **更新 SKILL.md** 的支持列表表格。

### 在已有 bound 类型下新增不同类别算子的注意事项

不同算子类别的 `analysis.md` 分析侧重不同：

| 算子类别 | 无 bound 分析侧重 | Scalar bound 分析侧重 |
|---------|------------------|---------------------|
| MatMul 矩阵乘类 | 三级流水并行度、L1/L0 pingpong、同步事件 | Tiling 参数计算、循环控制开销 |
| Convolution 卷积类 | 数据重用、im2col/Load3D 流水、feature map 分块 | 指令参数拼接（Load3D 参数）、地址偏移计算 |
| NN 神经网络类（FA 等） | Softmax 流水、QKV 搬运与计算重叠 | 待分析 |

### 新增 bound 类型

以新增 **MTE2 BOUND** 场景为例：

1. **创建 bound 类型目录**：
   ```
   reference/mte2-bound/
   ```

2. **在该 bound 目录下按算子创建子目录**：
   ```
   reference/mte2-bound/<op_id>/analysis.md
   ```

3. **`analysis.md` 需关注该 bound 类型的特有分析方法**：
   - MTE2 BOUND：关注 GM → L1/UB 搬运效率、数据对齐、搬运量优化、burst 长度
   - CUBE BOUND：关注矩阵运算效率、baseM/N/K 选择、L0 利用率
   - VEC BOUND：关注向量计算效率、UB 利用率、向量指令选择
   - FIXP BOUND：关注定点运算瓶颈、数据类型转换开销
   - MTE3 BOUND：关注 UB → GM 搬出效率、输出数据对齐

4. **如需脚本，创建对应的 scripts 目录**：
   ```
   scripts/mte2-bound/<op_id>/mte2_bound_analyze.py
   ```

5. **更新 SKILL.md** 的支持列表和查询方式。
