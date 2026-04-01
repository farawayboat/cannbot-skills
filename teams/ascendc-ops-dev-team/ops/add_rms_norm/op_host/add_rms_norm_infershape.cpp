/*!
 * \file add_rms_norm_infershape.cpp
 * \brief AddRmsNormCustom shape inference
 */

#include "register/op_impl_registry.h"
#include "exe_graph/runtime/infer_shape_context.h"

using namespace ge;

namespace ops {

static ge::graphStatus InferShape4AddRmsNormCustom(gert::InferShapeContext* context)
{
    const gert::Shape* inputShape = context->GetInputShape(0);
    if (inputShape == nullptr) {
        return ge::GRAPH_FAILED;
    }

    // output y: same shape as x1
    gert::Shape* outputShapeY = context->GetOutputShape(0);
    if (outputShapeY == nullptr) {
        return ge::GRAPH_FAILED;
    }
    *outputShapeY = *inputShape;

    // output rstd: shape is all dims except last, i.e. [outerSize, 1]
    // For a [N, H] input, rstd is [N, 1]; for [B, S, H], rstd is [B, S, 1]
    gert::Shape* outputShapeRstd = context->GetOutputShape(1);
    if (outputShapeRstd == nullptr) {
        return ge::GRAPH_FAILED;
    }
    *outputShapeRstd = *inputShape;
    // Set last dim to 1
    int64_t ndim = outputShapeRstd->GetDimNum();
    if (ndim > 0) {
        outputShapeRstd->SetDim(ndim - 1, 1);
    }

    // output x: same shape as x1
    gert::Shape* outputShapeX = context->GetOutputShape(2);
    if (outputShapeX == nullptr) {
        return ge::GRAPH_FAILED;
    }
    *outputShapeX = *inputShape;

    return ge::GRAPH_SUCCESS;
}

IMPL_OP_INFERSHAPE(AddRmsNormCustom).InferShape(InferShape4AddRmsNormCustom);

} // namespace ops
