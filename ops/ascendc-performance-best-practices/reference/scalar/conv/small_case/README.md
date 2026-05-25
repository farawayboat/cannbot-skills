# 小 case Conv Demo (FMAP/Weight 全载 L1)

适用于 FMAP 和 Weight 能在一轮搬运中全载到 L1 的场景（"小 case"）。支持 INT8→FP16（带 per-channel scale）和 FP16→FP16 双模式，架构 DAV_3510 (Atlas A5)。

## 整体架构

```
┌──────────────────────────────────────────────────────────┐
│ Host (conv2d_small.asc)                                   │
│   constexpr kTilings[12] = { MakeConstexprOpsTiling() }  │
│   constexpr kTilingsFp16[6] = { ... }                    │
│   → 根据 caseIdx 选择 tiling                             │
│   → 传 caseIdx 到 kernel (workspace[0])                  │
│   → kernel<<<blockDim, stream>>>(...)                    │
│   → aclrtSynchronizeStream()                             │
└──────────────────────────────────────────────────────────┘
```

## 循环轴

```
LoadFmapL1()          // 全载 fmap 到 A1 (一次搬运)
LoadWeightL1()        // 全载 weight 到 B1 (一次搬运)
LoadBiasScaleL1()     // 全载 bias/scale 到 A1 高位地址

for m in [0, actualM):       // M 循环（输出空间），可选 hoL0 M-tiling
    for k in [0, kTotal):    // K 循环（cin × kh × kw）
        DoLoadAL0 / DoLoadBL0 // L1→L0, 2D/Load3D
        Mmad(...)             // Cube 矩阵乘累加
    Fixpipe / VDEQF16 → GM    // CO1→GM，INT8 带 scale 反量化，FP16 F322F16
```

## Scalar 优化要点

| 优化点 | 实现方式 |
|--------|---------|
| 固定循环轴 | 仅 M→K 两层循环，无 group/batch/N 维度内的 tiling 循环 |
| FMAP/Weight 全载 | `LoadFmapL1()` + `LoadWeightL1()` 在 Process 开头一次性完成，后续不再搬运 |
| 去除高层抽象 | 无 Queue/TBuffer/Tpipe，全程 SetFlag/WaitFlag + LocalTensor |
| TilingData 常量化 | 12 + 6 组 case 全部 `constexpr` 数组，编译期选定 |
| M-tiling (可选) | `hoL0` 分 chunk 执行 Mmad→Fixpipe，解决 Fixpipe 标量量化限制 |

## 同步模型

```
M-loop 内:
  SetFlag<M_MTE1>(0)          // 允许 MTE1 开始搬运 L0 buffer0
  for k-loop:
    WaitFlag<M_MTE1>(ev)      // 等 MTE1 搬完当前 buffer
    DoLoadAL0/DoLoadBL0       // L1→L0
    SetFlag<MTE1_M>(ev)       // 通知 Cube 数据就绪
    WaitFlag<MTE1_M>(ev)      // 等 MTE1 确认完成
    Mmad(...)                 // Cube 计算
    SetFlag<M_MTE1>(ev)       // 释放 buffer 给下一轮 MTE1
  SetFlag<M_FIX>(...)         // Cube 完成，通知 Fixpipe
  WaitFlag<M_FIX>(...)        // 等 Fixpipe 读完
  DoCopyOut(...)              // CO1→GM
  SetFlag<FIX_M>(...)         // Fixpipe 完成，下一 M chunk 可复用 cl0
```

## 多 case 编译期切换

```cpp
// Host 侧：caseIdx 通过 workspace[0] 传给 kernel
wkGm.SetGlobalBuffer(workspace, 1);
uint32_t caseIdx = wkGm.GetValue(0);

// 编译期分发：每个 case 模板实例化为独立代码路径
switch (caseIdx) {
    case 0: RunCase<0>(...); break;  // 各自的 constexpr tiling
    case 1: RunCase<1>(...); break;
    ...
}
```

## 编译要点

```cmake
project(conv2d_small LANGUAGES ASC CXX)
add_executable(conv2d_small conv2d_small.asc op_host/conv2d_tiling.cpp)
target_compile_options(conv2d_small PRIVATE -npu-arch=dav-3510)
target_link_libraries(conv2d_small PRIVATE intf_pub ascendc_runtime ascendcl tiling_api ...)
```

## 文件说明

| 文件 | 内容 |
|------|------|
| `conv2d_small.asc` | Host main + INT8/FP16 双 kernel 入口 + RunCase 模板分发 |
| `op_host/conv2d_tiling.h` | 12 INT8 + 6 FP16 case 参数 + `MakeConstexprOpsTiling()` |
| `op_host/conv2d_tiling_data.h` | 旧版 tiling 结构体（轻量） |
| `op_host/conv2d_ops_tiling.h` | `Conv2DOpsTiling` 结构体（对齐 ops-nn 布局） |
| `op_host/conv2d_tiling.cpp` | 运行时 tiling stub |
| `op_kernel/conv2d_kernel.h` | Kernel 实现：LoadFmapL1/LoadWeightL1/LoadBiasScaleL1 → M-K double loop |
| `data_utils.h` | 文件读写辅助 |
