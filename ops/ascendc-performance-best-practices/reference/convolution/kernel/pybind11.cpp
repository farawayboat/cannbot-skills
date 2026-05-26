#include <pybind11/pybind11.h>
#include <torch/extension.h>
#include <acl/acl.h>

// Kernel declarations — compiled with -xasc, callable as regular C functions.
extern "C" void tail_kernel(uint32_t blockDim, void* l2Ctrl, void* stream,
                            uint8_t* x, uint8_t* y, uint8_t* tiling);
extern "C" void tail_kernel_naive(uint32_t blockDim, void* l2Ctrl, void* stream,
                                  uint8_t* x, uint8_t* y, uint8_t* tiling);

namespace tail_ext {

struct TailBlockTiling {
    uint32_t rows;
    uint32_t cols;
    uint32_t tileRows;
};

struct TailBlockTilingNaive {
    uint32_t paddedRows;
    uint32_t cols;
    uint32_t tileRows;
};

at::Tensor run_tail_opt(const at::Tensor& input, int32_t tileRows)
{
    TORCH_CHECK(input.dim() == 2, "input must be 2D");
    TORCH_CHECK(input.scalar_type() == at::kFloat, "input must be float32");
    TORCH_CHECK(input.is_contiguous(), "input must be contiguous");

    int32_t rows = static_cast<int32_t>(input.size(0));
    int32_t cols = static_cast<int32_t>(input.size(1));

    at::Tensor output = at::zeros_like(input);

    TailBlockTiling tiling;
    tiling.rows = static_cast<uint32_t>(rows);
    tiling.cols = static_cast<uint32_t>(cols);
    tiling.tileRows = static_cast<uint32_t>(tileRows);

    uint32_t blockDim = 1;
    aclrtStream aclStream = nullptr;
    aclrtCreateStream(&aclStream);

    void* dTiling = nullptr;
    aclrtMalloc(&dTiling, sizeof(TailBlockTiling), ACL_MEM_MALLOC_HUGE_ONLY);
    aclrtMemcpy(dTiling, sizeof(TailBlockTiling), &tiling, sizeof(TailBlockTiling), ACL_MEMCPY_HOST_TO_DEVICE);

    tail_kernel(blockDim, nullptr, aclStream,
                static_cast<uint8_t*>(input.data_ptr()),
                static_cast<uint8_t*>(output.data_ptr()),
                static_cast<uint8_t*>(dTiling));

    aclrtSynchronizeStream(aclStream);
    aclrtFree(dTiling);
    aclrtDestroyStream(aclStream);
    return output;
}

at::Tensor run_tail_naive(const at::Tensor& input, int32_t tileRows)
{
    TORCH_CHECK(input.dim() == 2, "input must be 2D");
    TORCH_CHECK(input.scalar_type() == at::kFloat, "input must be float32");
    TORCH_CHECK(input.is_contiguous(), "input must be contiguous");

    int32_t rows = static_cast<int32_t>(input.size(0));
    int32_t cols = static_cast<int32_t>(input.size(1));

    int32_t paddedRows = ((rows + tileRows - 1) / tileRows) * tileRows;

    at::Tensor paddedInput = at::zeros({paddedRows, cols}, input.options());
    paddedInput.narrow(0, 0, rows).copy_(input);

    at::Tensor output = at::zeros_like(paddedInput);

    TailBlockTilingNaive tiling;
    tiling.paddedRows = static_cast<uint32_t>(paddedRows);
    tiling.cols = static_cast<uint32_t>(cols);
    tiling.tileRows = static_cast<uint32_t>(tileRows);

    uint32_t blockDim = 1;
    aclrtStream aclStream = nullptr;
    aclrtCreateStream(&aclStream);

    void* dTiling = nullptr;
    aclrtMalloc(&dTiling, sizeof(TailBlockTilingNaive), ACL_MEM_MALLOC_HUGE_ONLY);
    aclrtMemcpy(dTiling, sizeof(TailBlockTilingNaive), &tiling, sizeof(TailBlockTilingNaive), ACL_MEMCPY_HOST_TO_DEVICE);

    tail_kernel_naive(blockDim, nullptr, aclStream,
                      static_cast<uint8_t*>(paddedInput.data_ptr()),
                      static_cast<uint8_t*>(output.data_ptr()),
                      static_cast<uint8_t*>(dTiling));

    aclrtSynchronizeStream(aclStream);
    aclrtFree(dTiling);
    aclrtDestroyStream(aclStream);
    return output.narrow(0, 0, rows);
}

}  // namespace tail_ext

PYBIND11_MODULE(_tail_ext, m)
{
    m.doc() = "Tail block handling AscendC kernel extension";
    m.def("run_tail_opt", &tail_ext::run_tail_opt,
          "Run tail-block optimized kernel on NPU",
          pybind11::arg("input"), pybind11::arg("tile_rows"));
    m.def("run_tail_naive", &tail_ext::run_tail_naive,
          "Run naive fixed-tile kernel on NPU (pads input to tile multiple)",
          pybind11::arg("input"), pybind11::arg("tile_rows"));
}
