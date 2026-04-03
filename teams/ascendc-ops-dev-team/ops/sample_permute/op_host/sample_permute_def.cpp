/*!
 * \file sample_permute_def.cpp
 * \brief SamplePermuteCustom operator definition
 */
#include "register/op_def_registry.h"

namespace ops {
class SamplePermuteCustom : public OpDef {
public:
    explicit SamplePermuteCustom(const char* name) : OpDef(name)
    {
        // Iteration 1: fp32 only. bf16 will be added in iteration 2.
        this->Input("x")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT})
            .Format({ge::FORMAT_ND})
            .UnknownShapeFormat({ge::FORMAT_ND})
            .AutoContiguous();
        this->Output("y")
            .ParamType(REQUIRED)
            .DataType({ge::DT_UINT8})
            .Format({ge::FORMAT_ND})
            .UnknownShapeFormat({ge::FORMAT_ND})
            .AutoContiguous();

        OpAICoreConfig aicoreConfig910B;
        aicoreConfig910B.DynamicCompileStaticFlag(true)
            .DynamicFormatFlag(false)
            .DynamicRankSupportFlag(true)
            .DynamicShapeSupportFlag(true)
            .NeedCheckSupportFlag(false)
            .PrecisionReduceFlag(false)
            .ExtendCfgInfo("opFile.value", "sample_permute_arch32");
        this->AICore().AddConfig("ascend910b", aicoreConfig910B);
    }
};
OP_ADD(SamplePermuteCustom);
} // namespace ops
