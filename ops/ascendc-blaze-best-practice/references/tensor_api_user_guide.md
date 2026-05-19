# tensor_api 使用指导手册

> **适用架构**：DAV_3510（CANN 9.0.0-beta.2）。其他架构 Routing 表与 Atom 重载可能不同，需重新核对。
>
> 来源：ops-tensor 仓 `include/tensor_api/`
> 形态：header-only，命名空间 `AscendC::Te`，统一入口 `#include "tensor_api/tensor.h"`
> **禁止**直接 include `impl/` 下任何头文件。

## 1. 核心 API 速查

### 1.1 Pointer：硬件感知内存句柄

```cpp
// 由 byteOffset 构造（最常用）
auto pA   = AscendC::Te::MakeMemPtr<AscendC::Te::Location::GM>(aGmAddr);
auto pAL1 = AscendC::Te::MakeMemPtr<Location::L1, half>(l1AOffset);   // 第二参数=元素类型
auto pL0C = AscendC::Te::MakeMemPtr<Location::L0C, float>(l0cOffset);
```

Location 取值：`GM` / `UB` / `L1` / `L0A` / `L0B` / `L0C` / `BIAS` / `FIXBUF`。第二参数若是类型，自动选择 `__gm__ T*` / `__cbuf__ T*` / `__ca__ T*` 等正确的硬件指针类型。

### 1.2 Layout：形状 + 步幅 + 标签

**推荐方式**：`MakeFrameLayout<Pattern[, Trait]>(row, col)`

| Pattern | 说明 | 典型用途 |
|---|---|---|
| `NDExtLayoutPtn` | 二维嵌套 ND，行主序（**Ext = 外层 Tensor**） | GM A/B/C 入口 |
| `DNExtLayoutPtn` | 二维嵌套 DN，列主序（**Ext = 外层 Tensor**） | 转置 GM 入口 |
| `NZLayoutPtn` | NZ 分形（FRACTAL × C0） | L1 A、L0A、L1 C 写回 |
| `ZNLayoutPtn` | ZN 分形 | L0B、L1 B（转置） |
| `ZZLayoutPtn` | ZZ 分形（FRACTAL × C0，行主） | L1 ScaleA |
| `NNLayoutPtn` | NN 分形（C0 × FRACTAL） | L1 ScaleB |
| `NDLayoutPtn` / `DNLayoutPtn` | 普通 ND/DN 行/列主序（**无 Ext = 内层 Tensor**） | UB / 通用 |

> **`Ext` 后缀含义**：Ext = "Extended/外层"，专用于 GM 这种外部内存入口；非 Ext = 内层 Tensor，用于片上 L1/L0/UB 等内部缓冲。Routing 表按 Pattern 强类型派发，GM 入口必须用 `NDExtLayoutPtn`/`DNExtLayoutPtn`，L1/L0 内部 Tensor 用对应分形或非 Ext 形式，混用会触发 `Unsupported layout pattern.` 编译错。

LayoutTrait（决定 C0 元素数）：默认 `LayoutTraitDefault<T>` 按 `32/sizeof(T)` 反推；也可直接写 `Std::Int<C0_SIZE>`。例如 `MakeFrameLayout<NZLayoutPtn, Std::Int<16>>(curM, curK)`（bf16/fp16 场景 C0=16）。

其他构造（按需选用）：手写 `MakeLayout(shape, stride)`、仅 shape 自动 stride 的 `MakeLayout(shape)`、函数对象 `FrameLayoutFormat<Pattern, Trait>{}(row, col)`。

### 1.3 LocalTensor：Engine + Layout

```cpp
auto tensor = AscendC::Te::MakeTensor(pointer, layout);  // layout 也可以是 (shape, stride) 或仅 shape
```

实例方法：

| 方法 | 含义 |
|---|---|
| `Slice(coord, shape)` | 按 (起点, 切块大小) 取子 Tensor —— 最常用 |
| `operator()(coord)` / `operator()(c0,c1,...)` | 返回子 Tensor（同形 Layout） |
| `operator[](coord)` | 元素引用 |
| `Compose(layouts...)` | 用新 Layout 重解释相同内存 |
| `SetL2CacheHint(CacheMode)` | 控制 L2 cache 策略 |

### 1.4 CopyAtom / MmadAtom

```cpp
// 搬运 atom：CopyGM2L1 / CopyL12L0A / CopyL12L0B / CopyL0C2GM / CopyL12BT / CopyUB2GM 等
auto copyGM2L1 = AscendC::Te::MakeCopy(AscendC::Te::CopyGM2L1{});

// Copy(atom, dst, src)  ← dst 在前，与 AscendC 原生 DataCopy 相反！
AscendC::Te::Copy(copyGM2L1, tensorAL1, gmBlockA);
// L0C→GM 带 FixpipeParams
AscendC::Te::Copy(MakeCopy(CopyL0C2GM{}), gmBlockC, tensorL0C, FixpipeParams{/*unitFlag=*/3});

// Mmad：Mmad(atom.with(params), dstL0C, A_L0A, B_L0B[, biasBT])
MmadParams params{curM, curN, baseK, FINAL_ACCUMULATION, /*cmatrixInitVal=*/true};
AscendC::Te::Mmad(AscendC::Te::MmadAtom<MmadTraits<MmadOperation, MmadTraitDefault>>{}.with(params),
                  tensorL0C, tensorAL0, tensorBL0);
```

