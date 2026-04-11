#pragma once
#include "tensorutils.h"

__aicore__ inline void test_f32mm_vec(GM_ADDR x_, GM_ADDR y_, GM_ADDR z_, GM_ADDR workspace, int m, int n, int k) {
    TPipe pipe;
    TPipe* pipe_ptr = GetTPipePtr();
    int _offset = 0;
    pipe_ptr->Reset();
    OccupyMMTE1Events();
    // END: Auto inserted buffers/events/GMTensors
    // ----- User's codes start from here -----
    LocalTensor<float> l1x = AllocateLocalTensor<TPosition::A1, float>(k * m);
    LocalTensor<float> l1y = AllocateLocalTensor<TPosition::A1, float>(k * n);

    // Auto generated code. Readability is not guaranteed.
}
