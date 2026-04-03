# Implementer Module: Foreach 模式模板

> 条件加载模块。加载条件：`category` 为 foreach
> 前提：已读取 agents/ascendc-fusion-ops/implementer/main.md 核心部分。

## Foreach 模式模板

Foreach 算子对变长张量列表执行相同操作，核心特征：DYNAMIC ParamType、
ListTensorDesc 地址解析、数组字段 TilingData、共享 foreach_utils 库。

### Foreach 算子分类

| 类型 | 典型算子 | 输入 |
|------|---------|------|
| **一元** | foreach_abs, foreach_neg, foreach_exp | x(DYNAMIC) |
| **二元+标量** | foreach_add_scalar, foreach_mul_scalar | x(DYNAMIC) + scalar(REQUIRED) |
| **二元+标量列表** | foreach_add_scalar_list | x(DYNAMIC) + scalar_list(REQUIRED) |
| **二元+列表** | foreach_add_list, foreach_mul_list | x1(DYNAMIC) + x2(DYNAMIC) |
| **三元** | foreach_addcmul_scalar | x1, x2, x3(DYNAMIC) + scalar |

### Foreach _def.cpp 模板

```cpp
namespace ops {
class {ClassName} : public OpDef {
public:
  explicit {ClassName}(const char* name) : OpDef(name)
  {
    // 关键：使用 DYNAMIC ParamType 支持变长张量列表
    this->Input("x")
        .ParamType(DYNAMIC)          // ← 变长列表
        .DataType({ge::DT_FLOAT16, ge::DT_FLOAT, ge::DT_INT32, ge::DT_BF16})
        .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND})
        .UnknownShapeFormat({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND})
        .AutoContiguous();

    // 可选：标量输入（REQUIRED，非 DYNAMIC）
    // this->Input("scalar")
    //     .ParamType(REQUIRED)
    //     .DataType({ge::DT_FLOAT16, ge::DT_FLOAT, ge::DT_INT32, ge::DT_FLOAT})
    //     .AutoContiguous();

    // 可选：第二个张量列表（DYNAMIC，与 x 等长）
    // this->Input("x2")
    //     .ParamType(DYNAMIC)
    //     .DataType({...same as x...})
    //     .AutoContiguous();

    this->Output("y")
        .ParamType(DYNAMIC)          // ← 输出也是变长列表
        .DataType({ge::DT_FLOAT16, ge::DT_FLOAT, ge::DT_INT32, ge::DT_BF16})
        .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND})
        .UnknownShapeFormat({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});

    OpAICoreConfig regbaseCfg;
    // ... 同上但可能 dtype 列表不同
    regbaseCfg.ExtendCfgInfo("opFile.value", "{op_name}_apt");
    this->AICore().AddConfig("ascend950", regbaseCfg);
    this->AICore().AddConfig("ascend910b");
  }
};
OP_ADD({ClassName});
} // namespace ops
```

**DYNAMIC ParamType 规则：**
- 至少一个输入必须为 DYNAMIC（主张量列表）
- 所有 DYNAMIC 输入的列表长度必须相同（框架强制）
- 标量/标量列表输入为 REQUIRED
- 输出的 DYNAMIC 长度与输入 DYNAMIC 匹配

### Foreach TilingData 模板（数组字段）

```cpp
// 所有 foreach 算子共享此结构（来自 foreach_utils）
#define MAX_TENSOR_CONT 50    // 最多 50 个张量
#define MAX_CORE_CONT   80    // 最多 80 个核

BEGIN_TILING_DATA_DEF(ForeachSoloTilingDataRegbase)
    TILING_DATA_FIELD_DEF(uint32_t, inputsTensorUbSize);   // 单张量 UB 分配

    // 每个张量的元素数
    TILING_DATA_FIELD_DEF_ARR(int64_t, MAX_TENSOR_CONT, tensorDataCountList);

    // 每个核分配的张量范围
    TILING_DATA_FIELD_DEF_ARR(uint16_t, MAX_CORE_CONT, tensorStartList);
    TILING_DATA_FIELD_DEF_ARR(uint16_t, MAX_CORE_CONT, tensorEndList);

    // 部分张量的偏移量（张量跨核时）
    TILING_DATA_FIELD_DEF_ARR(int64_t, MAX_CORE_CONT, tensorStartOffsetList);
    TILING_DATA_FIELD_DEF_ARR(int64_t, MAX_CORE_CONT, tensorEndOffsetList);
END_TILING_DATA_DEF;
```

