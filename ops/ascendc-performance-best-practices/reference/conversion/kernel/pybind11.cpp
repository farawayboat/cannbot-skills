#include <pybind11/pybind11.h>
#include <torch/extension.h>
#include <acl/acl.h>

#include "torch_npu/csrc/core/npu/NPUStream.h"

extern "C" void conversion_do(
    uint32_t blockDim,
    void* stream,
    uint8_t* x,
    uint8_t* y,
    uint8_t* tiling);

extern "C" void conversion_naive_do(
    uint32_t blockDim,
    void* stream,
    uint8_t* x,
    uint8_t* y,
    uint8_t* tiling);

namespace conversion_ext {

struct ConversionTiling {
    uint32_t rows;
    uint32_t cols;
    uint32_t tileRows;
    uint32_t batchSize;
};

static void computeTiling(ConversionTiling* tiling, int32_t rows, int32_t cols, int32_t batchSize) {
    tiling->rows = static_cast<uint32_t>(rows);
    tiling->cols = static_cast<uint32_t>(cols);
    tiling->tileRows = 1;  // 逐行处理，最大化 loopCount

    // UB 容量限制：outQueue(batchSize) + inQueue(1) 的总大小不超过 150KB
    uint32_t tileSize = cols * sizeof(float);
    uint32_t maxBatch = (150 * 1024) / tileSize;
    if (maxBatch < 1) maxBatch = 1;
    if (maxBatch > 8) maxBatch = 8;
    uint32_t requestedBatch = static_cast<uint32_t>(batchSize);
    tiling->batchSize = (requestedBatch > maxBatch) ? maxBatch : requestedBatch;
}

at::Tensor run_conversion_opt(const at::Tensor& input, int32_t batchSize)
{
    TORCH_CHECK(input.dim() == 2, "input must be 2D");
    TORCH_CHECK(input.scalar_type() == at::kFloat, "input must be float32");
    TORCH_CHECK(input.is_contiguous(), "input must be contiguous");

    int32_t rows = static_cast<int32_t>(input.size(0));
    int32_t cols = static_cast<int32_t>(input.size(1));

    at::Tensor output = at::empty_like(input);

    at::Tensor tilingCpu = at::empty(
        {static_cast<long>(sizeof(ConversionTiling))},
        at::device(at::kCPU).dtype(at::kByte));
    auto* tiling = reinterpret_cast<ConversionTiling*>(tilingCpu.data_ptr());
    computeTiling(tiling, rows, cols, batchSize);

    auto tilingNpu = tilingCpu.to(at::kPrivateUse1);

    uint32_t blockDim = 1;
    auto aclStream = c10_npu::getCurrentNPUStream().stream(false);

    conversion_do(
        blockDim,
        aclStream,
        static_cast<uint8_t*>(input.data_ptr()),
        static_cast<uint8_t*>(output.data_ptr()),
        static_cast<uint8_t*>(tilingNpu.data_ptr()));

    return output;
}

at::Tensor run_conversion_naive(const at::Tensor& input, int32_t batchSize)
{
    TORCH_CHECK(input.dim() == 2, "input must be 2D");
    TORCH_CHECK(input.scalar_type() == at::kFloat, "input must be float32");
    TORCH_CHECK(input.is_contiguous(), "input must be contiguous");

    int32_t rows = static_cast<int32_t>(input.size(0));
    int32_t cols = static_cast<int32_t>(input.size(1));

    at::Tensor output = at::empty_like(input);

    at::Tensor tilingCpu = at::empty(
        {static_cast<long>(sizeof(ConversionTiling))},
        at::device(at::kCPU).dtype(at::kByte));
    auto* tiling = reinterpret_cast<ConversionTiling*>(tilingCpu.data_ptr());
    computeTiling(tiling, rows, cols, batchSize);

    auto tilingNpu = tilingCpu.to(at::kPrivateUse1);

    uint32_t blockDim = 1;
    auto aclStream = c10_npu::getCurrentNPUStream().stream(false);

    conversion_naive_do(
        blockDim,
        aclStream,
        static_cast<uint8_t*>(input.data_ptr()),
        static_cast<uint8_t*>(output.data_ptr()),
        static_cast<uint8_t*>(tilingNpu.data_ptr()));

    return output;
}

}  // namespace conversion_ext

PYBIND11_MODULE(_conversion_ext, m)
{
    m.doc() = "Conversion batch DataCopy merge AscendC kernel extension";
    m.def("run_conversion_opt", &conversion_ext::run_conversion_opt,
          "Run batch merge optimized conversion on NPU",
          pybind11::arg("input"), pybind11::arg("batch_size"));
    m.def("run_conversion_naive", &conversion_ext::run_conversion_naive,
          "Run naive per-loop copyout conversion on NPU",
          pybind11::arg("input"), pybind11::arg("batch_size"));
}
