# 示例代码目录

基于 `asc-devkit/examples/` 的完整示例代码索引，共 340+ 代码文件。

---

## 目录结构概览

```
examples/
├── 01_simd_cpp_api/         # SIMD C++ API 示例（主力，内容最丰富）
│   ├── 00_introduction/     # 基础入门示例
│   ├── 01_utilities/        # 调试工具（printf/assert/dump/profiling）
│   ├── 02_features/         # 编译/调用/框架/API 特性
│   ├── 03_libraries/        # 高阶库（矩阵/激活/归一化/量化等）
│   ├── 04_best_practices/   # 性能优化实践
│   └── 05_compatibility_guide/  # 兼容性指南
├── 02_simd_c_api/           # SIMD C API 示例
│   ├── 00_introduction/     # C API 入门
│   ├── 01_utilities/        # C API 调试工具
│   └── 02_features/         # C API 特性
└── 03_simt_api/             # SIMT API 示例
    ├── 00_introduction/     # SIMT 入门
    ├── 01_utilities/        # SIMT 调试工具
    └── 02_features/         # SIMT 特性（资源管理等）
```

**编程模型选择**：大多数场景使用 `01_simd_cpp_api/`。C API（`02_simd_c_api/`）适合纯 C 风格开发，SIMT（`03_simt_api/`）适合线程级并行。

---

## 按场景快速定位

| 我想要... | 推荐路径 | 搜索命令 |
|-----------|---------|---------|
| 快速入门 | `01_simd_cpp_api/00_introduction/00_quickstart/` | — |
| 加法算子（入门） | `01_simd_cpp_api/00_introduction/01_add/` | — |
| 矩阵乘法 | `01_simd_cpp_api/00_introduction/02_matrix/` | `grep -rl "Matmul\|MatMul" examples/ --include="*.asc"` |
| 调试打印 | `01_simd_cpp_api/01_utilities/00_printf/` | `grep -rl "printf" examples/ --include="*.asc"` |
| 断言调试 | `01_simd_cpp_api/01_utilities/01_assert/` | — |
| Tensor 转储 | `01_simd_cpp_api/01_utilities/02_dump/` | `grep -rl "DumpTensor" examples/ --include="*.asc"` |
| CPU 调试 | `01_simd_cpp_api/01_utilities/03_cpudebug/` | — |
| 性能 Profiling | `01_simd_cpp_api/01_utilities/04_profiling/` | — |
| 矢量计算优化 | `01_simd_cpp_api/04_best_practices/00_vector_compute_practices/` | — |
| 寄存器矢量计算 | `01_simd_cpp_api/04_best_practices/02_reg_vector_compute_practices/` | — |
| 融合计算优化 | `01_simd_cpp_api/04_best_practices/03_fusion_compute_practices/` | — |
| 内存访问优化 | `01_simd_cpp_api/04_best_practices/04_memory_access_practices/` | — |
| 激活函数（ReLU/Sigmoid） | `01_simd_cpp_api/03_libraries/01_activation/` | `grep -rl "Relu\|Sigmoid" examples/ --include="*.asc"` |
| 归一化（LayerNorm 等） | `01_simd_cpp_api/03_libraries/02_normalization/` | `grep -rl "Norm" examples/ --include="*.asc"` |
| 归约（ReduceSum 等） | `01_simd_cpp_api/03_libraries/04_reduce/` | `grep -rl "Reduce" examples/ --include="*.asc"` |
| 排序 | `01_simd_cpp_api/03_libraries/05_sort/` | — |
| 转置 | `01_simd_cpp_api/03_libraries/08_transpose/` | — |
| 量化 | `01_simd_cpp_api/03_libraries/03_quantization/` | — |
| 矩阵运算（高阶库）| `01_simd_cpp_api/03_libraries/00_matrix/` | — |
| 数学函数 | `01_simd_cpp_api/03_libraries/12_math/` | — |
| 随机数 | `01_simd_cpp_api/03_libraries/11_random/` | — |
| 编译选项 | `01_simd_cpp_api/02_features/00_compilation/` | — |
| 调用方式（aclnn 等） | `01_simd_cpp_api/02_features/01_invocation/` | — |
| 框架集成 | `01_simd_cpp_api/02_features/02_framework/` | — |
| Tensor API 特性 | `01_simd_cpp_api/02_features/05_tensor_api/` | — |
| C API 编程 | `02_simd_c_api/00_introduction/` | — |
| SIMT 线程编程 | `03_simt_api/00_introduction/` | — |

---

## 在示例代码中搜索

当上述表格不能直接满足需求时，用 grep 搜索：

```bash
# 搜索某个 API 的用法
grep -rn "DataCopy" asc-devkit/examples/ --include="*.asc" | head -10

# 搜索流水线相关代码
grep -rn "EnQue\|DeQue\|TPipe" asc-devkit/examples/ --include="*.asc" | head -10

# 搜索双缓冲实现
grep -rl "bufNum\|BUFFER_NUM" asc-devkit/examples/ --include="*.asc"

# 搜索 Tiling 相关实现
grep -rn "TilingData\|tiling" asc-devkit/examples/ --include="*.asc" | head -10

# 搜索同步屏障
grep -rn "SetFlag\|WaitFlag" asc-devkit/examples/ --include="*.asc" | head -10

# 搜索内存分配
grep -rn "TBuf\|TQue\|AllocTensor\|FreeTensor" asc-devkit/examples/ --include="*.asc" | head -10

# 搜索特定数据类型的用法
grep -rn "bfloat16\|half" asc-devkit/examples/ --include="*.asc" | head -10
```

---

## 学习路径建议

### 入门路径
```
00_quickstart → 01_add（基础加法） → 01_utilities/00_printf（调试方法）
```

### 进阶路径
```
04_best_practices/00_vector_compute_practices（矢量优化）
→ 04_best_practices/04_memory_access_practices（内存优化）
→ 03_libraries/（高阶库使用）
```

### 开发新算子时
1. 先在 `03_libraries/` 中找是否有可直接使用的高阶库
2. 参考 `00_introduction/01_add/` 的基础结构
3. 按需查看 `04_best_practices/` 的优化技巧
4. 调试时参考 `01_utilities/`

---

## 相关资源

- [API 文档索引](api-index.md)
- [环境兼容性表](compatibility.md)
