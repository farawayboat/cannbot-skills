#ifndef __SAMPLE_PERMUTE_TILING_KEY_H__
#define __SAMPLE_PERMUTE_TILING_KEY_H__

#include "ascendc/host_api/tiling/template_argument.h"

// Iteration 1: fp32 only. bf16 will be added in iteration 2.
ASCENDC_TPL_ARGS_DECL(SamplePermuteCustom,
    ASCENDC_TPL_DATATYPE_DECL(D_T_X, C_DT_FLOAT, C_DT_BF16, ASCENDC_TPL_INPUT(0)),
    ASCENDC_TPL_UINT_DECL(NEED_CHUNK, 8, ASCENDC_TPL_UI_LIST, 0, 1)
);

ASCENDC_TPL_SEL(
    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DATATYPE_SEL(D_T_X, C_DT_FLOAT),
        ASCENDC_TPL_UINT_SEL(NEED_CHUNK, ASCENDC_TPL_UI_LIST, 0)
    ),
);

#endif // __SAMPLE_PERMUTE_TILING_KEY_H__
