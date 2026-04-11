#pragma once
#include "tensorutils.h"

__aicore__ inline void test_f32mm_cube(GM_ADDR x_, GM_ADDR y_, GM_ADDR z_, GM_ADDR workspace, int m, int n, int k) {
    TPipe pipe;
    TPipe* pipe_ptr = GetTPipePtr();
    int _offset = 0;
    SEvent<PIPE_MTE1, PIPE_MTE2, true> _tmp_sevent_valid_l1_0;
    SEvent<PIPE_MTE2, PIPE_MTE1, false> _tmp_sevent_ready_l1_0;
    DEvent<PIPE_M, PIPE_MTE1, true> _tmp_devent_valid_l0_0;
    DEvent<PIPE_MTE1, PIPE_M, false> _tmp_devent_ready_l0_0;
    SEvent<PIPE_FIX, PIPE_M, true> _tmp_sevent_valid_fix_0;
    SEvent<PIPE_M, PIPE_FIX, false> _tmp_sevent_ready_fix_0;
    GlobalTensor<float> x; x.SetGlobalBuffer((__gm__ float*) x_);
    GlobalTensor<float> y; y.SetGlobalBuffer((__gm__ float*) y_);
    GlobalTensor<float> z; z.SetGlobalBuffer((__gm__ float*) z_);
    DBuff<half, TPosition::A2> _l0a; _l0a.Init(128 * 128);
    DBuff<half, TPosition::B2> _l0b; _l0b.Init(128 * 128);
    int _l0acnt = 0;
    int _l0bcnt = 0;
    pipe_ptr->Reset();
    OccupyMMTE1Events();
    // END: Auto inserted buffers/events/GMTensors
    // ----- User's codes start from here -----
    LocalTensor<float> l1x = AllocateLocalTensor<TPosition::A1, float>(k * m);
    LocalTensor<float> l1y = AllocateLocalTensor<TPosition::A1, float>(k * n);
    LocalTensor<float> l0c = AllocateLocalTensor<TPosition::CO1, float>(m * n);
    _tmp_sevent_valid_l1_0.wait();
    GM2L1_ND2ZZ(l1x, x, k, m, m, k);
    GM2L1_ND2ZZ(l1y, y, k, n, n, k);
    _tmp_sevent_ready_l1_0.set();
    _tmp_sevent_ready_l1_0.wait();
    _tmp_sevent_valid_fix_0.wait();
    for (int _subn = 0; _subn < n; _subn += 64) {
        LocalTensor<float> _tmp_tensor_17 = _l0a.get(_l0acnt).ReinterpretCast<float>();
        LocalTensor<float> _tmp_tensor_19 = _l0b.get(_l0bcnt).ReinterpretCast<float>();
        _tmp_devent_valid_l0_0.wait();
        if (_subn == 0) {
            L0ZZ2NN(_tmp_tensor_17, l1x, k, m, k, m);
        }
        L0ZZ2ZN(_tmp_tensor_19, l1y[16*_subn], k, Min(-_subn + n, 64), k, n);
        _tmp_devent_ready_l0_0.set();
        _tmp_devent_ready_l0_0.wait();
        MMAD(l0c[_subn*m], _tmp_tensor_17, _tmp_tensor_19, m, k, Min(-_subn + n, 64), true);
        _l0bcnt = _l0bcnt + 1;
        _tmp_devent_valid_l0_0.set();
    }
    _l0acnt = _l0acnt + 1;
    _tmp_sevent_ready_fix_0.set();
    _tmp_sevent_ready_fix_0.wait();
    L0C2GM_NZ2ND(z, l0c, m, n, n, m, false);
    _tmp_sevent_valid_l1_0.set();
    _tmp_sevent_valid_fix_0.set();

    // Auto generated code. Readability is not guaranteed.
}
