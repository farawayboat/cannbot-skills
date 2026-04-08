# Implementer Module: Activation membase 模式模板（ascend910b）

> 条件加载模块。加载条件：ascend910b + activation/elementwise 类算子
> 前提：已读取 agents/ascendc-fusion-ops/implementer/main.md 核心部分和 implementer/910b.md。

## Activation membase 模式模板（ascend910b）

当前 implementer 模板以 ascend950 regbase 为主。本节补充 ascend910b membase 范式模板，
适用于需要支持 910b 的 activation/elementwise 算子。

### membase vs regbase 核心差异

| 方面 | regbase (ascend950) | membase (ascend910b) |
|------|-------------------|---------------------|
| **Kernel 入口** | `_apt.cpp` + 手写/DAG 调度 | `.cpp` + `.h` 手写 pipeline |
| **Buffer 管理** | regbase: 手动 / DAG: 隐式分配 | `pipe.InitBuffer()` + TBuf 手动切分 |
| **计算流** | regbase: MicroAPI 命令式 / DAG: 声明式绑定（另见 950_dag.md） | 显式 CopyIn→Compute→CopyOut |
| **同步机制** | regbase: __VEC_SCOPE__ 自动 / DAG: 隐式 | HardEvent 显式 SetFlag/WaitFlag |
| **双缓冲** | regbase: 手动 / DAG: MemOptCfg 隐式 | pingPongFlag 手动切换 |
| **数据搬运** | regbase: DataCopy+LoadDist / DAG: Bind<Vec::CopyIn> | DataCopyPad() 直接调用 |
| **Tiling 结构** | `arch35/` 目录下 | `op_host/` 直接放置 |
| **文件命名** | `<op>_apt.cpp` + `arch35/<op>_regbase.h` 或 `_dag.h` | `<op>.cpp` + `<op>.h` |

### membase Kernel 类模板

```cpp
// op_kernel/{op_name}.h
#include "kernel_operator.h"

using namespace AscendC;

template <typename T>
class {ClassName}ND {
public:
    TPipe pipe;

    __aicore__ inline {ClassName}ND() {};
    __aicore__ inline void Init(GM_ADDR input, GM_ADDR output,
                                GM_ADDR workspace,
                                const {ClassName}TilingData* tilingData);
    __aicore__ inline void Process();

private:
    __aicore__ inline void CopyIn(int64_t offset, int64_t dataCount);
    __aicore__ inline void Compute(int64_t dataCount);
    __aicore__ inline void CopyOut(int64_t offset, int64_t dataCount);

    // UB 缓冲区
    TBuf<QuePosition::VECCALC> ubTBuf;
    LocalTensor<uint8_t> tmpTensor;

    // 工作张量（根据是否需要类型转换选择）
    LocalTensor<T> xTensor;
    LocalTensor<float> xTensorFp32;  // 中间精度

    // GM 张量
    GlobalTensor<T> inputGm;
    GlobalTensor<T> outputGm;

    // Tiling 参数
    int64_t elementNum;
    uint32_t needCoreNum;
    int32_t blockIdx;

    // 同步
    event_t eventId = EVENT_ID0;
    int32_t pingPongFlag = 0;
};
```

### membase Init() 模板

```cpp
template <typename T>
__aicore__ inline void {ClassName}ND<T>::Init(
    GM_ADDR input, GM_ADDR output, GM_ADDR workspace,
    const {ClassName}TilingData* tilingData) {
    // 1. 设置 GM 缓冲区
    inputGm.SetGlobalBuffer((__gm__ T*)input);
    outputGm.SetGlobalBuffer((__gm__ T*)output);

    // 2. 提取 tiling 参数
    elementNum = tilingData->elementNum;
    needCoreNum = tilingData->needCoreNum;

    // 3. 获取核 ID
    blockIdx = GetBlockIdx();

    // 4. 初始化 UB（通过 pipe）
    pipe.InitBuffer(ubTBuf, MAX_UB_SIZE);
    tmpTensor = ubTBuf.Get<uint8_t>();
}
```

