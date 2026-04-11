#include "kernel_operator.h"
#include "lib/matmul_intf.h"
#include "tensorutils.h"
#include "test_f32mm_cube.h"
#include "test_f32mm_vec.h"


extern "C" __global__ __aicore__ void test_f32mm(GM_ADDR x, GM_ADDR y, GM_ADDR z, GM_ADDR workspace, int m, int n, int k) {
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIC_1_2);
    PipeBarrier<PIPE_ALL>();
    if ASCEND_IS_AIC{
        test_f32mm_cube(x, y, z, workspace, m, n, k);
    }
    if ASCEND_IS_AIV{
        test_f32mm_vec(x, y, z, workspace, m, n, k);
    }

}
