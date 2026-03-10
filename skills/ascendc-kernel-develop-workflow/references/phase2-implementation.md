# 阶段二：算子实现

## 1. 创建算子目录结构

**重要规则**：
- 所有文件**必须**放在具体算子目录 `ops/{算子名}/` 下
- 禁止在 `ops/` 根目录直接创建任何文件或目录
- 测试数据目录（`input/`、`output/`）必须放在算子目录内

**标准目录结构**：
```
ops/
├── abs/                      # abs 算子目录
│   ├── abs.asc               # 算子实现（必需）
│   ├── CMakeLists.txt        # 构建配置（必需）
│   ├── README.md             # 算子文档（必需）
│   ├── data_utils.h          # 数据工具（可选，推荐）
│   ├── scripts/              # 辅助脚本（可选）
│   │   ├── gen_data.py
│   │   └── verify_result.py
│   ├── input/                # 测试输入数据（在算子目录内）
│   └── output/               # 测试输出数据（在算子目录内）
└── add/                      # add 算子目录
    ├── add.asc
    └── ...
```

## 2. CMakeLists.txt 配置

**确定 `--npu-arch` 值**：
```bash
npu-smi info  # 查看 NPU 型号（如 910B3）
```

| NPU 型号 | `--npu-arch` |
|---------|-------------|
| Atlas A3 系列 (910B3) | `dav-2201` |
| Atlas A2 系列 | `dav-2201` |
| Atlas 推理系列 | `dav-2002` |
| Atlas 训练系列 (910A) | `dav-1001` |

**CMakeLists.txt 模板**：
```cmake
target_compile_options(operator_name PRIVATE
    $<$<COMPILE_LANGUAGE:ASC>:--npu-arch=dav-2201>
)
```

## 3. 核心实现要点

### 代码结构原则
```cpp
// 1. Kernel 类定义
class KernelAdd {
public:
    __aicore__ inline void Process(GM_ADDR x, GM_ADDR y, GM_ADDR z, ...);
private:
    Tensor ub_x, ub_y, ub_z;
    pipe_<TPosition::VECOUT, TPosition::GM, 1> pipe;
};

// 2. Kernel 入口函数（必须在调用之前定义）
__global__ __aicore__ void add_custom(GM_ADDR x, GM_ADDR y, GM_ADDR z, ...) {
    KernelAdd op;
    op.Process(x, y, z, ...);
}

// 3. Host 侧调用
extern "C" void add_custom_do(...) {
    KernelAdd<<<blockDim, l2ctrl>>>();  // 直接调用语法
}
```

**禁止使用前向声明**：Kernel 入口函数必须定义在调用之前

### 硬件适配性法则

| 项目 | 错误做法 | 正确做法 |
|-----|---------|---------|
| 核数获取 | `uint32_t blockDim = 8;` | `uint32_t blockDim = AscendC::GetBlockNum();` (Kernel内) |
| UB大小 | 写死固定值 | 动态获取 UB 容量计算 TILE_LENGTH |
| Tiling | 固定分块大小 | 基于 `ubSize` 动态计算 |

详见 [coding-standards.md](coding-standards.md#硬件适配性法则-) 的硬件适配性部分

### NPU 性能优化

| 技术 | 何时使用 | 参考示例 |
|-----|---------|---------|
| 基础矢量 API | 所有计算场景（禁止高阶API） | `Add`, `Mul`, `Exp`, `ReduceSum` 等 |
| Tiling | 数据量 > UB 容量 | [examples.md](examples.md) |
| 双缓冲 | 需要隐藏传输延迟 | [examples.md](examples.md) |
| 流水线并行 | 高性能场景 | [examples.md](examples.md) |
| 事件同步 | 有依赖关系的操作 | `SetFlag/WaitFlag` |

## 4. 精度意识编码规范

**强制要求**：
- 关键中间变量使用 FP32：`float sum_fp32 = 0.0f;`
- 数值敏感操作添加注释：`// 精度敏感：先减 max 避免溢出`

**示例**：
```cpp
// 错误：FP16 累加会损失精度
half sum = 0;
for (int i = 0; i < n; i++) {
    sum += input[i];  // 精度损失累积
}

// 正确：使用 FP32 累加器
float sum_fp32 = 0.0f;  // 精度敏感：累加操作使用 FP32
for (int i = 0; i < n; i++) {
    sum_fp32 += static_cast<float>(input[i]);
}
```

## 5. 实现建议

- 使用 `AscendC::LocalMemAllocator<AscendC::Hardware::UB>` 进行内存管理
- 采用 `<<<>>>` 语法直接调用 kernel
- **一次只实现一个函数，立即验证编译**

## 检查清单

- [ ] 已创建算子目录和文件
- [ ] Kernel 函数定义在调用之前
- [ ] 硬件参数动态获取（未写死）
- [ ] 使用基础矢量 API（禁止 Softmax/LayerNorm 等高阶封装）
- [ ] 全局聚合操作正确实现
- [ ] 关键中间变量使用 FP32
- [ ] 数值敏感操作已添加注释
- [ ] 逐函数实现并验证编译
