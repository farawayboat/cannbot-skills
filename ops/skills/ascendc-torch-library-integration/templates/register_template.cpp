#include <torch/extension.h>
#include <torch/library.h>
#include "ops.h"

namespace {

TORCH_LIBRARY_FRAGMENT(npu, m)
{
    m.def("xxx(Tensor x1, Tensor x2) -> Tensor");
}

TORCH_LIBRARY_IMPL(npu, PrivateUse1, m)
{
    m.impl("xxx", TORCH_FN(ascend_kernel::xxx_host));
}

} // namespace
