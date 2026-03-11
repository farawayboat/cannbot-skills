# ops-cv 仓库适配器

## 仓库基本信息

| 信息项 | 值 |
|--------|---|
| 仓库名称 | ops-cv |
| 算子类别 | image, objdetect, experimental |
| 主要算子 | resize_bilinear_v2, grid_sample, upsample_bilinear2d, roi_align, crop_and_resize |
| UT框架路径 | `ops-cv/tests/ut/` |
| 编译系统 | CMake + bash build.sh |

## 目录结构

```
ops-cv/
├── image/                   # 图像处理类（42个算子）
│   ├── resize_bilinear_v2/
│   ├── resize_bicubic_v2/
│   ├── grid_sample/
│   ├── grid_sample2_d/
│   ├── grid_sample3_d/
│   ├── upsample_bilinear2d/
│   ├── upsample_bicubic2d/
│   ├── upsample_nearest/
│   ├── crop_and_resize/
│   ├── col2im/
│   ├── aipp/
│   └── ...
├── objdetect/               # 目标检测类（14个算子）
│   ├── roi_align/
│   ├── roi_align_rotated/
│   ├── roi_pooling_with_arg_max/
│   ├── non_max_suppression_v3/
│   ├── non_max_suppression_v6/
│   ├── iou_v2/
│   ├── ciou/
│   └── ...
├── experimental/            # 实验性算子（编译需 --experimental 参数）
└── tests/                   # 公共测试框架
    └── ut/
        ├── common/          # 公共测试工具
        ├── op_api/          # API 层公共框架
        ├── op_host/         # Host 层公共框架
        ├── op_kernel/       # Kernel 层公共框架
        ├── op_kernel_aicpu/ # AICPU Kernel 公共框架
        └── op_graph/        # Graph 层公共框架
```

## UT 目录结构模式

> **通用模式**（标准目录结构、CMake 模板、编译命令）见 [ut-directory-patterns.md](ut-directory-patterns.md)，以下为 ops-cv 特有模式。

### 模式一：独立多层目录（常见）

```
ops-cv/<category>/<op>/tests/ut/
├── op_api/                    # API层（部分算子支持）
│   ├── CMakeLists.txt
│   └── test_aclnn_<op>.cpp
├── op_host/                   # Host层（通常必须有）
│   ├── CMakeLists.txt
│   ├── test_<op>_tiling.cpp
│   ├── test_<op>_infershape.cpp
│   ├── arch35/                # 芯片架构目录（部分算子）
│   └── op_api/                # API层嵌套于此（部分算子）
│       ├── CMakeLists.txt
│       └── test_aclnn_<op>.cpp
├── op_kernel/                 # Kernel层（部分算子支持）
│   ├── CMakeLists.txt
│   └── test_<op>.cpp
└── op_graph/                  # Graph层（部分算子支持）
    ├── CMakeLists.txt
    └── test_<op>.cpp
```

### 模式二：op_host + op_api 嵌套 + op_kernel

```
ops-cv/<category>/<op>/tests/ut/
├── CMakeLists.txt
├── op_host/                   # Host层
│   ├── CMakeLists.txt
│   ├── test_<op>_infershape.cpp
│   ├── arch35/                # 芯片架构目录
│   │   └── test_<op>_tiling.cpp
│   └── op_api/                # API层嵌套于此
│       ├── CMakeLists.txt
│       └── test_aclnn_<op>.cpp
└── op_kernel/                 # Kernel层
    ├── CMakeLists.txt
    └── test_<op>.cpp
```

### 模式三：op_host + op_kernel + op_graph

```
ops-cv/<category>/<op>/tests/ut/
├── CMakeLists.txt
├── op_host/                   # Host层
│   ├── CMakeLists.txt
│   └── test_<op>_infershape.cpp
├── op_kernel/                 # Kernel层
│   ├── CMakeLists.txt
│   └── test_<op>.cpp
└── op_graph/                  # Graph层
    ├── CMakeLists.txt
    └── test_<op>.cpp
```

### 模式四：op_host + op_kernel_aicpu（AICPU类型）

```
ops-cv/<category>/<op>/tests/ut/
├── CMakeLists.txt
├── op_host/                   # Host层
│   ├── CMakeLists.txt
│   └── test_<op>_infershape.cpp
└── op_kernel_aicpu/           # AICPU Kernel层
    ├── CMakeLists.txt
    ├── data/                  # 测试数据目录（可选）
    └── test_<op>.cpp
```

### 模式五：仅 op_host（简单算子）

```
ops-cv/<category>/<op>/tests/ut/
├── CMakeLists.txt
└── op_host/                   # 仅 Host层
    ├── CMakeLists.txt
    └── test_<op>_infershape.cpp
```

### 模式六：带 graph_plugin（目标检测算子）

```
ops-cv/<category>/<op>/tests/ut/
├── CMakeLists.txt
├── op_host/                   # Host层
│   ├── CMakeLists.txt
│   └── test_<op>_infershape.cpp
├── op_kernel/                 # Kernel层（可选）
│   ├── CMakeLists.txt
│   └── test_<op>.cpp
└── graph_plugin/              # Graph插件层
    ├── CMakeLists.txt
    └── fusion_pass/           # 融合pass
        └── ...
```

