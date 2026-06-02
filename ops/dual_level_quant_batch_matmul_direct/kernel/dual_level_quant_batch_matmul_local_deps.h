/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software, you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 */

/*!
 * \file dual_level_quant_batch_matmul_local_deps.h
 * \brief SDK includes + minimal utility wrappers for <<<>>> direct invoke mode.
 *
 * This file centralizes all SDK dependencies so that kernel implementation headers
 * only need to include this single entry point.
 */

#pragma once

// ── SDK core ──
#if ASC_DEVKIT_MAJOR >= 9
#include "kernel_basic_intf.h"
#include "kernel_macros.h"
#else
#include "kernel_operator.h"
#endif
#include "kernel_cube_intf.h"
#include "lib/matmul_intf.h"

// ── Ops::Base utilities ──
// The original kernel uses Ops::Base::CeilDiv / CeilAlign / FloorAlign from op_kernel/math_util.h.
// These are pure math helpers. Provide local definitions so the kernel is self-contained.
namespace Ops::Base {

template <typename T>
__aicore__ inline constexpr T CeilDiv(T a, T b)
{
    return (a + b - 1) / b;
}

template <typename T>
__aicore__ inline constexpr T CeilAlign(T a, T b)
{
    return CeilDiv(a, b) * b;
}

template <typename T>
__aicore__ inline constexpr T FloorAlign(T a, T b)
{
    return (a / b) * b;
}

} // namespace Ops::Base

// Also provide ops:: namespace (used by host tiling)
namespace ops {
using Ops::Base::CeilDiv;
using Ops::Base::CeilAlign;
using Ops::Base::FloorAlign;
} // namespace ops
