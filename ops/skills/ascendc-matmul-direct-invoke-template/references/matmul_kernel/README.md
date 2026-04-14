# Matmul 算子参考工程

## 快速开始

```bash
# 1. 设置环境
source $ASCEND_HOME_PATH/set_env.sh

# 2. 编译
mkdir -p build && cd build
cmake .. && make -j4

# 3. 生成测试数据
cd ../scripts
TORCH_DEVICE_BACKEND_AUTOLOAD=0 python3 gen_data.py 128 128 128
cp -r input output ../build/
cp verify_result.py ../build/
cd ../build

# 4. 运行验证（cannsim 仿真）
cannsim record ./matmul_swat -s Ascend950 -u "128 128 128 0 0"
```

## 标注体系

代码中使用四级标注指引开发：

| 标注 | 含义 | 操作 |
|------|------|------|
| `[MODIFY]` | 必须修改 | 适配新数据类型、参数等 |
| `[EXTEND]` | 扩展点 | 新增转置组合、融合类型时在此添加 |
| `[CONFIG]` | 可调参数 | 默认可用，按需调整 |
| `[PATTERN]` | 固定模式 | 学习理解，通常不修改 |

## 目录结构

```
matmul_kernel/
├── src/                        Host Launcher
│   ├── matmul_swat.cpp         单算子入口 [MODIFY]
│   └── matmul_fused_swat.cpp   融合算子入口 [EXTEND]
├── include/                    分层 Kernel 架构
│   ├── kernel/                 Kernel 层（顶层编排）
│   ├── block/                  Block 层（单核工作分解）
│   ├── tile/                   Tile 层（硬件指令封装）[PATTERN]
│   ├── tiling/                 Tiling 层（Shape 分解）
│   ├── epilogue/               Epilogue 层（融合扩展）[EXTEND]
│   ├── policy/                 分发策略 [PATTERN]
│   └── utils/                  常量与工具
├── common/                     共享工具
├── third_party/tensor_api/     Tensor API（不修改）
├── scripts/                    测试脚本
├── CMakeLists.txt              构建配置 [MODIFY]
└── run.sh                      一键编译运行
```

## 分层架构

```
Host Launcher (src/matmul_swat.cpp)
    │ Tiling 计算 → ACL 资源管理 → Kernel Launch
    ▼
Kernel 层 (include/kernel/matmul_kernel.h)
    │ GM Layout 条件化 → BlockScheduler → BlockMmad
    ▼
Block 层 (include/block/block_mmad_swat.h)
    │ GM→L1 → L1→L0 → MMAD → L0C→GM
    ▼
Tile 层 (include/tile/*.h)
    │ 硬件指令封装（MMAD、DMA 拷贝、Padding）
```

## 融合扩展

融合算子在单算子基础上通过 `EnableFusion` 模板参数扩展：

- `include/epilogue/` — AIV 侧 eltwise 计算
- `include/kernel/matmul_kernel_fused.h` — MIX 模式 Kernel
- `src/matmul_fused_swat.cpp` — 融合 Host Launcher
- Block 层 L0C 输出路径从 GM 切换为 UB

详见 SKILL.md 第 6 章"融合算子扩展指南"。
