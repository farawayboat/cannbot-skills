#ifndef HEADER_ACLRTLAUNCH_SOFTMAX_V4_H
#define HEADER_ACLRTLAUNCH_SOFTMAX_V4_H
#include "acl/acl_base.h"

#ifndef ACLRT_LAUNCH_KERNEL
#define ACLRT_LAUNCH_KERNEL(kernel_func) aclrtlaunch_##kernel_func
#endif

extern "C" uint32_t aclrtlaunch_softmax_v4(uint32_t numBlocks, aclrtStream stream, void* x, void* y, int64_t totalRows, int64_t dimLength, int64_t dimLengthAlign, int64_t formerNum, int64_t formerLength, int64_t tailLength);
#endif