## 编译命令

> 通用编译命令见 [common-build-commands.md](../build/common-build-commands.md)，以下为 ops-cv 特有命令

```bash
# 编译单个算子
bash build.sh -u --soc=ascend910b --ops=<op_name>

# Valgrind 测试
bash build.sh -u --valgrind

# 运行示例
bash build.sh --run_example grid_sample eager --soc=ascend910b
```

## SoC 版本

| SoC 版本 | 芯片型号 | 说明 |
|----------|----------|------|
| ascend910b | Ascend910B | 主力芯片 |
| ascend910_93 | Ascend910_93 | 高端芯片 |
| ascend950 | Ascend950DT | 架构目录 arch35 |
| ascend310b | Ascend310B | 边缘计算芯片 |
| ascend310p | Ascend310P | 推理芯片 |
| ascend910 | Ascend910 | 通用芯片 |
| ascend630 | Ascend630 | 边缘推理 |
| ascend610lite | Ascend610Lite | 轻量级推理 |
| mc62cm12a | MC62CM12A | 特殊芯片 |

## 层级支持统计

| 层级 | 数量 | 说明 |
|------|------|------|
| op_host | 48个算子 | 通常必须有 |
| op_api | 26个算子 | 嵌套在 op_host 下 |
| op_kernel | 35个算子 | AscendC Kernel |
| op_kernel_aicpu | 5个算子 | AICPU Kernel（crop_and_resize等） |
| op_graph | 5个算子 | Graph 层 |
| graph_plugin | 5个算子 | Graph 插件层（目标检测算子） |

### 各类别算子分布

| 类别 | 算子数量 | 代表算子 |
|------|----------|----------|
| image | 42 | resize_bilinear_v2, grid_sample, upsample_* |
| objdetect | 14 | roi_align, roi_pooling, non_max_suppression |

## 特殊情况

### 具有 op_kernel_aicpu 的算子

以下算子使用 AICPU Kernel 而非 AscendC Kernel：
- **crop_and_resize** - 图像裁剪与缩放
- **non_max_suppression_v3** - NMS 非极大值抑制
- **image_warp_offsets** - 图像变形偏移

### 具有 graph_plugin 的算子

以下目标检测算子有 graph_plugin 层：
- **roi_align** - ROI 对齐
- **roi_align_rotated** - 旋转 ROI 对齐
- **roi_pooling_with_arg_max** - ROI 池化

### 具有 arch35 目录的算子

部分算子的 op_host 层有 arch35 芯片架构专用目录：
- **resize_bilinear_v2** - 双线性插值缩放
- **resize_bicubic_v2** - 双三次插值缩放
- **resize_linear** - 线性插值缩放
- **col2im** - 列转图像
- **deformable_offsets_grad** - 可变形偏移梯度

### op_api 嵌套情况

ops-cv 中 op_api 通常嵌套在 op_host 目录下，不独立存在。

### Experimental 算子

experimental/ 目录下包含实验性算子：
- experimental/image/ - 实验性图像处理算子
- experimental/objdetect/nms_with_mask/ - 实验性目标检测算子

编译时需要使用 `--experimental` 参数：
```bash
bash build.sh --pkg --experimental --soc=ascend910b
```

## 参考实现

| 算子 | 复杂度 | UT 完整性 | 说明 |
|------|--------|----------|------|
| **col2im** | ⭐ 简单 | ✅ op_host | 列转图像，简单运算 |
| **resize_bilinear_v2** | ⭐⭐ 中等 | ✅ op_host + op_api | 双线性插值缩放，有 arch35 |
| **grid_sample** | ⭐⭐⭐ 复杂 | ✅ op_host + op_kernel + op_graph | 网格采样，多层支持 |
| **upsample_bilinear2d** | ⭐⭐ 中等 | ✅ op_host + op_kernel + op_graph | 2D双线性上采样 |
| **roi_align** | ⭐⭐⭐ 复杂 | ✅ op_host + op_kernel + graph_plugin | ROI对齐，有插件层 |
| **crop_and_resize** | ⭐⭐ 中等 | ✅ op_host + op_kernel_aicpu | 裁剪缩放，AICPU |
| **non_max_suppression_v3** | ⭐⭐ 中等 | ✅ op_host + op_kernel_aicpu | NMS，AICPU |

## 覆盖率路径

> 覆盖率提取通用方法见 [coverage-extraction-guide.md](../coverage-enhancement/coverage-extraction-guide.md)

```bash
cd ops-cv/build/tests/ut/cov_report/cpp_utest
lcov --extract ops.info_filtered \
    "*/<category>/<op>/op_api/*" \
    "*/<category>/<op>/op_host/*" \
    "*/<category>/<op>/op_kernel/*" \
    "*/<category>/<op>/op_kernel_aicpu/*" \
    "*/<category>/<op>/op_graph/*" \
    "*/<category>/<op>/graph_plugin/*" \
    -o /tmp/<op>_cov.info
lcov --summary /tmp/<op>_cov.info
```

**注意**：ops-cv 有 `op_kernel_aicpu/`（AICPU Kernel）和 `graph_plugin/`（Graph插件）目录。