### membase Process() 模板（双缓冲 membase）

```cpp
constexpr int32_t MAX_UB_SIZE = 192 * 1024;   // UB 总大小
constexpr int32_t PP_ELEMENT_NUM = 24 * 1024;  // 每次处理的元素数

template <typename T>
__aicore__ inline void {ClassName}ND<T>::Process() {
    if (blockIdx >= needCoreNum) return;  // 多余核退出

    // 计算本核负责的迭代次数
    int64_t totalChunks = (elementNum + PP_ELEMENT_NUM - 1) / PP_ELEMENT_NUM;
    int64_t loopNum = totalChunks / needCoreNum;
    int64_t loopRemain = totalChunks % needCoreNum;
    if (loopRemain > 0 && blockIdx < loopRemain) loopNum++;

    int64_t startOffset = loopNum * blockIdx * PP_ELEMENT_NUM;

    // 初始化同步事件
    pingPongFlag = 0;
    SetFlag<HardEvent::MTE3_MTE2>(EVENT_ID0);
    SetFlag<HardEvent::MTE3_MTE2>(EVENT_ID1);

    for (int64_t i = 0; i < loopNum; i++) {
        int64_t localOffset = i * PP_ELEMENT_NUM;
        int32_t calNum = PP_ELEMENT_NUM;
        if (i == loopNum - 1) {
            int64_t remain = elementNum % PP_ELEMENT_NUM;
            if (remain > 0) calNum = remain;
        }

        eventId = pingPongFlag ? EVENT_ID1 : EVENT_ID0;

        CopyIn(startOffset + localOffset, calNum);
        Compute(calNum);
        CopyOut(startOffset + localOffset, calNum);

        pingPongFlag = 1 - pingPongFlag;  // 切换 ping-pong
    }

    WaitFlag<HardEvent::MTE3_MTE2>(EVENT_ID0);
    WaitFlag<HardEvent::MTE3_MTE2>(EVENT_ID1);
}
```

### membase CopyIn/Compute/CopyOut 模板

```cpp
// CopyIn：GM → UB
template <typename T>
__aicore__ inline void {ClassName}ND<T>::CopyIn(int64_t offset, int64_t count) {
    // 选择 ping-pong 半区
    xTensor = pingPongFlag ?
        tmpTensor[MAX_UB_SIZE / 2].ReinterpretCast<T>() :
        tmpTensor[0].ReinterpretCast<T>();

    WaitFlag<HardEvent::MTE3_MTE2>(eventId);  // 等上一次 CopyOut 完成

    DataCopyExtParams copyParams{1, static_cast<uint32_t>(count * sizeof(T)), 0, 0, 0};
    DataCopyPadExtParams<T> padParams{false, 0, 0, 0};
    DataCopyPad(xTensor, inputGm[offset], copyParams, padParams);

    SetFlag<HardEvent::MTE2_V>(eventId);
    WaitFlag<HardEvent::MTE2_V>(eventId);

    // 需要类型转换时（half/bf16 → float）
    if constexpr (std::is_same_v<T, half> || std::is_same_v<T, bfloat16_t>) {
        xTensorFp32 = /* 从 tmpTensor 另一段获取 float 区域 */;
        Cast(xTensorFp32, xTensor, RoundMode::CAST_NONE, count);
        PipeBarrier<PIPE_V>();
    }
}

// Compute：向量计算（子类在此实现具体算法）
template <typename T>
__aicore__ inline void {ClassName}ND<T>::Compute(int64_t count) {
    // 示例：SquaredRelu = Relu(x)²
    Relu(xTensorFp32, xTensorFp32, count);
    PipeBarrier<PIPE_V>();
    Mul(xTensorFp32, xTensorFp32, xTensorFp32, count);
    PipeBarrier<PIPE_V>();
}

// CopyOut：UB → GM
template <typename T>
__aicore__ inline void {ClassName}ND<T>::CopyOut(int64_t offset, int64_t count) {
    // 需要类型转换时（float → half/bf16）
    if constexpr (std::is_same_v<T, half>) {
        Cast(xTensor, xTensorFp32, RoundMode::CAST_NONE, count);
        PipeBarrier<PIPE_V>();
    } else if constexpr (std::is_same_v<T, bfloat16_t>) {
        Cast(xTensor, xTensorFp32, RoundMode::CAST_RINT, count);
        PipeBarrier<PIPE_V>();
    }

    SetFlag<HardEvent::V_MTE3>(eventId);
    WaitFlag<HardEvent::V_MTE3>(eventId);

    DataCopyExtParams copyParams{1, static_cast<uint32_t>(count * sizeof(T)), 0, 0, 0};
    DataCopyPad(outputGm[offset], xTensor, copyParams);

    SetFlag<HardEvent::MTE3_MTE2>(eventId);  // 供下一轮 CopyIn 使用
}
```