**Tiling 阶段动态发现张量数量：**
```cpp
// 遍历 DYNAMIC 输入直到返回 nullptr
uint32_t totalTensorCount = 0;
int64_t totalDataCount = 0;
for (uint32_t i = 0; i < MAX_TENSOR_CONT; i++) {
    auto srcTensor = tilingContext->GetDynamicInputTensor(0, i);
    if (srcTensor == nullptr) break;
    tensorDataCountList[i] = srcTensor->GetStorageShape().GetShapeSize();
    totalDataCount += tensorDataCountList[i];
    totalTensorCount++;
}

// 将张量分配给各核
// 目标：每个核处理大致相等的元素总数
int64_t elementsPerCore = totalDataCount / coreNum;
// ... 计算 tensorStartList, tensorEndList, 偏移量
```

### Foreach Kernel 模板

**入口文件（APT）：**
```cpp
// {op_name}_apt.cpp
extern "C" __global__ __aicore__ void {op_name}(
    GM_ADDR inputs, GM_ADDR outputs,
    GM_ADDR workspace, GM_ADDR tiling) {
    TPipe pipeOp;
    if (TILING_KEY_IS(FOREACH_TILING_KEY_HALF)) {
        {OpName}Impl<half>(inputs, outputs, workspace, tiling, &pipeOp);
    } else if (TILING_KEY_IS(FOREACH_TILING_KEY_FLOAT)) {
        {OpName}Impl<float>(inputs, outputs, workspace, tiling, &pipeOp);
    } else if (TILING_KEY_IS(FOREACH_TILING_KEY_BF16)) {
        {OpName}Impl<bfloat16_t>(inputs, outputs, workspace, tiling, &pipeOp);
    }
    pipeOp.Destroy();
}
```

**核心处理循环（双层循环）：**
```cpp
// 继承自 ForeachRegbaseUnary / ForeachRegbaseBinary
__aicore__ inline void Process() {
    uint16_t tensorStart = tilingData_.tensorStartList[blockIdx];
    uint16_t tensorEnd = tilingData_.tensorEndList[blockIdx];
    int64_t startOffset = tilingData_.tensorStartOffsetList[blockIdx];
    int64_t endOffset = tilingData_.tensorEndOffsetList[blockIdx];

    // 外层循环：遍历分配给本核的张量
    for (uint16_t i = tensorStart; i <= tensorEnd; i++) {
        int64_t cursorStart = (i == tensorStart) ? startOffset : 0;
        int64_t cursorEnd = (i == tensorEnd) ? endOffset
                          : tilingData_.tensorDataCountList[i] - 1;
        int64_t dataCount = cursorEnd - cursorStart + 1;

        // 设置 GM 指针到第 i 个张量
        inTensorGM_.SetGlobalBuffer(GetInputTensorAddr(i) + cursorStart);
        outTensorGM_.SetGlobalBuffer(GetOutputTensorAddr(i) + cursorStart);

        // 内层循环：UB 分批处理
        int64_t batches = CeilDiv(dataCount, maxDataCount_);
        for (int64_t b = 0; b < batches; b++) {
            int64_t batchSize = (b == batches - 1) ?
                (dataCount - (batches - 1) * maxDataCount_) : maxDataCount_;
            CopyIn(b, batchSize);
            Compute(batchSize);    // 子类实现具体计算
            CopyOut(b, batchSize);
        }
    }
}

// ListTensorDesc 地址解析
__aicore__ inline __gm__ T* GetInputTensorAddr(uint16_t index) {
    return inDesc_.GetTensorAddr<T>(index);  // 运行时指针间接寻址
}
```

### Foreach CMakeLists.txt 模板

```cmake
# foreach 算子必须依赖 foreach_utils
add_modules_sources(
    HOSTNAME ${OPHOST_NAME}
    MODE PRIVATE
    DIR ${CMAKE_CURRENT_SOURCE_DIR}
    OPTYPE {op_name}
    ACLNNTYPE aclnn
    DEPENDENCIES foreach_utils      # ← 必须依赖
)
```

### Foreach 实现 Checklist

- [ ] 确定算子 arity：一元/二元+标量/二元+列表/三元
- [ ] 使用 DYNAMIC ParamType 声明变长输入和输出
- [ ] 依赖 foreach_utils 库（CMakeLists.txt DEPENDENCIES）
- [ ] TilingData 使用数组字段（TILING_DATA_FIELD_DEF_ARR）
- [ ] Tiling 阶段动态发现张量数量（循环 GetDynamicInputTensor 到 nullptr）
- [ ] 核分配：按元素总数均匀分配张量给各核
- [ ] Kernel 双层循环：外层遍历张量，内层 UB 分批
- [ ] ListTensorDesc 地址解析：运行时指针间接寻址
- [ ] MAX_TENSOR_CONT=50 上限：超过 50 个张量需特殊处理
- [ ] 部分张量处理：通过 startOffset/endOffset 支持张量跨核

---
