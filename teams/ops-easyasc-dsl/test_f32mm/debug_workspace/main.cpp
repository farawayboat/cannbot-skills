#include "testmacros.h"
#include "aclrtlaunch_test_f32mm.h"


int32_t main(int32_t argc, char *argv[])
{
    uint32_t blockDim = 20;
    
    // constants
    int m = 128;
    int n = 256;
    int k = 64;
    
    INIT_ACL();
    
    // Define Tensors
    DEFINE_VARIABLE(x, k*m*sizeof(float));
    DEFINE_VARIABLE(y, k*n*sizeof(float));
    DEFINE_VARIABLE(z, m*n*sizeof(float));
    DEFINE_VARIABLE(workspace, 16 * 1024 * 1024);
    
    // Copy input tensors
    COPY_VARIABLE(x);
    COPY_VARIABLE(y);
    
    // Run
    RUN_KERNEL(test_f32mm, x, y, z, workspace, m, n, k);
    
    // Write Tensors
    SYNC_STREAM();
    WRITE_VARIABLE(z);
    
    // End
    END_ACL();
    
    return 0;
}
// Auto-generated code. Readability is not guaranteed
