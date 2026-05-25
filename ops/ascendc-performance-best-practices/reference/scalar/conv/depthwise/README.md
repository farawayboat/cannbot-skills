# Depthwise Conv (Group Conv) Demo

基于 `OPT_GROUP + M_MODE` 的 Depthwise Group Convolution 直接调用 demo，架构 DAV_3510 (Atlas A5)，FP16 精度。

## 整体架构

```
┌──────────────────────────────────────────────────────────┐
│ Host (conv2d_group.asc)                                   │
│   constexpr kTiling = ComputeConstexprTiling(...)         │
│   → 编译期计算所有 tiling 参数                            │
│   → aclrtMemcpy H2D                                       │
│   → kernel<<<blocks, stream>>>(x, f, b, y, workspace)    │
│   → aclrtSynchronizeStream()                              │
│   → aclrtMemcpy D2H                                       │
└──────────────────────────────────────────────────────────┘
```

## 循环轴

```
for group in [0, groupOpt):           // 组间循环，AIV/AIC 交替处理
    SetupGroup(g)                     // 加载本组 weight 到 L1 (fullload)
    for batch in [0, batchCount):     // batch 循环
        for m_AL1 in [0, actualM):    // 输出 M 维（ho×wo），按 AL1 tile 切
            LoadAL1(...) → L1         // fmap tile 加载到 AL1
            for n_L0 in [0, coutOpt): // N 维
                for k in [0, kTotal): // K 维（cin/groups × kh × kw）
                    LoadAL0/LoadBL0   // L1→L0, 2D/Load3D
                    Mmad(...)         // Cube 矩阵乘累加
            Fixpipe → GM              // CO1→GM, F322F16
```

## Scalar 优化要点

| 优化点 | 实现方式 |
|--------|---------|
| 固定循环轴 | group/batch/M/N/K 五层嵌套写死在 Process() 中 |
| Weight 全载 | 每组 weight 在 `SetupGroup` 阶段一次加载到 B1，全 group 复用 |
| 去除高层抽象 | 无 Queue/TBuffer/Tpipe，全程 SetFlag/WaitFlag + LocalTensor |
| TilingData 常量化 | `constexpr Conv2DTilingData kTiling`，编译期常量折叠 |

## 同步模型

AIC 侧 (Cube 计算) 和 AIV 侧 (Weight 转换) 通过 `CrossCoreSetFlag` / `CrossCoreWaitFlag` 协同：
- AIV 做 NCHW→NZ weight 转换后，通过 MTE3 搬运到 B1
- AIC 等待 AIV 完成后启动 Cube 计算循环

AIC 内部 MTE1↔Cube 通过 `SetFlag<M_MTE1>` / `WaitFlag<MTE1_M>` 做 L0 ping-pong 同步。

## 编译要点

```cmake
project(conv2d_group LANGUAGES ASC CXX)
add_executable(conv2d_group conv2d_group.asc op_host/conv2d_tiling.cpp)
target_compile_options(conv2d_group PRIVATE -npu-arch=dav-3510)
target_link_libraries(conv2d_group PRIVATE intf_pub ascendc_runtime ascendcl tiling_api ...)
```

## 文件说明

| 文件 | 内容 |
|------|------|
| `conv2d_group.asc` | Host main + kernel 入口，constexpr kTiling 声明 |
| `op_host/conv2d_tiling.h` | `ComputeConstexprTiling()` — 编译期 tiling 参数计算 |
| `op_host/conv2d_tiling_data.h` | `Conv2DTilingData`、`Conv2DParams` 结构体 |
| `op_host/conv2d_tiling.cpp` | 运行时 tiling 计算（验证/对照用） |
| `op_kernel/conv2d_group_kernel.h` | Kernel 实现，含 Init、Process、LoadAL1、ComputeL0 等 |
| `data_utils.h` | 文件读写辅助 |
