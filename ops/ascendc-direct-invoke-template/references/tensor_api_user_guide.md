# tensor_api 使用指导手册

> 来源：[gitcode.com/cann/ops-tensor](https://gitcode.com/cann/ops-tensor) — `include/tensor_api/`
> 适用：CANN 9.0.0-beta.2 / Ascend950（`ascend950dt_9595`，npu_arch_3510）
> 形态：header-only，命名空间 `AscendC::Te`

---

## 1. 模块定位

`tensor_api` 是 ops-tensor 仓为算子 Kernel 端提供的**张量结构抽象基础库**：

- 把"指针 + 形状 + 步幅"这三件事统一成一个**类型化的 LocalTensor 对象**；
- 把 Cube 架构（GM ↔ L1 ↔ L0A/L0B/L0C/BT/FB ↔ UB）的搬运 / MMAD 计算抽象成**Atom + Algorithm**；
- 通过编译期模板派发自动选择 `npu_arch_3510` 的具体指令实现，开发者只需描述"从哪里搬到哪里、用什么 Layout"。

它的上层用户是 `include/blaze/`（Matmul/GMM/MC2 等矩阵乘类算子）。新写算子推荐在此基础上构建，而不是直接调用 AscendC kernel intrinsic。

---

## 2. 顶层目录与入口

```
include/tensor_api/
├── include/tensor_api/        # 对外公开 API（推荐入口）
│   ├── tensor.h               # 一站式总入口（直接 #include 它）
│   ├── tensor/{layout,local_tensor,pointer}.h
│   ├── algorithm/{copy,mmad}.h
│   ├── atom/{atom,cube_compute/mmad_atom,cube_datamove/copy_atom}.h
│   ├── arch/{arch,cube_compute/mmad_op,cube_datamove/copy_op}.h
│   └── utils/utils.h
└── impl/tensor_api/           # 私有实现，禁止直接 include
    ├── tensor/                # Layout / Tuple / Engine / Pointer 实现
    ├── atom/                  # CopyAtom / MmadAtom 实现 + 各方向 datamove
    ├── algorithm/             # Copy / Mmad 顶层模板函数
    ├── arch/                  # 架构相关：搬运路由 + MMAD 路由 + 3510 指令封装
    └── utils/                 # macro / constant / map / tuple 等基础设施
```

> **使用约定**：业务代码统一 `#include "tensor_api/tensor.h"`（或 `include/tensor_api/tensor.h`，由你的 include 根决定）。`impl/` 下任意头文件都带有 `#warning "internal header file …"`，直接引用会触发编译告警，且后续版本可能整体调整。

---

## 3. 设计模型一图流

```
                        ┌────────────────────────────────┐
                        │        LocalTensor             │
                        │        (Engine + Layout)       │
                        └────────────────────────────────┘
                              ▲                 ▲
                              │                 │
        ┌─────────────────────┘                 └─────────────────────┐
        │                                                             │
┌───────┴────────┐                                          ┌─────────┴─────────┐
│   Engine       │  = ViewEngine<Iterator>                  │      Layout       │  = Layout<Shape, Stride, Tag>
│   (内存视图)   │   - iterator: 指向 GM/L1/L0/UB 的指针    │   (形状视图)       │   Tag = (Pattern, Trait)
│                │   - cache mode                           │   Pattern: ND/NZ…  │
└───────┬────────┘                                          └─────────┬─────────┘
        │                                                             │
        │ MakeMemPtr<Location, T>(byteOffset)                          │ MakeFrameLayout / MakeLayout / MakeShape …
        │                                                             │
        ▼                                                             ▼
   底层 __gm__/__cbuf__/__ca__/__cb__/__cc__/__ubuf__/...      Tuple<Tuple<…>, Tuple<…>> (静态/动态混合)
```

`LocalTensor` 只是 `(Layout, Engine)` 的二元组包装，本身**不持有内存**。所有运算都通过：

1. `MakeMemPtr` 拿到带硬件 Location 标记的指针；
2. `MakeFrameLayout` 或手写 `MakeLayout(MakeShape..., MakeStride...)` 构造 Layout；
3. `MakeTensor(ptr, layout)` 组装成 `LocalTensor`。

---

## 4. 核心类型与构造函数

### 4.1 Pointer：硬件感知的内存句柄

```cpp
namespace AscendC::Te {

namespace Location {
    struct GM {}; struct UB {}; struct L1 {};
    struct L0A {}; struct L0B {}; struct L0C {};
    struct BIAS {}; struct FIXBUF {};
    struct INVALID {};
}

// 由 byteOffset 构造（最常用）
template <typename HardWare, typename TraitOrType, typename... Args>
auto MakeMemPtr(Args... args);

// 由已有 iterator 构造
template <typename HardWare, typename... Args>
auto MakeMemPtr(Args... args);
}
```

典型用法（来自 `blaze/kernel/kernel_qbmm_mx.h`）：

```cpp
// GM 上的 A 矩阵首址
auto pA  = AscendC::Te::MakeMemPtr<AscendC::Te::Location::GM>(aGmAddr);
// L1 上偏移 l1AOffset 处的 fp16 buffer
auto pAL1 = AscendC::Te::MakeMemPtr<Location::L1, half>(l1AOffset);
// L0C 上偏移 l0cOffset 处的 fp32 累加器
auto pL0C = AscendC::Te::MakeMemPtr<Location::L0C, float>(l0cOffset);
```

模板第二参数若是 `T`，会自动包装成 `PtrTrait<T>`；指针类型会按 `Location` 选择 `__gm__ T*` / `__cbuf__ T*` / `__ca__ T*` / `__cb__ T*` / `__cc__ T*` / `__ubuf__ T*` / …

### 4.2 Shape / Stride / Coord / Tile

它们都是 `std::tuple` 的别名（编译期与运行期混合都可以塞入）：

```cpp
auto s = MakeShape(M, K);                              // 普通 ND
auto ns = MakeShape(MakeShape(16, m_blocks),
                    MakeShape(c0,  k_blocks));         // NZ 形态嵌套 shape
auto t = MakeStride(K, Std::Int<1>{});
auto c = MakeCoord(mPos, kPos);
```

可用 `Std::Int<N>{}` 注入编译期常量（参与到模板特化、零开销路径选择）。

### 4.3 Layout：形状 + 步幅 + 标签

```cpp
template <typename Shape, typename Stride, typename Info = DefaultInfo>
struct Layout : private Std::tuple<Shape, Stride> {
    static constexpr auto rank;
    static constexpr auto depth;
    static constexpr auto size;

    Shape()/Shape<I...>();
    Stride()/Stride<I...>();
    Capacity();          // 占用元素数
    Size<I...>();        // 指定维度元素数
    Rank<I...>();
    operator()(coord);   // 坐标 → 一维 offset：Crd2Idx
};
```

构造方式有四种，按"从手工到自动化"递增：

| 方式 | 适用场景 | API |
| :--- | :--- | :--- |
| 手写 shape+stride | 完全自定义布局 | `MakeLayout(shape, stride)` |
| 仅 shape，自动算 stride（行主序/嵌套） | 普通 ND/Hierarchical | `MakeLayout(shape)` |
| 模式化构造（**推荐**） | 标准 Cube 格式 | `MakeFrameLayout<Pattern[, Trait]>(row, col)` |
| 函数对象（适合作为类成员类型） | 在结构体内保存 layout 类型 | `FrameLayoutFormat<Pattern, Trait>{}(row, col)` |

#### 支持的 LayoutPattern（`include/tensor_api/.../layout_pattern.h`）

| Pattern | 说明 | 典型出处 |
| :--- | :--- | :--- |
| `NDLayoutPtn` | 行主序 row × col | UB / 通用 |
| `DNLayoutPtn` | 列主序 row × col | 转置场景 |
| `NDExtLayoutPtn` | 二维嵌套 ND（外层 1，内层尺寸），用于 GM 矩阵入口 | GM A/B/C 入口 |
| `DNExtLayoutPtn` | 二维嵌套 DN，转置 GM 入口 | 转置矩阵的 GM 入口 |
| `NZLayoutPtn` | NZ 分形（FRACTAL × C0），cube 计算的标准 L1/L0A 输入布局 | L1 A、L0A、L1 C 写回 |
| `ZNLayoutPtn` | ZN 分形 | L0B、L1 B（转置） |
| `ZZLayoutPtn` | ZZ 分形（FRACTAL × C0，行主） | L1 上的 ScaleA |
| `NNLayoutPtn` | NN 分形（C0 × FRACTAL，要求 fp8_e8m0 且 C0=2） | L1 上的 ScaleB |
| `ScaleA{ND,DN}LayoutPtn` | per-token scale-A GM 入口 | MXFP scale 量化 |
| `ScaleB{ND,DN}LayoutPtn` | per-channel scale-B GM 入口 | MXFP scale 量化 |
| `DefaultPtn` | 默认占位 | 不显式指定时的兜底 |

#### LayoutTrait（决定 C0 元素数）

```cpp
LayoutTraitDefault<T = uint16_t, C0 = 32 / sizeof(T)>   // 默认：以 32B 反推 C0
LayoutTraitScale<T = fp8_e8m0_t, C0 = 2 / sizeof(T)>    // scale 专用
LayoutTraitFP4 <T = fp4x2_e2m1_t, C0 = 64 / sizeof(T)>  // FP4 专用
```

也可以直接写 `Std::Int<C0_SIZE>` 当作 Trait（库内部会包装成 `LayoutTraitDefault<uint16_t, C0_SIZE>`）：

```cpp
auto layoutAL0 = MakeFrameLayout<NZLayoutPtn, Std::Int<C0_SIZE>>(curM, curK);
```

### 4.4 LocalTensor：Engine + Layout

```cpp
template <typename Iterator, typename... Args>
auto MakeTensor(const Iterator& iter, const Args&... args);
```

`Args` 既可以是单个 Layout，也可以是 `Shape, Stride` 或仅 `Shape`，会依次走 `MakeLayout(args...)`。返回 `LocalTensor<TensorAttribute<ViewEngine<Iterator>, decltype(layout)>>`。

实例方法（`local_tensor_impl.h`）：

| 方法 | 含义 |
| :--- | :--- |
| `Tensor()` | 返回自身（链式 API 友好） |
| `Engine() / Data()` | 取底层 iterator |
| `Layout() / Shape() / Stride() / Size() / Capacity()` | 取 Layout 信息 |
| `operator[](coord)` | 元素引用（左/右值都支持） |
| `operator()(coord)` 或 `operator()(c0, c1, ...)` | **返回子 Tensor**（按坐标偏移 + 同形 Layout） |
| `Slice(coord, info)` | 按 (起点 coord, 切块 info) 取子 Tensor —— 算子层最常用 |
| `Compose(layouts...)` | 用新 Layout 重解释相同内存 |
| `Tile(layouts...)` | 按 Tile 粒度切分（嵌套 Layout） |
| `SetL2CacheHint(CacheMode)` | 控制 L2 cache 策略 |

`CacheMode`：`CACHE_MODE_NORMAL / DISABLE / LAST / PERSISTENT`，挂在 `Engine` 上，`Copy` 会读取该状态选择 ND2Nz 等指令的 cacheMode 字段。

---

## 5. Atom 与 Algorithm：搬运 / 计算原语

### 5.1 CopyAtom（数据搬运）

```cpp
template <typename... Args> struct CopyAtom;          // 模板特化在 atom/copy_atom_impl.h
template <typename CopyOperation>     struct CopyAtom<CopyOperation>;
template <typename... Args>           struct CopyAtom<CopyTraits<Args...>>;
```

CopyAtom 把 (CopyOperation × CopyTrait) 编译期绑定为一个零开销对象；`with(...)` 可以再叠加运行期 trait。

#### 支持的 CopyOperation（`atom/atom.h`）

```cpp
struct CopyGM2L1; struct CopyGM2UB;
struct CopyL12UB; struct CopyL12L0A; struct CopyL12L0B;
struct CopyL12FB; struct CopyL12BT;
struct CopyUB2L1; struct CopyUB2GM;
struct CopyL0C2UB;  struct CopyL0C2UBWith;
struct CopyL0C2GM;  struct CopyL0C2GMWith;
```

**搬运链路覆盖了 Cube 架构所有合法路径**：GM ↔ L1 / UB，L1 → L0A / L0B / BT / FB / UB，L0C → UB / GM（带 fixpipe）。每条路径下 `arch/datamove/<dir>/routing.h` 用 `Tensor2Tensor` 元函数依据 `(dstLocation, srcLocation, archVersion, dstLayoutPattern, srcLayoutPattern)` 派发到具体指令实现，例如：

```cpp
// gm_to_l1/routing.h
CopyGM2L1Tensor2Tensor<L1, GM, V3510, NZLayoutPtn, NDExtLayoutPtn> = CopyGmToCbufMultiND2Nz;
CopyGM2L1Tensor2Tensor<L1, GM, V3510, ZNLayoutPtn, NDExtLayoutPtn> = CopyGmToCbufMultiND2Zn;
CopyGM2L1Tensor2Tensor<L1, GM, V3510, NZLayoutPtn, NZLayoutPtn>    = CopyGmToCbufAlignV2NZ;
// …
```

### 5.2 MmadAtom（矩阵乘累加）

```cpp
template <typename... Args> struct MmadAtom;
struct MmadOperation;        // 通用 MMAD
struct MmadOpWith;           // 带 MmadParams 的 MMAD
struct MmadTraitDefault;
struct MmadTraitMX;          // MX FP（量化）下的 mmad trait
```

`MmadAtom<...>::with(MmadParams)` 把 `m/n/k/unitFlag/cmatrixInitVal` 等运行期参数拼到 atom 上；不调 `with` 时使用默认 `MmadParams{0,0,0,0,true}`。

### 5.3 顶层算法函数

```cpp
// algorithm/copy.h, algorithm/mmad.h
template <typename T, typename... Params>
void Copy(const CopyAtom<T>& atomCopy, const Params& ...params);

template <typename T, typename... Params>
void Mmad(const MmadAtom<T>& atomMad,  const Params& ...params);

template <typename... Args> auto MakeCopy(const Args& ...traits);
template <typename... Args> auto MakeMmad(const Args& ...traits);
```

签名约定：

- `Copy(atom, dstTensor, srcTensor [, fixpipeParams])` —— 当 atom 是 `CopyL0C2GM` 时，`Copy` 会消耗 `FixpipeParams` 控制 unitFlag 等；
- `Mmad(atom, dstL0C, fmL0A, filterL0B [, biasBT] [, params])` —— 是否带 bias 决定走 `MmadImpl` 的两个重载之一。

---

## 6. 一个完整最小例：MX-FP 矩阵乘的搬运 + 计算

下面整理自 `include/blaze/block/block_mmad_mx.h` 与 `include/blaze/kernel/kernel_qbmm_mx.h`，省略仓库特有的 ping-pong / fullload 分支，便于看清骨架：

```cpp
#include "tensor_api/tensor.h"

using namespace AscendC::Te;

// === 0. GM 上的 A/B/C 矩阵 ============================================
auto layoutA = MakeFrameLayout<NDExtLayoutPtn>(M, K);
auto layoutB = MakeFrameLayout<NDExtLayoutPtn>(K, N);
auto layoutC = MakeFrameLayout<NDExtLayoutPtn>(M, N);

auto gmA = MakeTensor(MakeMemPtr<Location::GM>(aGmAddr), layoutA);
auto gmB = MakeTensor(MakeMemPtr<Location::GM>(bGmAddr), layoutB);
auto gmC = MakeTensor(MakeMemPtr<Location::GM>(cGmAddr), layoutC);

// === 1. 取 (m,n) 切块 ================================================
auto gmBlockA = gmA.Slice(MakeCoord(mPos, 0L),    MakeShape(curM, K));
auto gmBlockB = gmB.Slice(MakeCoord(0L,   nPos),  MakeShape(K,    curN));
auto gmBlockC = gmC.Slice(MakeCoord(mPos, nPos),  MakeShape(curM, curN));

// === 2. GM -> L1 =====================================================
auto layoutAL1 = MakeFrameLayout<NZLayoutPtn, Std::Int<C0_SIZE>>(curM, kL1);
auto tensorAL1 = MakeTensor(MakeMemPtr<Location::L1, AType>(l1AOffset), layoutAL1);

auto layoutBL1 = MakeFrameLayout<ZNLayoutPtn, Std::Int<C0_SIZE>>(kL1, curN);
auto tensorBL1 = MakeTensor(MakeMemPtr<Location::L1, BType>(l1BOffset), layoutBL1);

auto copyGM2L1 = MakeCopy(CopyGM2L1{});
Copy(copyGM2L1, tensorAL1, gmBlockA);
Copy(copyGM2L1, tensorBL1, gmBlockB);

// === 3. L1 -> L0A/L0B ================================================
auto layoutAL0 = MakeFrameLayout<NZLayoutPtn, Std::Int<C0_SIZE>>(curM, baseK);
auto tensorAL0 = MakeTensor(MakeMemPtr<Location::L0A, AType>(l0aOffset), layoutAL0);
Copy(MakeCopy(CopyL12L0A{}), tensorAL0, tensorAL1);

auto layoutBL0 = MakeFrameLayout<ZNLayoutPtn, Std::Int<C0_SIZE>>(baseK, curN);
auto tensorBL0 = MakeTensor(MakeMemPtr<Location::L0B, BType>(l0bOffset), layoutBL0);
Copy(MakeCopy(CopyL12L0B{}), tensorBL0, tensorBL1);

// === 4. MMAD：C(L0C) += A(L0A) * B(L0B) ==============================
auto layoutL0C = FrameLayoutFormat<NZLayoutPtn, Std::Int<C0_SIZE_L0C>>{}(curM, curN);
auto tensorL0C = MakeTensor(MakeMemPtr<Location::L0C, float>(l0cOffset), layoutL0C);

MmadParams params{
    /*m=*/curM, /*n=*/curN, /*k=*/baseK,
    /*unitFlag=*/FINAL_ACCUMULATION,
    /*cmatrixInitVal=*/true /* 第一拍清零；后续累加用 false */
};
Mmad(MmadAtom<MmadTraits<MmadOperation, MmadTraitMX>>{}.with(params),
     tensorL0C, tensorAL0, tensorBL0);

// === 5. L0C -> GM (Fixpipe) ==========================================
Copy(MakeCopy(CopyL0C2GM{}), gmBlockC, tensorL0C, FixpipeParams{/*unitFlag=*/3});
```

要点：

1. **每一层级都重新构造 LocalTensor**，不要试图复用上一层的 Layout —— 不同层 (GM/L1/L0) 的 LayoutPattern 强类型，Routing 表正是按它们派发。
2. **`Slice(coord, shape)` 是核心切块工具**；`coord` 给起点，`shape` 给切块大小。库会自动夹断到原 shape 的剩余范围（见 `MakeSliceLayout`，对四维 NZ 也做正确处理）。
3. **dst 在前，src 在后**。`Copy(atom, dst, src)` 的接口与 AscendC `DataCopy` 相反，请按 `Copy(atom, dst, src)` 记忆。
4. **MMAD 维度顺序**：`Mmad(atom, dstL0C, fmA_L0A, filterB_L0B[, biasBT])`。带 bias 时插入第 4 个张量；BT 上的 bias 用 `MakeFrameLayout<NDExtLayoutPtn>(1, n)`。

---

## 7. 常用工具与编译期实用工具

`include/tensor_api/utils/utils.h` 暴露的算子级常量与运行期 trait：

```cpp
enum class CacheMode  : uint8_t { CACHE_MODE_NORMAL, CACHE_MODE_DISABLE, CACHE_MODE_LAST, CACHE_MODE_PERSISTENT };
enum class MmadType   : uint8_t { NORMAL, MX };
enum class RoundMode  : uint8_t { DEFAULT, HYBRID };
enum DualDstMode      : uint8_t { DUAL_DST_DISABLE, DUAL_DST_SPLIT_M, DUAL_DST_SPLIT_N };

struct MmadTrait     { fmOffset; kDirectionAlign; cmatrixSource; disableGemv; mmadType; };
struct MmadParams    { m; n; k; unitFlag; cmatrixInitVal; };
struct FixpipeTrait  { roundMode; enableRelu; enableChannelSplit; dualDstCtl; };
struct FixpipeParams { unitFlag; };
struct LoadDataTrait { transposed; };
struct DataCopyTrait { /* 占位 */ };
```

`utils_impl.h` 提供 `Std::Int<N>{}`、`Std::ceil_division`、`Std::ceil_align`、`TupleSize`、`SelectTuple<Is...>` 等编译期工具，频繁出现在 layout 推导里，写 Tile 工具时基本都会用到。

---

## 8. 与 AscendC 原生 API 的关系

| 关注点 | AscendC 直接调用 | tensor_api |
| :--- | :--- | :--- |
| 内存抽象 | `__gm__ T*` / `__cbuf__ T*` 等裸指针 | `MakeMemPtr<Location, T>` 自动选择类型 |
| 形状 | 手动维护 `nValue`/`dValue`/`stride` 数十个标量 | `MakeFrameLayout<Pattern>(row, col)` 一行解决 |
| 搬运 | `DataCopy` / `LoadData2DTransposeB16` / `Fixpipe` 等多个原语手选 | `Copy(MakeCopy(CopyXxx2Yyy{}), dst, src)` 由 routing 派发 |
| Mmad | `Mmad(c, a, b, m, n, k, …)` 多参数 | `Mmad(atom.with(MmadParams{…}), L0C, L0A, L0B[, BT])` |
| 同步事件 | `SetFlag/WaitFlag` —— 仍然由调用方负责 | tensor_api **不接管同步**，需自行 SetFlag/WaitFlag |

> **同步是你的责任**：tensor_api 不引入 TQue/TBuf，也不自动注入 `SetFlag/WaitFlag`。一次完整的 GM→L1→L0A→MMAD→L0C→GM 流水仍要按 AscendC 事件模型（`MTE2/MTE1/M/FIX`）显式同步。`block_mmad_mx.h` 的构造/析构函数即典型范例。

---

## 9. 编写一个使用 tensor_api 的算子的最小步骤

1. 选定算子目录 `src/<op>/`，按 README 用 `register_operator(NAME <op> ARCH_DIR arch35)` 注册。
2. 在 `<op>_kernel.cpp` 头部 `#include "tensor_api/tensor.h"` 与必要的 AscendC 头。
3. **入口张量**：用 `MakeFrameLayout<NDExtLayoutPtn>(M,N)` + `MakeMemPtr<Location::GM>(addr)` 构造 GM 上的 A/B/C/Bias。
4. **切块**：`tensor.Slice(MakeCoord(...), MakeShape(...))`。
5. **依次构造 L1 → L0 上的 LocalTensor**：每一级都搭配对应 LayoutPattern（A 通常 NZ、B 通常 ZN、Scale 走 NN/ZZ、L0C 走 NZ）。
6. **Copy / Mmad**：用 `MakeCopy(CopyXxx{})` 或 `MakeMmad(...)` 创建 atom，调用 `Copy(atom, dst, src)` / `Mmad(atom.with(params), L0C, A, B)`。
7. **同步事件**：自行使用 AscendC 的 `SetFlag/WaitFlag` 串起 MTE2/MTE1/M/FIX 流水线。
8. **L0C 写回**：`Copy(MakeCopy(CopyL0C2GM{}), gmC, tensorL0C, FixpipeParams{unitFlag})`，可选搭配 `FixpipeTrait` 启用 ReLU、Channel Split、双输出等。

---

## 10. 常见陷阱

| 现象 | 根因 | 处理 |
| :--- | :--- | :--- |
| 编译报 `Unsupported layout pattern.` | `MakeFrameLayout<X>` 中 `X` 不在 `LayoutFormatSet` 注册表里 | 改用 NZ/ZN/ZZ/NN/ND/DN/NDExt/DNExt/Scale 中合法 Pattern |
| 编译报 `static_assert: The data format is not supported.` | `CopyXxxTensor2Tensor` 表里查不到 `(dstLoc, srcLoc, dstPattern, srcPattern)` 组合 | 检查源/目标 Layout Pattern 是否符合所选搬运方向 |
| `#warning ... internal header file` | 直接 include 了 `impl/...` 私有头 | 改用 `tensor_api/tensor.h` |
| L0C 写回数据全 0 / 错误 | `MmadParams::cmatrixInitVal` 在第一拍未置 true，或没设 unitFlag | 第一次 mmad 该清零；最后一拍用 `FINAL_ACCUMULATION` unitFlag |
| FP4 / FP8 类型 stride 错位 | FP4/B4 类型在底层按 B8 搬运，需要 `srcRowStride>>1`、`dValue>>1` | 库内部已通过 `IsB4Type<type>` 处理；自定义 stride 时务必沿用 |
| L2 cache 命中差 | 未配 `CacheMode` | 在 LocalTensor 上 `SetL2CacheHint(CacheMode::CACHE_MODE_LAST)` |

---

## 11. 进一步阅读

| 主题 | 入口 |
| :--- | :--- |
| 总入口 | [`include/tensor_api/include/tensor_api/tensor.h`](https://gitcode.com/cann/ops-tensor/blob/master/include/tensor_api/include/tensor_api/tensor.h) |
| Layout 模式与 Trait | `impl/tensor_api/tensor/layout_pattern.h`、`layout_frame.h` |
| Copy/Mmad 实例 | `include/blaze/block/block_mmad_mx.h`、`include/blaze/kernel/kernel_qbmm_mx.h` |
| Blaze 高层 GEMM 引擎 | `include/blaze/README.md` |

> 该手册基于仓库快照（master，2026-04 拉取）。tensor_api 当前仅实现 `npu_arch_3510`（Ascend950），其他 SoC 的 routing 表为空特化，调用会触发 `static_assert("The data format is not supported.")`。
