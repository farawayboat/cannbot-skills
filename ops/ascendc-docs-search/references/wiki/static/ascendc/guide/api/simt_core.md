---
title: AscendC SIMT 核函数与同步API
ID: wiki_static_ascendc_guide_api_simt_core
tags: [ascendc, api, simt, kernel, sync, threadfence]
sources: ["raw/static/ascendc/asc-devkit/docs/api/context/asc_vf_call.md", "raw/static/ascendc/asc-devkit/docs/api/context/asc_syncthreads.md", "raw/static/ascendc/asc-devkit/docs/api/context/asc_threadfence.md"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC SIMT 核函数与同步API

SIMT（Single Instruction Multiple Threads）编程模型中，核函数定义用于启动VF子任务，同步函数用于线程间协调。每32个线程组成一个Warp，每个线程在Warp内编号为LaneId（0-31）。

## API 总览

| 接口 | 分类 | 功能 |
|------|------|------|
| asc_vf_call | 核函数定义 | 启动SIMT VF子任务，指定线程数执行SIMT核函数 |
| asc_syncthreads | 同步函数 | 等待当前thread block内所有线程执行到该位置 |
| asc_threadfence | 同步函数 | 保证不同核对同一份全局/共享内存写入操作的时序性 |

## asc_vf_call

在SIMD与SIMT混合编程场景下，启动SIMT VF（Vector Function）子任务：

```cpp
__simt_vf__ void vf_kernel(float* ptr, int len) {
    int idx = blockIdx.x * blockDim.x + threadIdx.x;
    if (idx < len) ptr[idx] *= 2.0f;
}
asc_vf_call(vf_kernel, blockDim, arg1, arg2, ...);
```

注意事项：子任务函数不能是类的成员函数，必须使用 `__simt_vf__` 修饰宏；传递参数只支持裸指针和基本数据类型。

## asc_syncthreads

等待当前 thread block 内所有线程代码都执行到该函数位置，实现 block 级别线程同步。

## asc_threadfence

保证不同核对同一份 Global Memory 或 Shared Memory 写入操作的时序性。调用后，该核在此之前对所有内存的写入操作对其他核可见。

参考文档