### membase Kernel 入口模板

```cpp
// op_kernel/{op_name}.cpp
#include "{op_name}.h"

extern "C" __global__ __aicore__ void {op_name}(
    GM_ADDR input, GM_ADDR output, GM_ADDR workspace, GM_ADDR tiling) {
    GET_TILING_DATA(tilingData, tiling);

    if (TILING_KEY_IS(1)) {        // FP16
        {ClassName}ND<half> op;
        op.Init(input, output, workspace, &tilingData);
        op.Process();
    } else if (TILING_KEY_IS(2)) {  // FP32
        {ClassName}ND<float> op;
        op.Init(input, output, workspace, &tilingData);
        op.Process();
    } else if (TILING_KEY_IS(3)) {  // BF16
        {ClassName}ND<bfloat16_t> op;
        op.Init(input, output, workspace, &tilingData);
        op.Process();
    }
}
```

### membase TilingData 模板

```cpp
// op_host/{op_name}_tiling.h
#include "register/tilingdata_base.h"

namespace optiling {
struct {ClassName}CompileInfo {};

BEGIN_TILING_DATA_DEF({ClassName}TilingData)
    TILING_DATA_FIELD_DEF(int64_t, elementNum);    // 总元素数
    TILING_DATA_FIELD_DEF(uint32_t, needCoreNum);  // 使用核数
    // 复杂算子可增加：
    // TILING_DATA_FIELD_DEF(int32_t, lastDimSize);
    // TILING_DATA_FIELD_DEF(int32_t, batchSize);
    // TILING_DATA_FIELD_DEF(int32_t, algorithmMode);
END_TILING_DATA_DEF;

REGISTER_TILING_DATA_CLASS({ClassName}, {ClassName}TilingData)
} // namespace optiling
```

### membase Tiling 计算模板

```cpp
// op_host/{op_name}_tiling.cpp
#include "{op_name}_tiling.h"
#include "tiling/platform/platform_ascendc.h"

namespace optiling {
class {ClassName}Tiling {
public:
    explicit {ClassName}Tiling(gert::TilingContext* ctx) : ctx_(ctx) {}

    ge::graphStatus DoTiling() {
        // 1. 获取 dtype → 设置 TilingKey
        auto dtype = ctx_->GetInputDesc(0)->GetDataType();
        uint64_t tilingKey = 0;
        if (dtype == ge::DT_FLOAT16) tilingKey = 1;
        else if (dtype == ge::DT_FLOAT) tilingKey = 2;
        else if (dtype == ge::DT_BF16) tilingKey = 3;
        ctx_->SetTilingKey(tilingKey);

        // 2. 获取总元素数
        auto shape = ctx_->GetInputShape(0);
        int64_t totalElements = shape->GetOriginShape().GetShapeSize();

        // 3. 查询平台核数
        auto platform = platform_ascendc::PlatformAscendC(ctx_->GetPlatformInfo());
        uint32_t coreNum = platform.GetCoreNumAiv();
        uint32_t needCoreNum = std::min(coreNum,
            static_cast<uint32_t>((totalElements + PP_ELEMENT_NUM - 1) / PP_ELEMENT_NUM));
        if (needCoreNum == 0) needCoreNum = 1;

        // 4. 填充 TilingData
        tilingData_.set_elementNum(totalElements);
        tilingData_.set_needCoreNum(needCoreNum);

        // 5. 序列化
        tilingData_.SaveToBuffer(ctx_->GetRawTilingData()->GetData(),
                                  ctx_->GetRawTilingData()->GetCapacity());
        ctx_->GetRawTilingData()->SetDataSize(tilingData_.GetDataSize());

        // 6. 设置核数和 workspace
        ctx_->SetBlockDim(needCoreNum);
        size_t* ws = ctx_->GetWorkspaceSizes(1);
        ws[0] = 0;

        return ge::GRAPH_SUCCESS;
    }
private:
    gert::TilingContext* ctx_;
    {ClassName}TilingData tilingData_;
};

static ge::graphStatus Tiling{ClassName}(gert::TilingContext* ctx) {
    {ClassName}Tiling obj(ctx);
    return obj.DoTiling();
}

IMPL_OP_OPTILING({ClassName})
    .Tiling(Tiling{ClassName})
    .TilingParse<{ClassName}CompileInfo>(TilingPrepare4{ClassName});
} // namespace optiling
```

