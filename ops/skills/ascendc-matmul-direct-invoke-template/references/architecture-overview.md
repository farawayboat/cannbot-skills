# Matmul 分层架构总览

## 整体架构

```
┌─────────────────────────────────────────────────────────────────┐
│                         Host 层                                  │
├─────────────────────────────────────────────────────────────────┤
│  main()                                                         │
│  ├── ParseArguments(m, k, n, transA, transB)                    │
│  ├── QuantMatmulTilingSwat::GetTilingData()                     │
│  │   └─ 计算 baseM/baseN/baseK, L1 depth, scale 复用因子        │
│  ├── ACL 资源管理（内存分配、H2D 拷贝）                          │
│  └─ Kernel Launch <<<usedCoreNum, nullptr, stream>>>           │
└───────────────────────────────┬─────────────────────────────────┘
                                │ QuantMatmulTilingData
┌───────────────────────────────▼─────────────────────────────────┐
│                        Kernel 层                                 │
├─────────────────────────────────────────────────────────────────┤
│  QuantMatmulMxKernelSwat                                        │
│  ├── MakeLayoutA/B (GM Layout: ND/DN 条件化)                    │
│  ├── MakeLayoutScaleA/B (Scale Layout: AND/ADN 条件化)          │
│  ├── GM Tensor 构建 + 切片                                      │
│  └── BlockMmad 调用                                             │
└───────────────────────────────┬─────────────────────────────────┘
                                │
┌───────────────────────────────▼─────────────────────────────────┐
│                       BlockMmad 层                               │
├─────────────────────────────────────────────────────────────────┤
│  BlockMmad<DispatchPolicy, AType, LayoutA, BType, LayoutB, ...> │
│  ├── transA/transB 派生（TagToTrans<LayoutA/B>::value）         │
│  ├── GM→L1 Copy (Tensor API 自动路由)                           │
│  ├── L1→L0 Copy (L0 格式固定)                                   │
│  ├── MMAD (MmadMx, btBuffCtrl = transB)                         │
│  └── L0C→GM Copy (Fixpipe)                                      │
└───────────────────────────────┬─────────────────────────────────┘
                                │
┌───────────────────────────────▼─────────────────────────────────┐
│                         Tile 层                                  │
├─────────────────────────────────────────────────────────────────┤
│  tile_mmad_mx.h          — MMAD 指令封装                        │
│  copy_scale_gm_to_l1.h   — Scale GM→L1 拷贝                     │
│  copy_scale_l1_to_l0a.h  — ScaleA L1→L0 拷贝                    │
│  copy_scale_l1_to_l0b.h  — ScaleB L1→L0 拷贝                    │
│  pad_mx_kl1.h            — MX K 维度填充                        │
└─────────────────────────────────────────────────────────────────┘
```

## 调用栈

```
Host Launcher
  ├── QuantMatmulTilingSwat<FP8, FP8>::GetTilingData()
  │   └── DoOpTiling()
  │       ├── CalcBasicBlock()
  │       ├── OptimizeEdgeBasicBlock()
  │       ├── CalcTailBasicBlock()
  │       ├── CalcPathSpecificL1()
  │       └── BuildTilingData()
  ├── AclRtSession::Init()
  ├── aclrtMallocHost/Device()
  ├── ReadExactFile()
  ├── aclrtMemcpyAsync()  (H2D)
  ├── Kernel Launch
  │   └── QuantMatmulMxKernelSwat::operator()
  │       ├── ResetGmAddr()
  │       ├── BlockSchedulerOp::GetTileIdx()
  │       └── BlockMmad::operator()
  │           ├── GM→L1 Copy (A, B, ScaleA, ScaleB)
  │           ├── L1→L0 Copy (A, B, ScaleA, ScaleB)
  │           ├── MMAD (MmadMx)
  │           └── L0C→GM Copy (Fixpipe)
  ├── aclrtMemcpyAsync()  (D2H)
  └── verify_result.py
```

## 文件依赖

```
quant_matmul_mxfp8_swat.cpp
├── common/host_utils/common_utils.h     — 参数解析、工具函数
├── common/host_utils/io_utils.h         — 文件 IO
├── common/host_utils/acl_utils.h        — ACL 工具
├── include/kernel/quant_matmul_mx_kernel_swat.h
│   ├── include/block/quant_matmul_mx_block_mmad_swat.h
│   │   ├── include/tile/tile_mmad_mx.h
│   │   ├── include/tile/copy_scale_gm_to_l1.h
│   │   ├── include/tile/copy_scale_l1_to_l0a.h
│   │   ├── include/tile/copy_scale_l1_to_l0b.h
│   │   ├── include/tile/pad_mx_kl1.h
│   │   └── include/policy/dispatch_policy.h
│   ├── include/block/quant_matmul_mx_block_scheduler_swat.h
│   └── include/utils/quant_matmul_constant.h
├── include/tiling/quant_matmul_mx_tiling_swat.h
│   ├── include/tiling/quant_matmul_tiling_base.h
│   ├── include/tiling/quant_matmul_tiling_common.h
│   └── include/tiling/quant_matmul_tiling_data.h
└── include/utils/quant_matmul_tiling_key.h  (新增)
```

## 数据流

```
GM (Global Memory)
  │
  │  Te::Copy(GM→L1) — 自动路由: ND→Nz, DN→Nz, ND→Zn, DN→Zn
  ▼
L1 (SRAM)
  │
  │  Te::Copy(L1→L0) — 格式转换: Nz→Nz, Zn→Zn
  ▼
L0 (Register File)
  ├── L0A: A 矩阵数据 (Nz 格式)
  ├── L0B: B 矩阵数据 (Zn 格式)
  ├── L0A: ScaleA (Zz/Nn 格式)
  └── L0B: ScaleB (Nn/Zz 格式)
  │
  │  Te::Mad(MmadMx) — MMAD 计算
  ▼
L0C (累加结果, float 格式)
  │
  │  Te::Copy(L0C→GM, Fixpipe) — 写回 GM
  ▼
GM (输出, RowMajor)
```
