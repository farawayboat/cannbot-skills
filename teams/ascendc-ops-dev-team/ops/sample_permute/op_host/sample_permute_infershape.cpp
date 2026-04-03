/*!
 * \file sample_permute_infershape.cpp
 * \brief SamplePermuteCustom shape inference
 *
 * Input [m, n] -> Output [n, m], dtype -> uint8
 */

#include "register/op_impl_registry.h"
#include "exe_graph/runtime/infer_shape_context.h"

using namespace ge;

namespace ops {

static ge::graphStatus InferShape4SamplePermuteCustom(gert::InferShapeContext* context)
{
    const gert::Shape* inputShape = context->GetInputShape(0);
    if (inputShape == nullptr) {
        return ge::GRAPH_FAILED;
    }

    // Must be 2D
    int64_t ndim = inputShape->GetDimNum();
    if (ndim != 2) {
        return ge::GRAPH_FAILED;
    }

    int64_t m = inputShape->GetDim(0);
    int64_t n = inputShape->GetDim(1);

    // output y: shape [n, m] (transposed)
    gert::Shape* outputShape = context->GetOutputShape(0);
    if (outputShape == nullptr) {
        return ge::GRAPH_FAILED;
    }
    outputShape->SetDimNum(2);
    outputShape->SetDim(0, n);
    outputShape->SetDim(1, m);

    return ge::GRAPH_SUCCESS;
}

IMPL_OP_INFERSHAPE(SamplePermuteCustom).InferShape(InferShape4SamplePermuteCustom);

} // namespace ops