## 2. 完整最小例

```cpp
#include "tensor_api/tensor.h"
using namespace AscendC::Te;

// 0. GM 入口张量
auto gmA = MakeTensor(MakeMemPtr<Location::GM>(aGmAddr), MakeFrameLayout<NDExtLayoutPtn>(M, K));
auto gmB = MakeTensor(MakeMemPtr<Location::GM>(bGmAddr), MakeFrameLayout<NDExtLayoutPtn>(K, N));
auto gmC = MakeTensor(MakeMemPtr<Location::GM>(cGmAddr), MakeFrameLayout<NDExtLayoutPtn>(M, N));

// 1. 切块
auto gmBlockA = gmA.Slice(MakeCoord(mPos, 0L),  MakeShape(curM, K));
auto gmBlockB = gmB.Slice(MakeCoord(0L,   nPos), MakeShape(K, curN));

// 2. GM→L1（A: NZ, B: ZN）
auto tensorAL1 = MakeTensor(MakeMemPtr<Location::L1, AType>(l1AOffset),
                            MakeFrameLayout<NZLayoutPtn, Std::Int<C0_SIZE>>(curM, kL1));
auto tensorBL1 = MakeTensor(MakeMemPtr<Location::L1, BType>(l1BOffset),
                            MakeFrameLayout<ZNLayoutPtn, Std::Int<C0_SIZE>>(kL1, curN));
Copy(MakeCopy(CopyGM2L1{}), tensorAL1, gmBlockA);
Copy(MakeCopy(CopyGM2L1{}), tensorBL1, gmBlockB);

// 3. L1→L0A/L0B
auto tensorAL0 = MakeTensor(MakeMemPtr<Location::L0A, AType>(l0aOffset),
                            MakeFrameLayout<NZLayoutPtn, Std::Int<C0_SIZE>>(curM, baseK));
auto tensorBL0 = MakeTensor(MakeMemPtr<Location::L0B, BType>(l0bOffset),
                            MakeFrameLayout<ZNLayoutPtn, Std::Int<C0_SIZE>>(baseK, curN));
Copy(MakeCopy(CopyL12L0A{}), tensorAL0, tensorAL1);
Copy(MakeCopy(CopyL12L0B{}), tensorBL0, tensorBL1);

// 4. MMAD
auto tensorL0C = MakeTensor(MakeMemPtr<Location::L0C, float>(l0cOffset),
                            FrameLayoutFormat<NZLayoutPtn, Std::Int<16>>{}(curM, curN));
MmadParams params{curM, curN, baseK, FINAL_ACCUMULATION, true};
Mmad(MmadAtom<MmadTraits<MmadOperation, MmadTraitDefault>>{}.with(params),
     tensorL0C, tensorAL0, tensorBL0);

// 5. L0C→GM（Fixpipe）
Copy(MakeCopy(CopyL0C2GM{}), gmBlockC, tensorL0C, FixpipeParams{/*unitFlag=*/3});
```

要点：
- **每一层级都重新构造 LocalTensor**，不要复用上一层的 Layout——不同层的 Pattern 强类型，Routing 表按它们派发
- **`Slice(coord, shape)` 是核心切块工具**，会自动夹断到原 shape
- **Copy(atom, dst, src)** —— dst 在前，与 AscendC `DataCopy` 相反
- **Mmad 维度顺序**：`Mmad(atom, dstL0C, A_L0A, B_L0B[, biasBT])`
- **同步是你的责任**：tensor_api 不接管 `SetFlag/WaitFlag`，一次完整流水仍需显式同步

## 3. 常见陷阱

| 现象 | 根因 | 处理 |
|---|---|---|
| `Unsupported layout pattern.` | Pattern 不在注册表中 | 改用 NZ/ZN/ZZ/NN/ND/DN/NDExt/DNExt 等合法 Pattern |
| `static_assert: data format not supported` | `(dstLoc, srcLoc, dstPattern, srcPattern)` 组合不存在 | 检查源/目标 Layout Pattern 是否符合所选搬运方向 |
| `#warning ... internal header file` | 直接 include 了 `impl/...` | 改用 `tensor_api/tensor.h` |
| L0C 写回全 0 | `cmatrixInitVal` 未在第一拍置 true，或 unitFlag 未设 | 第一拍清零；最后一拍用 `FINAL_ACCUMULATION` |
| 编译报 `excess elements` / `no matching function` | 常是 offset 漏乘 `sizeof(T)` | `MakeMemPtr<Location::L1, T>(offset)` 的 offset 必须是字节偏移 |
| 编译报 `BLOCK_CUBE_L0C` 相关精度错 | `BLOCK_CUBE_L0C` 用 `32/sizeof(L0CType)` 推导 → fp32 时 = 8 | dav-3510 上硬编码 `BLOCK_CUBE_L0C = 16` |
| FP4/FP8 stride 错位 | 自定义 stride 未考虑 B4/B8 底层搬运差异 | 库内部已处理；自定义 stride 务必沿用 |
