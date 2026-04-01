#ifndef __ADD_RMS_NORM_TILING_KEY_H__
#define __ADD_RMS_NORM_TILING_KEY_H__

#include "ascendc/host_api/tiling/template_argument.h"

// Iteration 2: fp16 dtype with both full-load (NEED_CHUNK=0) and chunked (NEED_CHUNK=1) modes.
// Additional dtypes (bf16, fp32) will be added in iteration 3.
ASCENDC_TPL_ARGS_DECL(AddRmsNormCustom,
    ASCENDC_TPL_DATATYPE_DECL(D_T_X, C_DT_FLOAT16, ASCENDC_TPL_INPUT(0)),
    ASCENDC_TPL_UINT_DECL(NEED_CHUNK, 8, ASCENDC_TPL_UI_LIST, 0, 1)
);

ASCENDC_TPL_SEL(
    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DATATYPE_SEL(D_T_X, C_DT_FLOAT16),
        ASCENDC_TPL_UINT_SEL(NEED_CHUNK, ASCENDC_TPL_UI_LIST, 0, 1)
    ),
);

#endif // __ADD_RMS_NORM_TILING_KEY_H__
