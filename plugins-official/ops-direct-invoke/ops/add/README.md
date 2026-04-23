# Add 算子

## 基本信息

- **算子名称**：add
- **数学公式**：y = x0 + x1（逐元素求和）
- **支持数据类型**：FP32（float）、FP16（half）
- **目标芯片**：Ascend910B（DAV_2201）
- **创建时间**：2026-04-18
- **开发状态**：✅ 开发完成，待审查

## 目录结构

```
add/
├── docs/                # 设计、计划、环境、串讲文档
│   ├── DESIGN.md        # 技术设计文档
│   ├── PLAN.md          # 开发计划（含测试结果）
│   ├── environment.json # 环境信息
│   └── WALKTHROUGH.md   # 设计串讲记录
├── scripts/             # 测试脚本
│   ├── gen_data.py      # 测试数据生成（支持 FP32/FP16）
│   └── verify_result.py # 精度验证（含 MARE/MERE 计算）
├── build/               # 编译输出（cmake build 目录）
├── add.asc              # Kernel 实现 + Host 主程序
├── CMakeLists.txt       # 构建配置
├── data_utils.h         # 数据读写工具
└── run.sh               # 编译+运行+验证脚本
```

## 快速开始

```bash
# 设置 CANN 环境
export ASCEND_HOME_PATH=/home/developer/Ascend/cann-9.0.0
source $ASCEND_HOME_PATH/set_env.sh

# 完整编译+运行（默认 FP32 32768 元素）
bash run.sh

# 指定参数运行
bash run.sh 1024 fp32     # FP32, 1024 元素
bash run.sh 100000 fp16   # FP16, 100000 元素

# 跳过编译，复用已有产物
bash run.sh --skip-build 8388608 fp32
```

## Tiling 策略

| 项目 | 说明 |
|------|------|
| 多核切分 | 展平 1D，512 元素对齐，最小 4KB/核 |
| UB 切分 | 256B 对齐，3 Buffer（2 输入 + 1 输出） |
| FP32 ubFormer | 16320 元素（受 DataCopyPad blockLen uint16_t 限制） |
| FP16 ubFormer | 32640 元素 |
| Double Buffer | v1 基线未开启（num=1） |

## 测试结果

| 场景 | dtype | 元素数 | 核数 | 结果 |
|------|-------|--------|------|------|
| 基础 | FP32 | 1024 | 1 | ✅ 零误差 |
| 基础 | FP16 | 1024 | 1 | ✅ 零误差 |
| 多核非对齐 | FP32 | 100000 | 40 | ✅ 零误差 |
| 多核非对齐 | FP16 | 100000 | 40 | ✅ 零误差 |
| 大 Shape | FP32 | 8M | 40 | ✅ 零误差 |
| 大 Shape | FP16 | 8M | 40 | ✅ 零误差 |
| 单元素 | FP32 | 1 | 1 | ✅ 零误差 |
| 非对齐尾部 | FP32 | 1025 | 2 | ✅ 零误差 |

## 参考资料

- 设计文档：[docs/DESIGN.md](docs/DESIGN.md)
- 开发计划：[docs/PLAN.md](docs/PLAN.md)
- 环境检查：[docs/environment.json](docs/environment.json)
- 设计串讲：[docs/WALKTHROUGH.md](docs/WALKTHROUGH.md)