### 双平台 _def.cpp 配置模板

```cpp
// 支持 ascend910b (membase) + ascend950 (regbase) 的 _def.cpp
class {ClassName} : public OpDef {
public:
  explicit {ClassName}(const char* name) : OpDef(name) {
    this->Input("x")
        .ParamType(REQUIRED)
        .DataType({ge::DT_FLOAT16, ge::DT_BF16, ge::DT_FLOAT})...;
    this->Output("y")
        .ParamType(REQUIRED)
        .DataType({ge::DT_FLOAT16, ge::DT_BF16, ge::DT_FLOAT})...;

    // membase 平台：不需要额外 config（使用默认 kernel）
    this->AICore().AddConfig("ascend910b");
    this->AICore().AddConfig("ascend910_93");

    // regbase 平台：需要 ExtendCfgInfo 指向 _apt.cpp
    OpAICoreConfig regbaseCfg;
    regbaseCfg.DynamicCompileStaticFlag(true)
        .DynamicRankSupportFlag(true)
        .DynamicShapeSupportFlag(true)
        .ExtendCfgInfo("opFile.value", "{op_name}_apt");
    this->AICore().AddConfig("ascend950", regbaseCfg);
  }
};
```

### membase 同步事件速查表

| 事件 | 含义 | 使用场景 |
|------|------|---------|
| `MTE3_MTE2` | GM→UB 搬运完成 | CopyIn 前 Wait，CopyOut 后 Set |
| `MTE2_V` | UB 数据就绪可计算 | CopyIn 后 Set+Wait |
| `V_MTE3` | 计算完成可搬出 | CopyOut 前 Set+Wait |
| `EVENT_ID0/1` | 双缓冲事件对 | pingPongFlag 选择 |

### Activation membase 实现 Checklist

- [ ] Kernel 类使用 TPipe + TBuf<QuePosition::VECCALC> 管理 UB
- [ ] Init() 调用 pipe.InitBuffer(ubTBuf, MAX_UB_SIZE)
- [ ] Process() 实现 pingPongFlag 双缓冲
- [ ] CopyIn/CopyOut 使用 DataCopyPad + DataCopyExtParams
- [ ] 同步使用 HardEvent（MTE3_MTE2 / MTE2_V / V_MTE3）
- [ ] half/bf16 需 Cast 到 float 计算，bf16 回 Cast 用 CAST_RINT
- [ ] Kernel .cpp 用 TILING_KEY_IS 按 dtype 分发
- [ ] TilingData 使用 BEGIN/END_TILING_DATA_DEF + REGISTER_TILING_DATA_CLASS
- [ ] Tiling 类查询 GetCoreNumAiv() 确定核数
- [ ] 双平台时 _def.cpp 中 AddConfig("ascend910b") 不带 config，AddConfig("ascend950", regbaseCfg) 带 opFile

---
