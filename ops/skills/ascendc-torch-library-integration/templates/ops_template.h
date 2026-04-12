#ifndef OPS_H
#define OPS_H

#include <torch/extension.h>

// _host 后缀区分 C++ host 函数和 _kernel 后缀的 kernel 入口
namespace ascend_kernel {

at::Tensor xxx_host(const at::Tensor& x1, const at::Tensor& x2);

} // namespace ascend_kernel

#endif // OPS_H
