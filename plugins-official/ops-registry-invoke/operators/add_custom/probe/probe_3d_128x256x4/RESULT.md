# AddCustom 穿刺验证结果 — probe_3d_128x256x4

## 基本信息

| 字段 | 值 |
|------|-----|
| 任务名称 | probe_3d_128x256x4 |
| 算子名称 | add_custom |
| TilingKey | TK_ELEWISE (0x00) |
| 数据类型 | float16 |
| Shape | [4, 128, 256] (展平后 131072 元素) |
| 核数 | 24 |
| blockFormer | 5632 (512对齐) |
| ubFormer | 31232 |
| ubLoop | 1 |
| 运行环境 | Simulator (dav_2201 / Ascend910B) |

## 验证结果

| 验证项 | 结果 | 详情 |
|-------|------|------|
| 编译 | ✅ 通过 | 无错误无警告 |
| NPU/Sim 运行 | ✅ 通过 | 24 核执行，Model RUN TIME: 1179.51 ms |
| 精度比对 | ✅ 通过 | Max diff = 0.0 (位级精确) |
| 多维展平正确性 | ✅ 通过 | [4,128,256] 3D 展平为 1D 后 Elementwise Add 正确 |

## 精度指标

| 指标 | 值 |
|------|-----|
| 精度标准 (fp16) | rtol=1e-3, atol=1e-3 |
| 实际最大误差 | 0.0 (bitwise exact) |
| 实际平均误差 | 0.0 |

## 验证摘要

**状态**: ✅ 通过

穿刺任务 **probe_3d_128x256x4** 验证了 add_custom 算子在 TK_ELEWISE TilingKey 下，
float16 类型、Shape [4, 128, 256] 多维输入展平后 Elementwise 加法处理的正确性。

- 编译通过，Kernel 二进制生成成功
- 在 dav_2201 (Ascend910B) 模拟器上成功运行，24 核全部参与计算
- 输出与 Golden (numpy add) 对比，结果位级完全一致 (max diff = 0.0)
- 证明多维展平后 Elementwise 处理路径正确无误

## 文件清单

```
op_kernel/
├── add_custom_tiling.h       # TilingData 结构体 (符合 DESIGN.md 3.2 节)
└── add_custom_kernel.asc     # Kernel 实现 (KernelAddElewise, 模板 references/add_custom)
op_host/
├── add_custom.asc            # Host 入口 + main 函数
└── data_utils.h              # 数据读写工具
scripts/
├── gen_data.py               # 测试数据生成 (3D float16, seed=42)
├── golden.py                 # Golden 计算 (numpy add)
└── verify_result.py          # 精度验证 (fp16: rtol=1e-3, atol=1e-3)
CMakeLists.txt                # 构建配置
run.sh                        # 一键运行脚本
RESULT.md                     # 本文件
```
