import importlib

import pytest
import torch

from easyasc import globvars
from easyasc.utils.comparemode import CompareMode
from easyasc.simulator.pipe_base import SimInstruction
from easyasc.simulator.pipe_v import VPipe
from easyasc.simulator.vec import Vec
from easyasc.utils.Tensor import Tensor
from easyasc.utils.instruction import Instruction


def _linear_view_from_pointer(tensor: torch.Tensor) -> torch.Tensor:
    elem_size = int(tensor.element_size())
    if elem_size <= 0:
        raise ValueError(f"tensor element size must be positive, got: {elem_size}")
    storage_elems = int(tensor.untyped_storage().nbytes()) // elem_size
    available = storage_elems - int(tensor.storage_offset())
    if available < 0:
        raise MemoryError(
            "tensor storage offset exceeds storage capacity: "
            f"offset={int(tensor.storage_offset())}, storage_elems={storage_elems}"
        )
    return tensor.as_strided((available,), (1,), storage_offset=int(tensor.storage_offset()))


class _GlobalContextGuard:
    def __enter__(self) -> None:
        self._saved_active_micro = globvars.active_micro
        self._saved_active_kernel = globvars.active_kernel
        self._saved_device_type = globvars.device_type
        globvars.active_micro = None
        globvars.active_kernel = None
        globvars.device_type = "b3"

    def __exit__(self, exc_type, exc, tb) -> None:
        globvars.active_micro = self._saved_active_micro
        globvars.active_kernel = self._saved_active_kernel
        globvars.device_type = self._saved_device_type


def _install_a2():
    saved_device_type = globvars.device_type
    saved_ns = globals().get("_A2_TEST")
    globals()["_A2_TEST"] = importlib.import_module("easyasc.a2")
    globvars.device_type = "b3"
    return saved_device_type, saved_ns


def _restore_a2(saved_device_type, saved_ns) -> None:
    if saved_ns is None:
        globals().pop("_A2_TEST", None)
    else:
        globals()["_A2_TEST"] = saved_ns
    globvars.device_type = saved_device_type


def _require_torch_dtype_attr(name: str):
    dtype = getattr(torch, name, None)
    if dtype is None:
        pytest.skip(f"torch does not support {name}")
    return dtype


def _default_fill_value(dtype_label: str) -> int:
    return 0 if dtype_label.startswith("uint") else -777


def _make_unary_source(opname: str, dtype: torch.dtype, numel: int) -> torch.Tensor:
    if opname == "relu":
        values = torch.linspace(-40.0, 40.0, steps=numel, dtype=torch.float32)
        return values.to(dtype)
    if opname == "abs":
        values = torch.linspace(-80.0, 79.0, steps=numel, dtype=torch.float32)
        return values.to(dtype)
    if opname == "exp":
        values = torch.linspace(-2.0, 2.0, steps=numel, dtype=torch.float32)
        return values.to(dtype)
    if opname == "ln":
        values = torch.linspace(0.5, 8.0, steps=numel, dtype=torch.float32)
        return values.to(dtype)
    if opname == "rec":
        values = torch.linspace(0.5, 8.0, steps=numel, dtype=torch.float32)
        return values.to(dtype)
    if opname == "sqrt":
        values = torch.linspace(0.0, 81.0, steps=numel, dtype=torch.float32)
        return values.to(dtype)
    if opname == "rsqrt":
        values = torch.linspace(0.5, 81.0, steps=numel, dtype=torch.float32)
        return values.to(dtype)
    if opname == "vnot":
        if str(dtype).startswith("torch.uint"):
            return torch.arange(numel, dtype=torch.int32).to(dtype)
        return torch.arange(numel, dtype=dtype)
    raise ValueError(f"unsupported unary opname: {opname}")


def _apply_unary_reference(opname: str, src_block: torch.Tensor) -> torch.Tensor:
    if opname == "vnot":
        if hasattr(torch, "uint16") and src_block.dtype == torch.uint16:  # type: ignore[attr-defined]
            return torch.bitwise_not(src_block.view(torch.int16)).view(torch.uint16)  # type: ignore[attr-defined]
        return torch.bitwise_not(src_block)
    compute = src_block.to(torch.float32 if src_block.dtype in (torch.float16, torch.bfloat16) else src_block.dtype)
    if opname == "relu":
        out = torch.clamp_min(compute, 0)
    elif opname == "abs":
        out = torch.abs(compute)
    elif opname == "exp":
        out = torch.exp(compute)
    elif opname == "ln":
        out = torch.log(compute)
    elif opname == "rec":
        out = torch.reciprocal(compute)
    elif opname == "sqrt":
        out = torch.sqrt(compute)
    elif opname == "rsqrt":
        out = torch.rsqrt(compute)
    else:
        raise ValueError(f"unsupported unary opname: {opname}")
    return out.to(src_block.dtype)


def _reference_unary_layout(
    opname: str,
    src: torch.Tensor,
    dst: torch.Tensor,
    repeat: int,
    dst_blk_stride: int,
    src_blk_stride: int,
    dst_rep_stride: int,
    src_rep_stride: int,
) -> torch.Tensor:
    out = dst.clone()
    elems_per_block = 32 // int(src.element_size())
    for rep in range(repeat):
        src_rep_base = rep * src_rep_stride * elems_per_block
        dst_rep_base = rep * dst_rep_stride * elems_per_block
        for blk in range(8):
            src_begin = src_rep_base + blk * src_blk_stride * elems_per_block
            dst_begin = dst_rep_base + blk * dst_blk_stride * elems_per_block
            out[dst_begin : dst_begin + elems_per_block] = _apply_unary_reference(
                opname,
                src[src_begin : src_begin + elems_per_block],
            )
    return out


def _make_binary_inputs(opname: str, dtype: torch.dtype, numel: int) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
    if dtype.is_floating_point:
        src1 = torch.linspace(-32.0, 63.0, steps=numel, dtype=torch.float32).to(dtype)
        src2 = torch.linspace(1.0, 17.0, steps=numel, dtype=torch.float32).to(dtype)
        dst = torch.linspace(-5.0, 7.0, steps=numel, dtype=torch.float32).to(dtype)
        if opname == "div":
            src2 = torch.linspace(0.5, 17.5, steps=numel, dtype=torch.float32).to(dtype)
        return src1, src2, dst
    base = torch.arange(numel, dtype=torch.int32)
    src1 = base.to(dtype)
    src2 = (base * 3 + 7).to(dtype)
    if str(dtype).startswith("torch.uint"):
        dst = (base + 11).to(dtype)
    else:
        dst = (base - 11).to(dtype)
    return src1, src2, dst


def _apply_binary_reference(
    opname: str,
    src1_block: torch.Tensor,
    src2_block: torch.Tensor,
    dst_block: torch.Tensor,
) -> torch.Tensor:
    if opname == "vand":
        return torch.bitwise_and(src1_block, src2_block)
    if opname == "vor":
        return torch.bitwise_or(src1_block, src2_block)
    compute_dtype = torch.float32 if src1_block.dtype in (torch.float16, torch.bfloat16) else src1_block.dtype
    lhs = src1_block.to(compute_dtype)
    rhs = src2_block.to(compute_dtype)
    acc = dst_block.to(compute_dtype)
    if opname == "add":
        out = lhs + rhs
    elif opname == "sub":
        out = lhs - rhs
    elif opname == "mul":
        out = lhs * rhs
    elif opname == "div":
        out = lhs / rhs
    elif opname == "vmax":
        out = torch.maximum(lhs, rhs)
    elif opname == "vmin":
        out = torch.minimum(lhs, rhs)
    elif opname == "muladddst":
        out = acc + lhs * rhs
    else:
        raise ValueError(f"unsupported binary opname: {opname}")
    return out.to(src1_block.dtype)


def _reference_binary_layout(
    opname: str,
    src1: torch.Tensor,
    src2: torch.Tensor,
    dst: torch.Tensor,
    repeat: int,
    dst_blk_stride: int,
    src1_blk_stride: int,
    src2_blk_stride: int,
    dst_rep_stride: int,
    src1_rep_stride: int,
    src2_rep_stride: int,
) -> torch.Tensor:
    out = dst.clone()
    elems_per_block = 32 // int(dst.element_size())
    for rep in range(repeat):
        src1_rep_base = rep * src1_rep_stride * elems_per_block
        src2_rep_base = rep * src2_rep_stride * elems_per_block
        dst_rep_base = rep * dst_rep_stride * elems_per_block
        for blk in range(8):
            src1_begin = src1_rep_base + blk * src1_blk_stride * elems_per_block
            src2_begin = src2_rep_base + blk * src2_blk_stride * elems_per_block
            dst_begin = dst_rep_base + blk * dst_blk_stride * elems_per_block
            out[dst_begin : dst_begin + elems_per_block] = _apply_binary_reference(
                opname,
                src1[src1_begin : src1_begin + elems_per_block],
                src2[src2_begin : src2_begin + elems_per_block],
                out[dst_begin : dst_begin + elems_per_block].clone(),
            )
    return out


def _assert_sim_vpipe_unary_stride_case(opname: str, torch_dtype: torch.dtype, dtype_label: str) -> None:
    repeat = 2
    src_blk_stride = 1
    dst_blk_stride = 2
    src_rep_stride = 10
    dst_rep_stride = 12
    total_blocks = (repeat - 1) * max(src_rep_stride, dst_rep_stride) + 7 * max(src_blk_stride, dst_blk_stride) + 1
    elems_per_block = 32 // torch.tensor([], dtype=torch_dtype).element_size()
    numel = total_blocks * elems_per_block + 16

    src = _make_unary_source(opname, torch_dtype, numel).contiguous()
    fill_value = _default_fill_value(dtype_label)
    dst = torch.full((numel,), fill_value, dtype=torch_dtype).contiguous()

    pipe = VPipe(core_idx=0, call_micro_executor=lambda instruction: None)
    inst = SimInstruction(
        opname=opname,
        args={
            "repeat": repeat,
            "dst_blk_stride": dst_blk_stride,
            "src_blk_stride": src_blk_stride,
            "dst_rep_stride": dst_rep_stride,
            "src_rep_stride": src_rep_stride,
        },
        tensors={
            "dst": _linear_view_from_pointer(dst),
            "src": _linear_view_from_pointer(src),
        },
        tensor_dtypes={"dst": dtype_label, "src": dtype_label},
    )
    pipe.execute_instruction(inst)

    expected = _reference_unary_layout(
        opname,
        src,
        torch.full((numel,), fill_value, dtype=torch_dtype),
        repeat,
        dst_blk_stride,
        src_blk_stride,
        dst_rep_stride,
        src_rep_stride,
    )
    if torch_dtype.is_floating_point:
        torch.testing.assert_close(dst, expected, rtol=1e-5, atol=1e-5)
    else:
        torch.testing.assert_close(dst, expected, rtol=0.0, atol=0.0)


def _assert_sim_vpipe_binary_stride_case(opname: str, torch_dtype: torch.dtype, dtype_label: str) -> None:
    repeat = 2
    dst_blk_stride = 2
    src1_blk_stride = 1
    src2_blk_stride = 3
    dst_rep_stride = 12
    src1_rep_stride = 10
    src2_rep_stride = 14
    total_blocks = (repeat - 1) * 14 + 7 * 3 + 1
    elems_per_block = 32 // torch.tensor([], dtype=torch_dtype).element_size()
    numel = total_blocks * elems_per_block + 16

    src1, src2, dst = _make_binary_inputs(opname, torch_dtype, numel)
    pipe = VPipe(core_idx=0, call_micro_executor=lambda instruction: None)
    inst = SimInstruction(
        opname=opname,
        args={
            "repeat": repeat,
            "dst_blk_stride": dst_blk_stride,
            "src1_blk_stride": src1_blk_stride,
            "src2_blk_stride": src2_blk_stride,
            "dst_rep_stride": dst_rep_stride,
            "src1_rep_stride": src1_rep_stride,
            "src2_rep_stride": src2_rep_stride,
        },
        tensors={
            "dst": _linear_view_from_pointer(dst),
            "src1": _linear_view_from_pointer(src1),
            "src2": _linear_view_from_pointer(src2),
        },
        tensor_dtypes={"dst": dtype_label, "src1": dtype_label, "src2": dtype_label},
    )
    pipe.execute_instruction(inst)

    expected = _reference_binary_layout(
        opname,
        src1,
        src2,
        _make_binary_inputs(opname, torch_dtype, numel)[2],
        repeat,
        dst_blk_stride,
        src1_blk_stride,
        src2_blk_stride,
        dst_rep_stride,
        src1_rep_stride,
        src2_rep_stride,
    )
    if torch_dtype.is_floating_point:
        torch.testing.assert_close(dst, expected, rtol=1e-5, atol=1e-5)
    else:
        torch.testing.assert_close(dst, expected, rtol=0.0, atol=0.0)


def _assert_sim_vpipe_dup_stride_case(torch_dtype: torch.dtype, dtype_label: str, value) -> None:
    repeat = 2
    dst_blk_stride = 2
    dst_rep_stride = 12
    total_blocks = (repeat - 1) * dst_rep_stride + 7 * dst_blk_stride + 1
    elems_per_block = 32 // torch.tensor([], dtype=torch_dtype).element_size()
    numel = total_blocks * elems_per_block + 16
    fill_value = _default_fill_value(dtype_label)
    dst = torch.full((numel,), fill_value, dtype=torch_dtype).contiguous()

    pipe = VPipe(core_idx=0, call_micro_executor=lambda instruction: None)
    inst = SimInstruction(
        opname="dup",
        args={
            "src": value,
            "repeat": repeat,
            "dst_blk_stride": dst_blk_stride,
            "dst_rep_stride": dst_rep_stride,
        },
        tensors={
            "dst": _linear_view_from_pointer(dst),
        },
        tensor_dtypes={"dst": dtype_label},
    )
    pipe.execute_instruction(inst)

    expected = _reference_dup_layout(
        torch.full((numel,), fill_value, dtype=torch_dtype),
        value,
        repeat,
        dst_blk_stride,
        dst_rep_stride,
    )
    if torch_dtype.is_floating_point:
        torch.testing.assert_close(dst, expected, rtol=1e-5, atol=1e-5)
    else:
        torch.testing.assert_close(dst, expected, rtol=0.0, atol=0.0)


def _make_unary_scalar_inputs(
    opname: str, dtype: torch.dtype, numel: int
) -> tuple[torch.Tensor, torch.Tensor, float | int]:
    if dtype.is_floating_point:
        src = torch.linspace(-24.0, 39.0, steps=numel, dtype=torch.float32).to(dtype)
        dst = torch.linspace(-3.0, 5.0, steps=numel, dtype=torch.float32).to(dtype)
        if opname == "adds":
            return src, dst, 1.5
        if opname == "muls":
            return src, dst, 0.5
        if opname == "vmaxs":
            return src, dst, -2.0
        if opname == "vmins":
            return src, dst, 4.0
        if opname == "lrelu":
            return src, dst, 0.1
        if opname == "axpy":
            return src, dst, 0.25
    else:
        src = torch.arange(numel, dtype=dtype) - 20
        dst = torch.arange(numel, dtype=dtype) + 11
        if opname == "adds":
            return src, dst, 3
        if opname == "muls":
            return src, dst, 2
        if opname == "vmaxs":
            return src, dst, -5
        if opname == "vmins":
            return src, dst, 9
    raise ValueError(f"unsupported unary-scalar opname/dtype: {opname}/{dtype}")


def _apply_unary_scalar_reference(
    opname: str,
    src_block: torch.Tensor,
    dst_block: torch.Tensor,
    value: float | int,
) -> torch.Tensor:
    compute_dtype = torch.float32 if src_block.dtype in (torch.float16, torch.bfloat16) else src_block.dtype
    src_value = src_block.to(compute_dtype)
    scalar = torch.tensor(value, dtype=compute_dtype, device=src_block.device)
    acc = dst_block.to(compute_dtype)
    if opname == "adds":
        out = src_value + scalar
    elif opname == "muls":
        out = src_value * scalar
    elif opname == "vmaxs":
        out = torch.maximum(src_value, scalar)
    elif opname == "vmins":
        out = torch.minimum(src_value, scalar)
    elif opname == "lrelu":
        out = torch.where(src_value > 0, src_value, src_value * scalar)
    elif opname == "axpy":
        out = acc + src_value * scalar
    else:
        raise ValueError(f"unsupported unary-scalar opname: {opname}")
    return out.to(src_block.dtype)


def _reference_unary_scalar_layout(
    opname: str,
    src: torch.Tensor,
    dst: torch.Tensor,
    value: float | int,
    repeat: int,
    dst_blk_stride: int,
    src_blk_stride: int,
    dst_rep_stride: int,
    src_rep_stride: int,
) -> torch.Tensor:
    out = dst.clone()
    elems_per_block = 32 // int(dst.element_size())
    for rep in range(repeat):
        src_rep_base = rep * src_rep_stride * elems_per_block
        dst_rep_base = rep * dst_rep_stride * elems_per_block
        for blk in range(8):
            src_begin = src_rep_base + blk * src_blk_stride * elems_per_block
            dst_begin = dst_rep_base + blk * dst_blk_stride * elems_per_block
            out[dst_begin : dst_begin + elems_per_block] = _apply_unary_scalar_reference(
                opname,
                src[src_begin : src_begin + elems_per_block],
                out[dst_begin : dst_begin + elems_per_block].clone(),
                value,
            )
    return out


def _reference_dup_layout(
    dst: torch.Tensor,
    value: float | int,
    repeat: int,
    dst_blk_stride: int,
    dst_rep_stride: int,
) -> torch.Tensor:
    out = dst.clone()
    elems_per_block = 32 // int(dst.element_size())
    fill = torch.tensor(value, dtype=dst.dtype).item()
    for rep in range(repeat):
        dst_rep_base = rep * dst_rep_stride * elems_per_block
        for blk in range(8):
            dst_begin = dst_rep_base + blk * dst_blk_stride * elems_per_block
            out[dst_begin : dst_begin + elems_per_block].fill_(fill)
    return out


def _reference_brcb_layout(
    dst: torch.Tensor,
    src: torch.Tensor,
    repeat: int,
    dst_blk_stride: int,
    dst_rep_stride: int,
) -> torch.Tensor:
    out = dst.clone()
    elems_per_block = 32 // int(dst.element_size())
    for rep in range(repeat):
        src_rep_base = rep * 8
        dst_rep_base = rep * dst_rep_stride * elems_per_block
        for blk in range(8):
            dst_begin = dst_rep_base + blk * dst_blk_stride * elems_per_block
            fill = torch.tensor(src[src_rep_base + blk].item(), dtype=dst.dtype).item()
            out[dst_begin : dst_begin + elems_per_block].fill_(fill)
    return out


def _reference_cast_layout(
    dst: torch.Tensor,
    src: torch.Tensor,
    repeat: int,
    dst_rep_stride: int,
    src_rep_stride: int,
) -> torch.Tensor:
    out = dst.clone()
    dst_elem_size = int(dst.element_size())
    src_elem_size = int(src.element_size())
    dst_c0 = 32 // dst_elem_size
    src_c0 = 32 // src_elem_size
    elems_per_repeat_dst = dst_rep_stride * dst_c0
    elems_per_repeat_src = src_rep_stride * src_c0
    logical_elem_size = max(dst_elem_size, src_elem_size)
    logical_elems_per_repeat = elems_per_repeat_dst if dst_elem_size >= src_elem_size else elems_per_repeat_src
    if elems_per_repeat_dst != logical_elems_per_repeat or elems_per_repeat_src != logical_elems_per_repeat:
        raise ValueError(
            "reference cast requires matching logical cast element count per repeat based on larger dtype size, got "
            f"logical={logical_elems_per_repeat} (elem_size={logical_elem_size}) vs dst={elems_per_repeat_dst}, src={elems_per_repeat_src}"
        )
    for rep in range(repeat):
        src_begin = rep * logical_elems_per_repeat
        dst_begin = rep * logical_elems_per_repeat
        src_chunk = src[src_begin : src_begin + logical_elems_per_repeat]
        if src.dtype == dst.dtype:
            if src_chunk.dtype.is_floating_point:
                result = torch.round(src_chunk.to(torch.float32)).to(dst.dtype)
            else:
                result = src_chunk
        else:
            result = src_chunk.to(dst.dtype)
        out[dst_begin : dst_begin + logical_elems_per_repeat] = result
    return out


def _reference_group_reduce_layout(
    opname: str,
    dst: torch.Tensor,
    src: torch.Tensor,
    repeat: int,
    dst_rep_stride: int,
    src_blk_stride: int,
    src_rep_stride: int,
) -> torch.Tensor:
    out = dst.clone()
    elems_per_block = 32 // int(src.element_size())
    compute_dtype = torch.float32 if src.dtype in (torch.float16, torch.bfloat16) else src.dtype
    for rep in range(repeat):
        src_rep_base = rep * src_rep_stride * elems_per_block
        blocks = []
        for blk in range(8):
            src_begin = src_rep_base + blk * src_blk_stride * elems_per_block
            blocks.append(src[src_begin : src_begin + elems_per_block].to(compute_dtype))
        if opname == "cmax":
            out[rep * dst_rep_stride] = torch.max(torch.cat(blocks, dim=0)).to(dst.dtype)
        elif opname == "cmin":
            out[rep * dst_rep_stride] = torch.min(torch.cat(blocks, dim=0)).to(dst.dtype)
        elif opname == "cadd":
            out[rep * dst_rep_stride] = torch.sum(torch.cat(blocks, dim=0)).to(dst.dtype)
        elif opname == "cgmax":
            dst_base = rep * dst_rep_stride * 8
            for blk, block in enumerate(blocks):
                out[dst_base + blk] = torch.max(block).to(dst.dtype)
        elif opname == "cgmin":
            dst_base = rep * dst_rep_stride * 8
            for blk, block in enumerate(blocks):
                out[dst_base + blk] = torch.min(block).to(dst.dtype)
        elif opname == "cgadd":
            dst_base = rep * dst_rep_stride * 8
            for blk, block in enumerate(blocks):
                out[dst_base + blk] = torch.sum(block).to(dst.dtype)
        elif opname == "cpadd":
            dst_base = rep * dst_rep_stride * (len(blocks) * int(blocks[0].numel()) // 2)
            flat = torch.cat(blocks, dim=0)
            pair_sum = flat.reshape(-1, 2).sum(dim=1)
            out[dst_base : dst_base + int(pair_sum.numel())] = pair_sum.to(dst.dtype)
        else:
            raise ValueError(f"unsupported group reduce opname: {opname}")
    return out


def _reference_gather_layout(
    dst: torch.Tensor,
    src: torch.Tensor,
    offset: torch.Tensor,
    start_idx: int,
    repeat: int,
    dst_rep_stride: int,
) -> torch.Tensor:
    out = dst.clone()
    elem_size = int(src.element_size())
    elems_per_block = 32 // elem_size
    elems_per_repeat = elems_per_block * 8
    for rep in range(repeat):
        dst_base = rep * dst_rep_stride * elems_per_block
        off_base = rep * elems_per_repeat
        for i in range(elems_per_repeat):
            byte_addr = start_idx + int(offset[off_base + i].item())
            src_index = byte_addr // elem_size
            out[dst_base + i] = src[src_index]
    return out


def _reference_scatter_layout(
    dst: torch.Tensor,
    src: torch.Tensor,
    offset: torch.Tensor,
    start_idx: int,
    repeat: int,
    src_rep_stride: int,
) -> torch.Tensor:
    out = dst.clone()
    elem_size = int(src.element_size())
    elems_per_block = 32 // elem_size
    elems_per_repeat = elems_per_block * 8
    for rep in range(repeat):
        src_base = rep * src_rep_stride * elems_per_block
        off_base = rep * elems_per_repeat
        for i in range(elems_per_repeat):
            byte_addr = start_idx + int(offset[off_base + i].item())
            dst_index = byte_addr // elem_size
            out[dst_index] = src[src_base + i]
    return out


def _apply_compare_reference(lhs: torch.Tensor, rhs: torch.Tensor, mode_name: str) -> torch.Tensor:
    if mode_name == "LT":
        return lhs < rhs
    if mode_name == "LE":
        return lhs <= rhs
    if mode_name == "GT":
        return lhs > rhs
    if mode_name == "GE":
        return lhs >= rhs
    if mode_name == "EQ":
        return lhs == rhs
    if mode_name == "NE":
        return lhs != rhs
    raise ValueError(f"unsupported compare mode: {mode_name}")


def _reference_compare_layout(
    dst: torch.Tensor,
    src1: torch.Tensor,
    src2: torch.Tensor,
    mode_name: str,
    repeat: int,
    src1_blk_stride: int,
    src2_blk_stride: int,
    src1_rep_stride: int,
    src2_rep_stride: int,
) -> torch.Tensor:
    out = dst.clone()
    elem_size = int(src1.element_size())
    elems_per_block = 32 // elem_size
    elems_per_repeat = elems_per_block * 8
    for rep in range(repeat):
        src1_base = rep * src1_rep_stride * elems_per_block
        src2_base = rep * src2_rep_stride * elems_per_block
        lhs_blocks = []
        rhs_blocks = []
        for blk in range(8):
            lhs_begin = src1_base + blk * src1_blk_stride * elems_per_block
            rhs_begin = src2_base + blk * src2_blk_stride * elems_per_block
            lhs_blocks.append(src1[lhs_begin : lhs_begin + elems_per_block])
            rhs_blocks.append(src2[rhs_begin : rhs_begin + elems_per_block])
        lhs = torch.cat(lhs_blocks, dim=0)
        rhs = torch.cat(rhs_blocks, dim=0)
        mask = _apply_compare_reference(lhs, rhs, mode_name)
        dst_base = rep * elems_per_repeat
        out[dst_base : dst_base + elems_per_repeat] = mask.to(dst.dtype)
    return out


def _reference_compare_scalar_layout(
    dst: torch.Tensor,
    src1: torch.Tensor,
    scalar: int | float,
    mode_name: str,
    repeat: int,
    src1_blk_stride: int,
    src1_rep_stride: int,
) -> torch.Tensor:
    out = dst.clone()
    elem_size = int(src1.element_size())
    elems_per_block = 32 // elem_size
    elems_per_repeat = elems_per_block * 8
    for rep in range(repeat):
        src1_base = rep * src1_rep_stride * elems_per_block
        lhs_blocks = []
        for blk in range(8):
            lhs_begin = src1_base + blk * src1_blk_stride * elems_per_block
            lhs_blocks.append(src1[lhs_begin : lhs_begin + elems_per_block])
        lhs = torch.cat(lhs_blocks, dim=0)
        rhs = torch.full(
            (int(lhs.numel()),),
            scalar,
            dtype=torch.float32 if (lhs.dtype.is_floating_point or isinstance(scalar, float)) else lhs.dtype,
        )
        lhs_cmp = lhs.to(rhs.dtype) if lhs.dtype != rhs.dtype else lhs
        mask = _apply_compare_reference(lhs_cmp, rhs, mode_name)
        dst_base = rep * elems_per_repeat
        out[dst_base : dst_base + elems_per_repeat] = mask.to(dst.dtype)
    return out


def _reference_select_layout(
    dst: torch.Tensor,
    selmask: torch.Tensor,
    src1: torch.Tensor,
    src2: torch.Tensor | int | float,
    repeat: int,
    dst_blk_stride: int,
    src1_blk_stride: int,
    src2_blk_stride: int,
    dst_rep_stride: int,
    src1_rep_stride: int,
    src2_rep_stride: int,
) -> torch.Tensor:
    out = dst.clone()
    elem_size = int(dst.element_size())
    elems_per_block = 32 // elem_size
    elems_per_repeat = elems_per_block * 8
    if bool(torch.any((selmask != 0) & (selmask != 1)).item()):
        raise ValueError("selmask only supports 0/1 values")
    for rep in range(repeat):
        mask_base = rep * elems_per_repeat
        src1_base = rep * src1_rep_stride * elems_per_block
        src2_base = rep * src2_rep_stride * elems_per_block
        dst_base = rep * dst_rep_stride * elems_per_block
        for blk in range(8):
            mask_begin = mask_base + blk * elems_per_block
            mask_block = selmask[mask_begin : mask_begin + elems_per_block].to(torch.bool)
            src1_begin = src1_base + blk * src1_blk_stride * elems_per_block
            src1_block = src1[src1_begin : src1_begin + elems_per_block]
            if isinstance(src2, torch.Tensor):
                src2_begin = src2_base + blk * src2_blk_stride * elems_per_block
                src2_block = src2[src2_begin : src2_begin + elems_per_block]
            else:
                src2_block = torch.full((elems_per_block,), src2, dtype=dst.dtype)
            dst_begin = dst_base + blk * dst_blk_stride * elems_per_block
            out[dst_begin : dst_begin + elems_per_block] = torch.where(mask_block, src1_block, src2_block.to(dst.dtype))
    return out


@pytest.mark.parametrize(
    ("opname", "torch_dtype", "dtype_label"),
    [
        ("relu", torch.float32, "float"),
        ("abs", torch.float32, "float"),
        ("exp", torch.float32, "float"),
        ("ln", torch.float32, "float"),
        ("rec", torch.float32, "float"),
        ("sqrt", torch.float32, "float"),
        ("rsqrt", torch.float32, "float"),
        ("vnot", torch.int16, "int16_t"),
    ],
)
def test_sim_vpipe_unary_ops_respect_repeat_and_strides(
    opname: str,
    torch_dtype: torch.dtype,
    dtype_label: str,
) -> None:
    _assert_sim_vpipe_unary_stride_case(opname, torch_dtype, dtype_label)


def test_sim_vpipe_vnot_supports_uint16() -> None:
    _assert_sim_vpipe_unary_stride_case("vnot", _require_torch_dtype_attr("uint16"), "uint16_t")


def test_sim_vpipe_vnot_rejects_int32_dtype() -> None:
    src = _make_unary_source("vnot", torch.int32, 256).contiguous()
    dst = torch.zeros((256,), dtype=torch.int32).contiguous()

    pipe = VPipe(core_idx=0, call_micro_executor=lambda instruction: None)
    inst = SimInstruction(
        opname="vnot",
        args={
            "repeat": 1,
            "dst_blk_stride": 1,
            "src_blk_stride": 1,
            "dst_rep_stride": 8,
            "src_rep_stride": 8,
        },
        tensors={
            "dst": _linear_view_from_pointer(dst),
            "src": _linear_view_from_pointer(src),
        },
        tensor_dtypes={"dst": "int", "src": "int"},
    )

    with pytest.raises(TypeError, match="vnot only supports int16_t, uint16_t"):
        pipe.execute_instruction(inst)


def test_sim_vec_dispatches_relu_to_v_pipe() -> None:
    saved_device_type, saved_ns = _install_a2()
    try:
        with _GlobalContextGuard():
            vec = Vec(
                core_idx=0,
                core_num=1,
                sub_block_idx=0,
                l1=torch.empty((256 * 1024,), dtype=torch.uint8),
                ub=torch.empty((256 * 1024,), dtype=torch.uint8),
            )
            src = Tensor(_A2_TEST.DT.float, [4, 64], _A2_TEST.Position.UB, name="src_ub")
            dst = Tensor(_A2_TEST.DT.float, [4, 64], _A2_TEST.Position.UB, name="dst_ub")
            src_view = torch.linspace(-32.0, 223.0, steps=256, dtype=torch.float32).contiguous()
            dst_view = torch.full((256,), -1.0, dtype=torch.float32).contiguous()
            vec.buffer_views[src.name] = _linear_view_from_pointer(src_view)
            vec.buffer_views[dst.name] = _linear_view_from_pointer(dst_view)

            vec._execute_inst(
                Instruction(
                    "relu",
                    dst=dst,
                    src=src,
                    repeat=2,
                    dst_blk_stride=2,
                    src_blk_stride=1,
                    dst_rep_stride=12,
                    src_rep_stride=10,
                )
            )

            assert len(vec.v_pipe.instructions) == 1
            queued = vec.v_pipe.instructions[0]
            assert queued.opname == "relu"

            vec._execute_pipes()
            expected = _reference_unary_layout(
                "relu",
                src_view,
                torch.full((256,), -1.0, dtype=torch.float32),
                repeat=2,
                dst_blk_stride=2,
                src_blk_stride=1,
                dst_rep_stride=12,
                src_rep_stride=10,
            )
            torch.testing.assert_close(dst_view, expected, rtol=1e-5, atol=1e-5)
    finally:
        _restore_a2(saved_device_type, saved_ns)


def test_a2_relu_simulator_kernel_with_explicit_vec_strides() -> None:
    saved_device_type, saved_ns = _install_a2()
    try:

        @_A2_TEST.kernel()
        def a2_relu_stride_kernel(x, z):
            src_ub = _A2_TEST.Tensor(_A2_TEST.DT.float, [4, 64], _A2_TEST.Position.UB)
            dst_ub = _A2_TEST.Tensor(_A2_TEST.DT.float, [4, 64], _A2_TEST.Position.UB)
            src_ub <<= x[:, :]
            dst_ub <<= z[:, :]
            _A2_TEST.relu(
                dst_ub,
                src_ub,
                repeat=2,
                dst_blk_stride=2,
                src_blk_stride=1,
                dst_rep_stride=12,
                src_rep_stride=10,
            )
            z[:, :] <<= dst_ub
            return z

        x = torch.linspace(-64.0, 191.0, steps=256, dtype=torch.float32).reshape(4, 64).contiguous()
        z = torch.zeros((4, 64), dtype=torch.float32)
        out = _A2_TEST.OpExec(a2_relu_stride_kernel, simulator=True)(x, z)
        expected = _reference_unary_layout(
            "relu",
            x.reshape(-1),
            torch.zeros((256,), dtype=torch.float32),
            repeat=2,
            dst_blk_stride=2,
            src_blk_stride=1,
            dst_rep_stride=12,
            src_rep_stride=10,
        ).reshape(4, 64)
        torch.testing.assert_close(out, expected, rtol=1e-5, atol=1e-5)
    finally:
        _restore_a2(saved_device_type, saved_ns)


@pytest.mark.parametrize(
    ("opname", "torch_dtype", "dtype_label"),
    [
        ("add", torch.float32, "float"),
        ("sub", torch.float32, "float"),
        ("mul", torch.float32, "float"),
        ("div", torch.float32, "float"),
        ("vmax", torch.float32, "float"),
        ("vmin", torch.float32, "float"),
        ("muladddst", torch.float32, "float"),
        ("vand", torch.int16, "int16_t"),
        ("vor", torch.int32, "int"),
    ],
)
def test_sim_vpipe_binary_ops_respect_repeat_and_strides(
    opname: str,
    torch_dtype: torch.dtype,
    dtype_label: str,
) -> None:
    _assert_sim_vpipe_binary_stride_case(opname, torch_dtype, dtype_label)


def test_sim_vpipe_vand_supports_uint16() -> None:
    _assert_sim_vpipe_binary_stride_case("vand", _require_torch_dtype_attr("uint16"), "uint16_t")


def test_sim_vpipe_vand_rejects_int32_dtype() -> None:
    src1, src2, dst = _make_binary_inputs("vand", torch.int32, 256)

    pipe = VPipe(core_idx=0, call_micro_executor=lambda instruction: None)
    inst = SimInstruction(
        opname="vand",
        args={
            "repeat": 1,
            "dst_blk_stride": 1,
            "src1_blk_stride": 1,
            "src2_blk_stride": 1,
            "dst_rep_stride": 8,
            "src1_rep_stride": 8,
            "src2_rep_stride": 8,
        },
        tensors={
            "dst": _linear_view_from_pointer(dst),
            "src1": _linear_view_from_pointer(src1),
            "src2": _linear_view_from_pointer(src2),
        },
        tensor_dtypes={"dst": "int", "src1": "int", "src2": "int"},
    )

    with pytest.raises(TypeError, match="vand only supports int16_t, uint16_t"):
        pipe.execute_instruction(inst)


@pytest.mark.parametrize(
    ("opname", "torch_dtype", "dtype_label"),
    [
        ("adds", torch.float32, "float"),
        ("muls", torch.float32, "float"),
        ("vmaxs", torch.float32, "float"),
        ("vmins", torch.float32, "float"),
        ("lrelu", torch.float32, "float"),
        ("axpy", torch.float32, "float"),
        ("adds", torch.int32, "int"),
        ("muls", torch.int32, "int"),
        ("vmaxs", torch.int32, "int"),
        ("vmins", torch.int32, "int"),
    ],
)
def test_sim_vpipe_unary_scalar_ops_respect_repeat_and_strides(
    opname: str,
    torch_dtype: torch.dtype,
    dtype_label: str,
) -> None:
    repeat = 2
    src_blk_stride = 1
    dst_blk_stride = 2
    src_rep_stride = 10
    dst_rep_stride = 12
    total_blocks = (repeat - 1) * 12 + 7 * 2 + 1
    elems_per_block = 32 // torch.tensor([], dtype=torch_dtype).element_size()
    numel = total_blocks * elems_per_block + 16

    src, dst, value = _make_unary_scalar_inputs(opname, torch_dtype, numel)
    pipe = VPipe(core_idx=0, call_micro_executor=lambda instruction: None)
    inst = SimInstruction(
        opname=opname,
        args={
            "val": value,
            "repeat": repeat,
            "dst_blk_stride": dst_blk_stride,
            "src_blk_stride": src_blk_stride,
            "dst_rep_stride": dst_rep_stride,
            "src_rep_stride": src_rep_stride,
        },
        tensors={
            "dst": _linear_view_from_pointer(dst),
            "src": _linear_view_from_pointer(src),
        },
        tensor_dtypes={"dst": dtype_label, "src": dtype_label},
    )
    pipe.execute_instruction(inst)

    expected = _reference_unary_scalar_layout(
        opname,
        src,
        _make_unary_scalar_inputs(opname, torch_dtype, numel)[1],
        value,
        repeat,
        dst_blk_stride,
        src_blk_stride,
        dst_rep_stride,
        src_rep_stride,
    )
    if torch_dtype.is_floating_point:
        torch.testing.assert_close(dst, expected, rtol=1e-5, atol=1e-5)
    else:
        torch.testing.assert_close(dst, expected, rtol=0.0, atol=0.0)


def test_sim_vec_dispatches_add_and_axpy_to_v_pipe() -> None:
    saved_device_type, saved_ns = _install_a2()
    try:
        with _GlobalContextGuard():
            vec = Vec(
                core_idx=0,
                core_num=1,
                sub_block_idx=0,
                l1=torch.empty((256 * 1024,), dtype=torch.uint8),
                ub=torch.empty((256 * 1024,), dtype=torch.uint8),
            )
            src1 = Tensor(_A2_TEST.DT.float, [4, 64], _A2_TEST.Position.UB, name="src1_ub")
            src2 = Tensor(_A2_TEST.DT.float, [4, 64], _A2_TEST.Position.UB, name="src2_ub")
            dst = Tensor(_A2_TEST.DT.float, [4, 64], _A2_TEST.Position.UB, name="dst_ub")
            src1_view = torch.linspace(-8.0, 247.0, steps=256, dtype=torch.float32).contiguous()
            src2_view = torch.linspace(1.0, 33.0, steps=256, dtype=torch.float32).contiguous()
            dst_view = torch.linspace(-4.0, 12.0, steps=256, dtype=torch.float32).contiguous()
            vec.buffer_views[src1.name] = _linear_view_from_pointer(src1_view)
            vec.buffer_views[src2.name] = _linear_view_from_pointer(src2_view)
            vec.buffer_views[dst.name] = _linear_view_from_pointer(dst_view)

            vec._execute_inst(
                Instruction(
                    "add",
                    dst=dst,
                    src1=src1,
                    src2=src2,
                    repeat=1,
                    dst_blk_stride=1,
                    src1_blk_stride=1,
                    src2_blk_stride=1,
                    dst_rep_stride=8,
                    src1_rep_stride=8,
                    src2_rep_stride=8,
                )
            )
            vec._execute_inst(
                Instruction(
                    "axpy",
                    dst=dst,
                    src=src1,
                    val=0.5,
                    repeat=1,
                    dst_blk_stride=1,
                    src_blk_stride=1,
                    dst_rep_stride=8,
                    src_rep_stride=8,
                )
            )

            assert len(vec.v_pipe.instructions) == 2
            assert [inst.opname for inst in vec.v_pipe.instructions] == ["add", "axpy"]
            vec._execute_pipes()

            after_add = _reference_binary_layout(
                "add",
                src1_view,
                src2_view,
                torch.linspace(-4.0, 12.0, steps=256, dtype=torch.float32),
                repeat=1,
                dst_blk_stride=1,
                src1_blk_stride=1,
                src2_blk_stride=1,
                dst_rep_stride=8,
                src1_rep_stride=8,
                src2_rep_stride=8,
            )
            expected = _reference_unary_scalar_layout(
                "axpy",
                src1_view,
                after_add,
                0.5,
                repeat=1,
                dst_blk_stride=1,
                src_blk_stride=1,
                dst_rep_stride=8,
                src_rep_stride=8,
            )
            torch.testing.assert_close(dst_view, expected, rtol=1e-5, atol=1e-5)
    finally:
        _restore_a2(saved_device_type, saved_ns)


@pytest.mark.parametrize(
    ("torch_dtype", "dtype_label", "value"),
    [
        (torch.float32, "float", 1.25),
        (torch.int32, "int", 7),
    ],
)
def test_sim_vpipe_dup_respects_repeat_and_strides(
    torch_dtype: torch.dtype,
    dtype_label: str,
    value: float | int,
) -> None:
    _assert_sim_vpipe_dup_stride_case(torch_dtype, dtype_label, value)


def test_sim_vpipe_dup_supports_uint32() -> None:
    torch_dtype = getattr(torch, "uint32", torch.int32)
    _assert_sim_vpipe_dup_stride_case(torch_dtype, "uint32_t", 7)


@pytest.mark.parametrize(
    ("torch_dtype", "dtype_label"),
    [
        (torch.float32, "float"),
        (torch.int32, "int"),
    ],
)
def test_sim_vpipe_brcb_respects_repeat_and_strides(
    torch_dtype: torch.dtype,
    dtype_label: str,
) -> None:
    repeat = 2
    dst_blk_stride = 2
    dst_rep_stride = 12
    elems_per_block = 32 // torch.tensor([], dtype=torch_dtype).element_size()
    numel = ((repeat - 1) * dst_rep_stride + 7 * dst_blk_stride + 1) * elems_per_block + 16
    src = torch.arange(repeat * 8 + 8, dtype=torch_dtype).contiguous()
    dst = torch.full((numel,), -777, dtype=torch_dtype).contiguous()

    pipe = VPipe(core_idx=0, call_micro_executor=lambda instruction: None)
    inst = SimInstruction(
        opname="brcb",
        args={
            "repeat": repeat,
            "dst_blk_stride": dst_blk_stride,
            "dst_rep_stride": dst_rep_stride,
        },
        tensors={
            "dst": _linear_view_from_pointer(dst),
            "src": _linear_view_from_pointer(src),
        },
        tensor_dtypes={"dst": dtype_label, "src": dtype_label},
    )
    pipe.execute_instruction(inst)

    expected = _reference_brcb_layout(
        torch.full((numel,), -777, dtype=torch_dtype),
        src,
        repeat,
        dst_blk_stride,
        dst_rep_stride,
    )
    if torch_dtype.is_floating_point:
        torch.testing.assert_close(dst, expected, rtol=1e-5, atol=1e-5)
    else:
        torch.testing.assert_close(dst, expected, rtol=0.0, atol=0.0)


@pytest.mark.parametrize(
    (
        "src_dtype",
        "dst_dtype",
        "src_label",
        "dst_label",
        "src_rep_stride",
        "dst_rep_stride",
    ),
    [
        (torch.float32, torch.float16, "float", "half", 8, 4),
        (torch.float16, torch.float32, "half", "float", 4, 8),
    ],
)
def test_sim_vpipe_cast_ignores_block_stride_and_uses_dtype_specific_rep_stride(
    src_dtype: torch.dtype,
    dst_dtype: torch.dtype,
    src_label: str,
    dst_label: str,
    src_rep_stride: int,
    dst_rep_stride: int,
) -> None:
    repeat = 4
    logical_elems = repeat * src_rep_stride * (32 // torch.tensor([], dtype=src_dtype).element_size())
    src = torch.arange(logical_elems, dtype=torch.float32).to(src_dtype).contiguous()
    dst = torch.full((logical_elems,), -777, dtype=dst_dtype).contiguous()

    pipe = VPipe(core_idx=0, call_micro_executor=lambda instruction: None)
    inst = SimInstruction(
        opname="cast",
        args={
            "mode": "CAST_NONE",
            "repeat": repeat,
            "dst_blk_stride": 97,
            "src_blk_stride": 53,
            "dst_rep_stride": dst_rep_stride,
            "src_rep_stride": src_rep_stride,
        },
        tensors={
            "dst": _linear_view_from_pointer(dst),
            "src": _linear_view_from_pointer(src),
        },
        tensor_dtypes={"dst": dst_label, "src": src_label},
    )
    pipe.execute_instruction(inst)

    expected = _reference_cast_layout(
        torch.full((logical_elems,), -777, dtype=dst_dtype),
        src,
        repeat,
        dst_rep_stride,
        src_rep_stride,
    )
    torch.testing.assert_close(dst, expected, rtol=1e-3, atol=1e-3)


def test_sim_vpipe_cast_same_dtype_rounds_source() -> None:
    repeat = 2
    src_dtype = torch.float32
    dst_dtype = torch.float32
    src_rep_stride = 8
    dst_rep_stride = 8
    logical_elems = repeat * src_rep_stride * (32 // torch.tensor([], dtype=src_dtype).element_size())
    src = torch.linspace(-7.5, 8.5, steps=logical_elems, dtype=torch.float32).contiguous()
    dst = torch.full((logical_elems,), -777.0, dtype=dst_dtype).contiguous()

    pipe = VPipe(core_idx=0, call_micro_executor=lambda instruction: None)
    inst = SimInstruction(
        opname="cast",
        args={
            "mode": "CAST_NONE",
            "repeat": repeat,
            "dst_blk_stride": 13,
            "src_blk_stride": 29,
            "dst_rep_stride": dst_rep_stride,
            "src_rep_stride": src_rep_stride,
        },
        tensors={
            "dst": _linear_view_from_pointer(dst),
            "src": _linear_view_from_pointer(src),
        },
        tensor_dtypes={"dst": "float", "src": "float"},
    )
    pipe.execute_instruction(inst)

    expected = _reference_cast_layout(
        torch.full((logical_elems,), -777.0, dtype=dst_dtype),
        src,
        repeat,
        dst_rep_stride,
        src_rep_stride,
    )
    torch.testing.assert_close(dst, expected, rtol=0.0, atol=0.0)


@pytest.mark.parametrize("opname", ["cmax", "cmin", "cadd"])
def test_sim_vpipe_group_reduce_ops_respect_src_and_dst_repeat_stride(
    opname: str,
) -> None:
    repeat = 3
    src_blk_stride = 2
    src_rep_stride = 20
    dst_rep_stride = 3
    elems_per_block = 8
    src_numel = ((repeat - 1) * src_rep_stride + 7 * src_blk_stride + 1) * elems_per_block + 8
    src = torch.linspace(-20.0, 60.0, steps=src_numel, dtype=torch.float32).contiguous()
    dst = torch.full((repeat * dst_rep_stride + 4,), -777.0, dtype=torch.float32).contiguous()

    pipe = VPipe(core_idx=0, call_micro_executor=lambda instruction: None)
    inst = SimInstruction(
        opname=opname,
        args={
            "repeat": repeat,
            "dst_rep_stride": dst_rep_stride,
            "src_blk_stride": src_blk_stride,
            "src_rep_stride": src_rep_stride,
        },
        tensors={
            "dst": _linear_view_from_pointer(dst),
            "src": _linear_view_from_pointer(src),
        },
        tensor_dtypes={"dst": "float", "src": "float"},
    )
    pipe.execute_instruction(inst)

    expected = _reference_group_reduce_layout(
        opname,
        torch.full((repeat * dst_rep_stride + 4,), -777.0, dtype=torch.float32),
        src,
        repeat,
        dst_rep_stride,
        src_blk_stride,
        src_rep_stride,
    )
    torch.testing.assert_close(dst, expected, rtol=1e-5, atol=1e-5)


@pytest.mark.parametrize("opname", ["cgmax", "cgmin", "cgadd"])
def test_sim_vpipe_group_reduce_g_ops_respect_src_and_dst_repeat_stride(
    opname: str,
) -> None:
    repeat = 3
    src_blk_stride = 2
    src_rep_stride = 20
    dst_rep_stride = 2
    elems_per_block = 8
    src_numel = ((repeat - 1) * src_rep_stride + 7 * src_blk_stride + 1) * elems_per_block + 8
    dst_numel = (repeat - 1) * dst_rep_stride * 8 + 8 + 4
    src = torch.linspace(-20.0, 60.0, steps=src_numel, dtype=torch.float32).contiguous()
    dst = torch.full((dst_numel,), -777.0, dtype=torch.float32).contiguous()

    pipe = VPipe(core_idx=0, call_micro_executor=lambda instruction: None)
    inst = SimInstruction(
        opname=opname,
        args={
            "repeat": repeat,
            "dst_rep_stride": dst_rep_stride,
            "src_blk_stride": src_blk_stride,
            "src_rep_stride": src_rep_stride,
        },
        tensors={
            "dst": _linear_view_from_pointer(dst),
            "src": _linear_view_from_pointer(src),
        },
        tensor_dtypes={"dst": "float", "src": "float"},
    )
    pipe.execute_instruction(inst)

    expected = _reference_group_reduce_layout(
        opname,
        torch.full((dst_numel,), -777.0, dtype=torch.float32),
        src,
        repeat,
        dst_rep_stride,
        src_blk_stride,
        src_rep_stride,
    )
    torch.testing.assert_close(dst, expected, rtol=1e-5, atol=1e-5)


@pytest.mark.parametrize("torch_dtype", [torch.float32, torch.float16])
def test_sim_vpipe_cpadd_respects_flat_stream_and_128byte_dst_stride(
    torch_dtype: torch.dtype,
) -> None:
    repeat = 2
    src_blk_stride = 2
    src_rep_stride = 8
    dst_rep_stride = 2
    elems_per_block = 32 // torch.tensor([], dtype=torch_dtype).element_size()
    out_elems_per_repeat = (elems_per_block * 8) // 2
    src_numel = ((repeat - 1) * src_rep_stride + 7 * src_blk_stride + 1) * elems_per_block + 8
    dst_numel = (repeat - 1) * dst_rep_stride * out_elems_per_repeat + out_elems_per_repeat + 4
    src = torch.arange(src_numel, dtype=torch.float32).to(torch_dtype).contiguous()
    dst = torch.full((dst_numel,), -777, dtype=torch_dtype).contiguous()

    pipe = VPipe(core_idx=0, call_micro_executor=lambda instruction: None)
    inst = SimInstruction(
        opname="cpadd",
        args={
            "repeat": repeat,
            "dst_rep_stride": dst_rep_stride,
            "src_blk_stride": src_blk_stride,
            "src_rep_stride": src_rep_stride,
        },
        tensors={
            "dst": _linear_view_from_pointer(dst),
            "src": _linear_view_from_pointer(src),
        },
        tensor_dtypes={
            "dst": "float" if torch_dtype == torch.float32 else "half",
            "src": "float" if torch_dtype == torch.float32 else "half",
        },
    )
    pipe.execute_instruction(inst)

    expected = _reference_group_reduce_layout(
        "cpadd",
        torch.full((dst_numel,), -777, dtype=torch_dtype),
        src,
        repeat,
        dst_rep_stride,
        src_blk_stride,
        src_rep_stride,
    )
    torch.testing.assert_close(dst, expected, rtol=1e-3, atol=1e-3)


@pytest.mark.parametrize("torch_dtype", [torch.float32, torch.float16])
def test_sim_vpipe_gather_collects_256bytes_by_byte_offsets(
    torch_dtype: torch.dtype,
) -> None:
    repeat = 2
    dst_rep_stride = 10
    start_idx = 16
    elem_size = torch.tensor([], dtype=torch_dtype).element_size()
    elems_per_block = 32 // elem_size
    elems_per_repeat = elems_per_block * 8
    src_numel = 512
    src = torch.arange(src_numel, dtype=torch.float32).to(torch_dtype).contiguous()
    dst_numel = (repeat - 1) * dst_rep_stride * elems_per_block + elems_per_repeat + 8
    dst = torch.full((dst_numel,), -777, dtype=torch_dtype).contiguous()
    pattern = (torch.arange(repeat * elems_per_repeat, dtype=torch.int64) * 3) % 120
    offset = (pattern * elem_size).to(torch.int32).contiguous()

    pipe = VPipe(core_idx=0, call_micro_executor=lambda instruction: None)
    inst = SimInstruction(
        opname="gather",
        args={
            "repeat": repeat,
            "dst_rep_stride": dst_rep_stride,
            "start_idx": start_idx,
        },
        tensors={
            "dst": _linear_view_from_pointer(dst),
            "src": _linear_view_from_pointer(src),
            "offset": _linear_view_from_pointer(offset),
        },
        tensor_dtypes={
            "dst": "float" if torch_dtype == torch.float32 else "half",
            "src": "float" if torch_dtype == torch.float32 else "half",
            "offset": "uint32",
        },
    )
    pipe.execute_instruction(inst)

    expected = _reference_gather_layout(
        torch.full((dst_numel,), -777, dtype=torch_dtype),
        src,
        offset,
        start_idx,
        repeat,
        dst_rep_stride,
    )
    torch.testing.assert_close(dst, expected, rtol=1e-3, atol=1e-3)


@pytest.mark.parametrize("torch_dtype", [torch.float32, torch.float16])
def test_sim_vpipe_scatter_writes_256bytes_by_byte_offsets(
    torch_dtype: torch.dtype,
) -> None:
    repeat = 2
    src_rep_stride = 10
    start_idx = 16
    elem_size = torch.tensor([], dtype=torch_dtype).element_size()
    elems_per_block = 32 // elem_size
    elems_per_repeat = elems_per_block * 8
    src_numel = (repeat - 1) * src_rep_stride * elems_per_block + elems_per_repeat + 8
    src = torch.arange(src_numel, dtype=torch.float32).to(torch_dtype).contiguous()
    dst = torch.full((512,), -777, dtype=torch_dtype).contiguous()
    pattern = (torch.arange(repeat * elems_per_repeat, dtype=torch.int64) * 3) % 120
    offset = (pattern * elem_size).to(torch.int32).contiguous()

    pipe = VPipe(core_idx=0, call_micro_executor=lambda instruction: None)
    inst = SimInstruction(
        opname="scatter",
        args={
            "repeat": repeat,
            "src_rep_stride": src_rep_stride,
            "start_idx": start_idx,
        },
        tensors={
            "dst": _linear_view_from_pointer(dst),
            "src": _linear_view_from_pointer(src),
            "offset": _linear_view_from_pointer(offset),
        },
        tensor_dtypes={
            "dst": "float" if torch_dtype == torch.float32 else "half",
            "src": "float" if torch_dtype == torch.float32 else "half",
            "offset": "uint32",
        },
    )
    pipe.execute_instruction(inst)

    expected = _reference_scatter_layout(
        torch.full((512,), -777, dtype=torch_dtype),
        src,
        offset,
        start_idx,
        repeat,
        src_rep_stride,
    )
    torch.testing.assert_close(dst, expected, rtol=1e-3, atol=1e-3)


@pytest.mark.parametrize(
    "mode",
    [
        CompareMode.LT,
        CompareMode.LE,
        CompareMode.GT,
        CompareMode.GE,
        CompareMode.EQ,
        CompareMode.NE,
    ],
)
def test_sim_vpipe_compare_ignores_dst_strides_and_writes_contiguously(mode) -> None:
    repeat = 2
    src1_blk_stride = 2
    src2_blk_stride = 1
    src1_rep_stride = 8
    src2_rep_stride = 10
    elems_per_block = 8
    elems_per_repeat = elems_per_block * 8
    src1_numel = (repeat - 1) * src1_rep_stride * elems_per_block + 8 * src1_blk_stride * elems_per_block
    src2_numel = (
        (repeat - 1) * src2_rep_stride * elems_per_block + 7 * src2_blk_stride * elems_per_block + elems_per_block
    )
    src1 = torch.linspace(-10.0, 70.0, steps=src1_numel, dtype=torch.float32).contiguous()
    src2 = torch.linspace(5.0, 55.0, steps=src2_numel, dtype=torch.float32).contiguous()
    dst = torch.full((repeat * elems_per_repeat + 8,), -3, dtype=torch.int8).contiguous()

    pipe = VPipe(core_idx=0, call_micro_executor=lambda instruction: None)
    inst = SimInstruction(
        opname="compare",
        args={
            "mode": str(mode),
            "repeat": repeat,
            "dst_blk_stride": 99,
            "src1_blk_stride": src1_blk_stride,
            "src2_blk_stride": src2_blk_stride,
            "dst_rep_stride": 77,
            "src1_rep_stride": src1_rep_stride,
            "src2_rep_stride": src2_rep_stride,
        },
        tensors={
            "dst": _linear_view_from_pointer(dst),
            "src1": _linear_view_from_pointer(src1),
            "src2": _linear_view_from_pointer(src2),
        },
        tensor_dtypes={"dst": "int8_t", "src1": "float", "src2": "float"},
    )
    pipe.execute_instruction(inst)

    expected = _reference_compare_layout(
        torch.full((repeat * elems_per_repeat + 8,), -3, dtype=torch.int8),
        src1,
        src2,
        str(mode),
        repeat,
        src1_blk_stride,
        src2_blk_stride,
        src1_rep_stride,
        src2_rep_stride,
    )
    torch.testing.assert_close(dst, expected, rtol=0.0, atol=0.0)


@pytest.mark.parametrize("mode", [CompareMode.GT, CompareMode.EQ, CompareMode.LE])
def test_sim_vpipe_compare_scalar_ignores_dst_strides_and_writes_contiguously(
    mode,
) -> None:
    repeat = 2
    src1_blk_stride = 2
    src1_rep_stride = 8
    elems_per_block = 8
    elems_per_repeat = elems_per_block * 8
    src1_numel = (
        (repeat - 1) * src1_rep_stride * elems_per_block + 7 * src1_blk_stride * elems_per_block + elems_per_block
    )
    src1 = torch.linspace(-10.0, 70.0, steps=src1_numel, dtype=torch.float32).contiguous()
    dst = torch.full((repeat * elems_per_repeat + 8,), -3, dtype=torch.int8).contiguous()
    scalar = 12.5

    pipe = VPipe(core_idx=0, call_micro_executor=lambda instruction: None)
    inst = SimInstruction(
        opname="compare_scalar",
        args={
            "mode": str(mode),
            "src2": scalar,
            "repeat": repeat,
            "dst_blk_stride": 99,
            "src1_blk_stride": src1_blk_stride,
            "dst_rep_stride": 77,
            "src1_rep_stride": src1_rep_stride,
        },
        tensors={
            "dst": _linear_view_from_pointer(dst),
            "src1": _linear_view_from_pointer(src1),
        },
        tensor_dtypes={"dst": "int8_t", "src1": "float"},
    )
    pipe.execute_instruction(inst)

    expected = _reference_compare_scalar_layout(
        torch.full((repeat * elems_per_repeat + 8,), -3, dtype=torch.int8),
        src1,
        scalar,
        str(mode),
        repeat,
        src1_blk_stride,
        src1_rep_stride,
    )
    torch.testing.assert_close(dst, expected, rtol=0.0, atol=0.0)


@pytest.mark.parametrize("scalar_rhs", [None, 3.5])
def test_sim_vpipe_select_respects_mask_and_dst_src_strides(scalar_rhs) -> None:
    repeat = 2
    dst_blk_stride = 2
    src1_blk_stride = 1
    src2_blk_stride = 2
    dst_rep_stride = 12
    src1_rep_stride = 8
    src2_rep_stride = 10
    elems_per_block = 8
    elems_per_repeat = elems_per_block * 8
    dst_numel = (
        (repeat - 1) * dst_rep_stride * elems_per_block + 7 * dst_blk_stride * elems_per_block + elems_per_block + 8
    )
    src1_numel = (repeat - 1) * src1_rep_stride * elems_per_block + elems_per_repeat
    selmask_numel = repeat * elems_per_repeat
    dst = torch.full((dst_numel,), -777.0, dtype=torch.float32).contiguous()
    selmask = ((torch.arange(selmask_numel, dtype=torch.int64) % 3) == 0).to(torch.uint8).contiguous()
    src1 = torch.linspace(-20.0, 40.0, steps=src1_numel, dtype=torch.float32).contiguous()

    pipe = VPipe(core_idx=0, call_micro_executor=lambda instruction: None)
    if scalar_rhs is None:
        src2_numel = (
            (repeat - 1) * src2_rep_stride * elems_per_block + 7 * src2_blk_stride * elems_per_block + elems_per_block
        )
        src2 = torch.linspace(5.0, 90.0, steps=src2_numel, dtype=torch.float32).contiguous()
        inst = SimInstruction(
            opname="select",
            args={
                "mode": "TENSOR_TENSOR",
                "repeat": repeat,
                "dst_blk_stride": dst_blk_stride,
                "src1_blk_stride": src1_blk_stride,
                "src2_blk_stride": src2_blk_stride,
                "dst_rep_stride": dst_rep_stride,
                "src1_rep_stride": src1_rep_stride,
                "src2_rep_stride": src2_rep_stride,
            },
            tensors={
                "dst": _linear_view_from_pointer(dst),
                "selmask": _linear_view_from_pointer(selmask),
                "src1": _linear_view_from_pointer(src1),
                "src2": _linear_view_from_pointer(src2),
            },
            tensor_dtypes={
                "dst": "float",
                "selmask": "uint8_t",
                "src1": "float",
                "src2": "float",
            },
        )
        pipe.execute_instruction(inst)
        expected = _reference_select_layout(
            torch.full((dst_numel,), -777.0, dtype=torch.float32),
            selmask,
            src1,
            src2,
            repeat,
            dst_blk_stride,
            src1_blk_stride,
            src2_blk_stride,
            dst_rep_stride,
            src1_rep_stride,
            src2_rep_stride,
        )
    else:
        inst = SimInstruction(
            opname="select",
            args={
                "mode": "TENSOR_SCALAR",
                "src2": scalar_rhs,
                "repeat": repeat,
                "dst_blk_stride": dst_blk_stride,
                "src1_blk_stride": src1_blk_stride,
                "src2_blk_stride": 1,
                "dst_rep_stride": dst_rep_stride,
                "src1_rep_stride": src1_rep_stride,
                "src2_rep_stride": 8,
            },
            tensors={
                "dst": _linear_view_from_pointer(dst),
                "selmask": _linear_view_from_pointer(selmask),
                "src1": _linear_view_from_pointer(src1),
            },
            tensor_dtypes={"dst": "float", "selmask": "uint8_t", "src1": "float"},
        )
        pipe.execute_instruction(inst)
        expected = _reference_select_layout(
            torch.full((dst_numel,), -777.0, dtype=torch.float32),
            selmask,
            src1,
            scalar_rhs,
            repeat,
            dst_blk_stride,
            src1_blk_stride,
            1,
            dst_rep_stride,
            src1_rep_stride,
            8,
        )
    torch.testing.assert_close(dst, expected, rtol=1e-5, atol=1e-5)


def _vec_num_for_device() -> int:
    device = str(globvars.device_type).lower()
    if device in ("b3", "b4"):
        return 40
    if device in ("b1", "b2"):
        return 48
    if device == "950":
        return 64
    raise ValueError(f"unsupported device_type for vec lane test: {device}")


def test_a2_muladddst_simulator_kernel_with_explicit_vec_strides() -> None:
    saved_device_type, saved_ns = _install_a2()
    try:

        @_A2_TEST.kernel()
        def a2_muladddst_stride_kernel(x1, x2, z_muladd, rows):
            src1_ub = _A2_TEST.Tensor(_A2_TEST.DT.float, [4, 64], _A2_TEST.Position.UB)
            src2_ub = _A2_TEST.Tensor(_A2_TEST.DT.float, [4, 64], _A2_TEST.Position.UB)
            dst_muladd_ub = _A2_TEST.Tensor(_A2_TEST.DT.float, [4, 64], _A2_TEST.Position.UB)
            rows_per_vec = _A2_TEST.CeilDiv(rows, _A2_TEST.GetVecNum())
            begin = _A2_TEST.Var(rows_per_vec * _A2_TEST.GetVecIdx())
            end = _A2_TEST.Min(begin + rows_per_vec, rows)
            with _A2_TEST.auto_sync():
                src1_ub <<= x1[begin:end, :]
                src2_ub <<= x2[begin:end, :]
                dst_muladd_ub <<= z_muladd[begin:end, :]
                _A2_TEST.muladddst(
                    dst_muladd_ub,
                    src1_ub,
                    src2_ub,
                    repeat=2,
                    dst_blk_stride=2,
                    src1_blk_stride=1,
                    src2_blk_stride=2,
                    dst_rep_stride=12,
                    src1_rep_stride=10,
                    src2_rep_stride=12,
                )
                z_muladd[begin:end, :] <<= dst_muladd_ub
            return z_muladd

        rows = _vec_num_for_device() * 4
        x1 = torch.linspace(-16.0, 239.0, steps=rows * 64, dtype=torch.float32).reshape(rows, 64).contiguous()
        x2 = torch.linspace(1.0, 65.0, steps=rows * 64, dtype=torch.float32).reshape(rows, 64).contiguous()
        z_muladd = torch.linspace(-2.0, 6.0, steps=rows * 64, dtype=torch.float32).reshape(rows, 64).contiguous()
        z_muladd_init = z_muladd.clone()
        out_muladd = _A2_TEST.OpExec(a2_muladddst_stride_kernel, simulator=True)(x1, x2, z_muladd, rows)
        exp_muladd = z_muladd_init.clone()
        for begin in range(0, rows, 4):
            exp_muladd[begin : begin + 4, :] = _reference_binary_layout(
                "muladddst",
                x1[begin : begin + 4, :].reshape(-1),
                x2[begin : begin + 4, :].reshape(-1),
                z_muladd_init[begin : begin + 4, :].reshape(-1),
                repeat=2,
                dst_blk_stride=2,
                src1_blk_stride=1,
                src2_blk_stride=2,
                dst_rep_stride=12,
                src1_rep_stride=10,
                src2_rep_stride=12,
            ).reshape(4, 64)
        torch.testing.assert_close(out_muladd, exp_muladd, rtol=1e-5, atol=1e-5)
    finally:
        _restore_a2(saved_device_type, saved_ns)


def test_a2_axpy_simulator_kernel_with_explicit_vec_strides() -> None:
    saved_device_type, saved_ns = _install_a2()
    try:

        @_A2_TEST.kernel()
        def a2_axpy_stride_kernel(x1, z_axpy, rows):
            src1_ub = _A2_TEST.Tensor(_A2_TEST.DT.float, [4, 64], _A2_TEST.Position.UB)
            dst_axpy_ub = _A2_TEST.Tensor(_A2_TEST.DT.float, [4, 64], _A2_TEST.Position.UB)
            rows_per_vec = _A2_TEST.CeilDiv(rows, _A2_TEST.GetVecNum())
            begin = _A2_TEST.Var(rows_per_vec * _A2_TEST.GetVecIdx())
            end = _A2_TEST.Min(begin + rows_per_vec, rows)
            with _A2_TEST.auto_sync():
                src1_ub <<= x1[begin:end, :]
                dst_axpy_ub <<= z_axpy[begin:end, :]
                _A2_TEST.axpy(
                    dst_axpy_ub,
                    src1_ub,
                    0.25,
                    repeat=2,
                    dst_blk_stride=2,
                    src_blk_stride=1,
                    dst_rep_stride=12,
                    src_rep_stride=10,
                )
                z_axpy[begin:end, :] <<= dst_axpy_ub
            return z_axpy

        rows = _vec_num_for_device() * 4
        x1 = torch.linspace(-16.0, 239.0, steps=rows * 64, dtype=torch.float32).reshape(rows, 64).contiguous()
        z_axpy = torch.linspace(3.0, 11.0, steps=rows * 64, dtype=torch.float32).reshape(rows, 64).contiguous()
        z_axpy_init = z_axpy.clone()
        out_axpy = _A2_TEST.OpExec(a2_axpy_stride_kernel, simulator=True)(x1, z_axpy, rows)
        exp_axpy = z_axpy_init.clone()
        for begin in range(0, rows, 4):
            exp_axpy[begin : begin + 4, :] = _reference_unary_scalar_layout(
                "axpy",
                x1[begin : begin + 4, :].reshape(-1),
                z_axpy_init[begin : begin + 4, :].reshape(-1),
                0.25,
                repeat=2,
                dst_blk_stride=2,
                src_blk_stride=1,
                dst_rep_stride=12,
                src_rep_stride=10,
            ).reshape(4, 64)
        torch.testing.assert_close(out_axpy, exp_axpy, rtol=1e-5, atol=1e-5)
    finally:
        _restore_a2(saved_device_type, saved_ns)


def test_a2_dup_simulator_kernel_with_explicit_vec_strides() -> None:
    saved_device_type, saved_ns = _install_a2()
    try:

        @_A2_TEST.kernel()
        def a2_dup_stride_kernel(z_dup, rows):
            dst_dup_ub = _A2_TEST.Tensor(_A2_TEST.DT.float, [4, 64], _A2_TEST.Position.UB)
            rows_per_vec = _A2_TEST.CeilDiv(rows, _A2_TEST.GetVecNum())
            begin = _A2_TEST.Var(rows_per_vec * _A2_TEST.GetVecIdx())
            end = _A2_TEST.Min(begin + rows_per_vec, rows)
            with _A2_TEST.auto_sync():
                dst_dup_ub <<= z_dup[begin:end, :]
                _A2_TEST.dup(
                    dst_dup_ub,
                    1.25,
                    repeat=2,
                    dst_blk_stride=2,
                    dst_rep_stride=12,
                )
                z_dup[begin:end, :] <<= dst_dup_ub
            return z_dup

        rows = _vec_num_for_device() * 4
        z_dup = torch.linspace(-5.0, 9.0, steps=rows * 64, dtype=torch.float32).reshape(rows, 64).contiguous()
        z_dup_init = z_dup.clone()
        out_dup = _A2_TEST.OpExec(a2_dup_stride_kernel, simulator=True)(z_dup, rows)
        exp_dup = z_dup_init.clone()
        for begin in range(0, rows, 4):
            exp_dup[begin : begin + 4, :] = _reference_dup_layout(
                z_dup_init[begin : begin + 4, :].reshape(-1),
                1.25,
                repeat=2,
                dst_blk_stride=2,
                dst_rep_stride=12,
            ).reshape(4, 64)
        torch.testing.assert_close(out_dup, exp_dup, rtol=1e-5, atol=1e-5)
    finally:
        _restore_a2(saved_device_type, saved_ns)


def test_a2_brcb_simulator_kernel_with_explicit_vec_strides() -> None:
    saved_device_type, saved_ns = _install_a2()
    try:

        @_A2_TEST.kernel()
        def a2_brcb_stride_kernel(src_gm, z_brcb, rows):
            src_ub = _A2_TEST.Tensor(_A2_TEST.DT.float, [4, 64], _A2_TEST.Position.UB)
            dst_brcb_ub = _A2_TEST.Tensor(_A2_TEST.DT.float, [4, 64], _A2_TEST.Position.UB)
            rows_per_vec = _A2_TEST.CeilDiv(rows, _A2_TEST.GetVecNum())
            begin = _A2_TEST.Var(rows_per_vec * _A2_TEST.GetVecIdx())
            end = _A2_TEST.Min(begin + rows_per_vec, rows)
            with _A2_TEST.auto_sync():
                src_ub <<= src_gm[begin:end, :]
                dst_brcb_ub <<= z_brcb[begin:end, :]
                _A2_TEST.brcb(
                    dst_brcb_ub,
                    src_ub,
                    dst_blk_stride=2,
                    dst_rep_stride=12,
                    repeat=2,
                )
                z_brcb[begin:end, :] <<= dst_brcb_ub
            return z_brcb

        rows = _vec_num_for_device() * 4
        src_gm = torch.arange(rows * 64, dtype=torch.float32).reshape(rows, 64).contiguous()
        z_brcb = torch.linspace(-5.0, 9.0, steps=rows * 64, dtype=torch.float32).reshape(rows, 64).contiguous()
        z_brcb_init = z_brcb.clone()
        out_brcb = _A2_TEST.OpExec(a2_brcb_stride_kernel, simulator=True)(src_gm, z_brcb, rows)
        exp_brcb = z_brcb_init.clone()
        for begin in range(0, rows, 4):
            exp_brcb[begin : begin + 4, :] = _reference_brcb_layout(
                z_brcb_init[begin : begin + 4, :].reshape(-1),
                src_gm[begin : begin + 4, :].reshape(-1),
                repeat=2,
                dst_blk_stride=2,
                dst_rep_stride=12,
            ).reshape(4, 64)
        torch.testing.assert_close(out_brcb, exp_brcb, rtol=1e-5, atol=1e-5)
    finally:
        _restore_a2(saved_device_type, saved_ns)


def test_a2_cast_simulator_kernel_ignores_block_stride_and_uses_distinct_rep_stride() -> None:
    saved_device_type, saved_ns = _install_a2()
    try:

        @_A2_TEST.kernel()
        def a2_cast_stride_kernel(src_gm, dst_gm, rows):
            src_ub = _A2_TEST.Tensor(_A2_TEST.DT.float, [4, 64], _A2_TEST.Position.UB)
            dst_ub = _A2_TEST.Tensor(_A2_TEST.DT.half, [4, 64], _A2_TEST.Position.UB)
            rows_per_vec = _A2_TEST.CeilDiv(rows, _A2_TEST.GetVecNum())
            begin = _A2_TEST.Var(rows_per_vec * _A2_TEST.GetVecIdx())
            end = _A2_TEST.Min(begin + rows_per_vec, rows)
            with _A2_TEST.auto_sync():
                src_ub <<= src_gm[begin:end, :]
                dst_ub <<= dst_gm[begin:end, :]
                _A2_TEST.cast(
                    dst_ub,
                    src_ub,
                    repeat=4,
                    dst_blk_stride=97,
                    src_blk_stride=53,
                    dst_rep_stride=4,
                    src_rep_stride=8,
                )
                dst_gm[begin:end, :] <<= dst_ub
            return dst_gm

        rows = _vec_num_for_device() * 4
        src_gm = torch.arange(rows * 64, dtype=torch.float32).reshape(rows, 64).contiguous()
        dst_gm = torch.full((rows, 64), -1.0, dtype=torch.float16).contiguous()
        dst_gm_init = dst_gm.clone()
        out_cast = _A2_TEST.OpExec(a2_cast_stride_kernel, simulator=True)(src_gm, dst_gm, rows)
        exp_cast = dst_gm_init.clone()
        for begin in range(0, rows, 4):
            exp_cast[begin : begin + 4, :] = _reference_cast_layout(
                dst_gm_init[begin : begin + 4, :].reshape(-1),
                src_gm[begin : begin + 4, :].reshape(-1),
                repeat=4,
                dst_rep_stride=4,
                src_rep_stride=8,
            ).reshape(4, 64)
        torch.testing.assert_close(out_cast, exp_cast, rtol=1e-3, atol=1e-3)
    finally:
        _restore_a2(saved_device_type, saved_ns)


@pytest.mark.parametrize("opname", ["cmax", "cmin", "cadd"])
def test_a2_group_reduce_simulator_kernel_with_explicit_src_dst_rep_stride(
    opname: str,
) -> None:
    saved_device_type, saved_ns = _install_a2()
    try:
        if opname == "cmax":

            @_A2_TEST.kernel()
            def a2_group_reduce_stride_kernel(src_gm, dst_gm, rows):
                src_ub = _A2_TEST.Tensor(_A2_TEST.DT.float, [4, 64], _A2_TEST.Position.UB)
                dst_ub = _A2_TEST.Tensor(_A2_TEST.DT.float, [4, 64], _A2_TEST.Position.UB)
                rows_per_vec = _A2_TEST.CeilDiv(rows, _A2_TEST.GetVecNum())
                begin = _A2_TEST.Var(rows_per_vec * _A2_TEST.GetVecIdx())
                end = _A2_TEST.Min(begin + rows_per_vec, rows)
                with _A2_TEST.auto_sync():
                    src_ub <<= src_gm[begin:end, :]
                    dst_ub <<= dst_gm[begin:end, :]
                    _A2_TEST.cmax(
                        dst_ub,
                        src_ub,
                        repeat=2,
                        dst_rep_stride=3,
                        src_blk_stride=2,
                        src_rep_stride=8,
                    )
                    dst_gm[begin:end, :] <<= dst_ub
                return dst_gm
        elif opname == "cmin":

            @_A2_TEST.kernel()
            def a2_group_reduce_stride_kernel(src_gm, dst_gm, rows):
                src_ub = _A2_TEST.Tensor(_A2_TEST.DT.float, [4, 64], _A2_TEST.Position.UB)
                dst_ub = _A2_TEST.Tensor(_A2_TEST.DT.float, [4, 64], _A2_TEST.Position.UB)
                rows_per_vec = _A2_TEST.CeilDiv(rows, _A2_TEST.GetVecNum())
                begin = _A2_TEST.Var(rows_per_vec * _A2_TEST.GetVecIdx())
                end = _A2_TEST.Min(begin + rows_per_vec, rows)
                with _A2_TEST.auto_sync():
                    src_ub <<= src_gm[begin:end, :]
                    dst_ub <<= dst_gm[begin:end, :]
                    _A2_TEST.cmin(
                        dst_ub,
                        src_ub,
                        repeat=2,
                        dst_rep_stride=3,
                        src_blk_stride=2,
                        src_rep_stride=8,
                    )
                    dst_gm[begin:end, :] <<= dst_ub
                return dst_gm
        else:

            @_A2_TEST.kernel()
            def a2_group_reduce_stride_kernel(src_gm, dst_gm, rows):
                src_ub = _A2_TEST.Tensor(_A2_TEST.DT.float, [4, 64], _A2_TEST.Position.UB)
                dst_ub = _A2_TEST.Tensor(_A2_TEST.DT.float, [4, 64], _A2_TEST.Position.UB)
                rows_per_vec = _A2_TEST.CeilDiv(rows, _A2_TEST.GetVecNum())
                begin = _A2_TEST.Var(rows_per_vec * _A2_TEST.GetVecIdx())
                end = _A2_TEST.Min(begin + rows_per_vec, rows)
                with _A2_TEST.auto_sync():
                    src_ub <<= src_gm[begin:end, :]
                    dst_ub <<= dst_gm[begin:end, :]
                    _A2_TEST.cadd(
                        dst_ub,
                        src_ub,
                        repeat=2,
                        dst_rep_stride=3,
                        src_blk_stride=2,
                        src_rep_stride=8,
                    )
                    dst_gm[begin:end, :] <<= dst_ub
                return dst_gm

        rows = _vec_num_for_device() * 4
        src_gm = torch.linspace(-20.0, 60.0, steps=rows * 64, dtype=torch.float32).reshape(rows, 64).contiguous()
        dst_gm = torch.full((rows, 64), -777.0, dtype=torch.float32).contiguous()
        dst_gm_init = dst_gm.clone()
        out = _A2_TEST.OpExec(a2_group_reduce_stride_kernel, simulator=True)(src_gm, dst_gm, rows)
        expected = dst_gm_init.clone()
        for begin in range(0, rows, 4):
            expected[begin : begin + 4, :] = _reference_group_reduce_layout(
                opname,
                dst_gm_init[begin : begin + 4, :].reshape(-1),
                src_gm[begin : begin + 4, :].reshape(-1),
                repeat=2,
                dst_rep_stride=3,
                src_blk_stride=2,
                src_rep_stride=8,
            ).reshape(4, 64)
        torch.testing.assert_close(out, expected, rtol=1e-5, atol=1e-5)
    finally:
        _restore_a2(saved_device_type, saved_ns)


@pytest.mark.parametrize("opname", ["cgmax", "cgmin", "cgadd"])
def test_a2_group_reduce_g_simulator_kernel_with_explicit_src_dst_rep_stride(
    opname: str,
) -> None:
    saved_device_type, saved_ns = _install_a2()
    try:
        if opname == "cgmax":

            @_A2_TEST.kernel()
            def a2_group_reduce_g_stride_kernel(src_gm, dst_gm, rows):
                src_ub = _A2_TEST.Tensor(_A2_TEST.DT.float, [4, 64], _A2_TEST.Position.UB)
                dst_ub = _A2_TEST.Tensor(_A2_TEST.DT.float, [4, 64], _A2_TEST.Position.UB)
                rows_per_vec = _A2_TEST.CeilDiv(rows, _A2_TEST.GetVecNum())
                begin = _A2_TEST.Var(rows_per_vec * _A2_TEST.GetVecIdx())
                end = _A2_TEST.Min(begin + rows_per_vec, rows)
                with _A2_TEST.auto_sync():
                    src_ub <<= src_gm[begin:end, :]
                    dst_ub <<= dst_gm[begin:end, :]
                    _A2_TEST.cgmax(
                        dst_ub,
                        src_ub,
                        repeat=2,
                        dst_rep_stride=2,
                        src_blk_stride=2,
                        src_rep_stride=8,
                    )
                    dst_gm[begin:end, :] <<= dst_ub
                return dst_gm
        elif opname == "cgmin":

            @_A2_TEST.kernel()
            def a2_group_reduce_g_stride_kernel(src_gm, dst_gm, rows):
                src_ub = _A2_TEST.Tensor(_A2_TEST.DT.float, [4, 64], _A2_TEST.Position.UB)
                dst_ub = _A2_TEST.Tensor(_A2_TEST.DT.float, [4, 64], _A2_TEST.Position.UB)
                rows_per_vec = _A2_TEST.CeilDiv(rows, _A2_TEST.GetVecNum())
                begin = _A2_TEST.Var(rows_per_vec * _A2_TEST.GetVecIdx())
                end = _A2_TEST.Min(begin + rows_per_vec, rows)
                with _A2_TEST.auto_sync():
                    src_ub <<= src_gm[begin:end, :]
                    dst_ub <<= dst_gm[begin:end, :]
                    _A2_TEST.cgmin(
                        dst_ub,
                        src_ub,
                        repeat=2,
                        dst_rep_stride=2,
                        src_blk_stride=2,
                        src_rep_stride=8,
                    )
                    dst_gm[begin:end, :] <<= dst_ub
                return dst_gm
        else:

            @_A2_TEST.kernel()
            def a2_group_reduce_g_stride_kernel(src_gm, dst_gm, rows):
                src_ub = _A2_TEST.Tensor(_A2_TEST.DT.float, [4, 64], _A2_TEST.Position.UB)
                dst_ub = _A2_TEST.Tensor(_A2_TEST.DT.float, [4, 64], _A2_TEST.Position.UB)
                rows_per_vec = _A2_TEST.CeilDiv(rows, _A2_TEST.GetVecNum())
                begin = _A2_TEST.Var(rows_per_vec * _A2_TEST.GetVecIdx())
                end = _A2_TEST.Min(begin + rows_per_vec, rows)
                with _A2_TEST.auto_sync():
                    src_ub <<= src_gm[begin:end, :]
                    dst_ub <<= dst_gm[begin:end, :]
                    _A2_TEST.cgadd(
                        dst_ub,
                        src_ub,
                        repeat=2,
                        dst_rep_stride=2,
                        src_blk_stride=2,
                        src_rep_stride=8,
                    )
                    dst_gm[begin:end, :] <<= dst_ub
                return dst_gm

        rows = _vec_num_for_device() * 4
        src_gm = torch.linspace(-20.0, 60.0, steps=rows * 64, dtype=torch.float32).reshape(rows, 64).contiguous()
        dst_gm = torch.full((rows, 64), -777.0, dtype=torch.float32).contiguous()
        dst_gm_init = dst_gm.clone()
        out = _A2_TEST.OpExec(a2_group_reduce_g_stride_kernel, simulator=True)(src_gm, dst_gm, rows)
        expected = dst_gm_init.clone()
        for begin in range(0, rows, 4):
            expected[begin : begin + 4, :] = _reference_group_reduce_layout(
                opname,
                dst_gm_init[begin : begin + 4, :].reshape(-1),
                src_gm[begin : begin + 4, :].reshape(-1),
                repeat=2,
                dst_rep_stride=2,
                src_blk_stride=2,
                src_rep_stride=8,
            ).reshape(4, 64)
        torch.testing.assert_close(out, expected, rtol=1e-5, atol=1e-5)
    finally:
        _restore_a2(saved_device_type, saved_ns)


def test_a2_cpadd_simulator_kernel_with_explicit_src_dst_rep_stride() -> None:
    saved_device_type, saved_ns = _install_a2()
    try:

        @_A2_TEST.kernel()
        def a2_cpadd_stride_kernel(src_gm, dst_gm, rows):
            src_ub = _A2_TEST.Tensor(_A2_TEST.DT.float, [4, 64], _A2_TEST.Position.UB)
            dst_ub = _A2_TEST.Tensor(_A2_TEST.DT.float, [4, 64], _A2_TEST.Position.UB)
            rows_per_vec = _A2_TEST.CeilDiv(rows, _A2_TEST.GetVecNum())
            begin = _A2_TEST.Var(rows_per_vec * _A2_TEST.GetVecIdx())
            end = _A2_TEST.Min(begin + rows_per_vec, rows)
            with _A2_TEST.auto_sync():
                src_ub <<= src_gm[begin:end, :]
                dst_ub <<= dst_gm[begin:end, :]
                _A2_TEST.cpadd(
                    dst_ub,
                    src_ub,
                    repeat=2,
                    dst_rep_stride=2,
                    src_blk_stride=2,
                    src_rep_stride=8,
                )
                dst_gm[begin:end, :] <<= dst_ub
            return dst_gm

        rows = _vec_num_for_device() * 4
        src_gm = torch.arange(rows * 64, dtype=torch.float32).reshape(rows, 64).contiguous()
        dst_gm = torch.full((rows, 64), -777.0, dtype=torch.float32).contiguous()
        dst_gm_init = dst_gm.clone()
        out = _A2_TEST.OpExec(a2_cpadd_stride_kernel, simulator=True)(src_gm, dst_gm, rows)
        expected = dst_gm_init.clone()
        for begin in range(0, rows, 4):
            expected[begin : begin + 4, :] = _reference_group_reduce_layout(
                "cpadd",
                dst_gm_init[begin : begin + 4, :].reshape(-1),
                src_gm[begin : begin + 4, :].reshape(-1),
                repeat=2,
                dst_rep_stride=2,
                src_blk_stride=2,
                src_rep_stride=8,
            ).reshape(4, 64)
        torch.testing.assert_close(out, expected, rtol=1e-5, atol=1e-5)
    finally:
        _restore_a2(saved_device_type, saved_ns)


def test_sim_vec_dispatches_gather_and_executes_byte_offsets() -> None:
    saved_device_type, saved_ns = _install_a2()
    try:
        with _GlobalContextGuard():
            vec = Vec(
                core_idx=0,
                core_num=1,
                sub_block_idx=0,
                l1=torch.empty((256 * 1024,), dtype=torch.uint8),
                ub=torch.empty((256 * 1024,), dtype=torch.uint8),
            )
            src = Tensor(_A2_TEST.DT.float, [4, 64], _A2_TEST.Position.UB, name="src_gather_ub")
            offset = Tensor(
                _A2_TEST.DT.uint32,
                [4, 64],
                _A2_TEST.Position.UB,
                name="offset_gather_ub",
            )
            dst = Tensor(_A2_TEST.DT.float, [4, 64], _A2_TEST.Position.UB, name="dst_gather_ub")
            src_view = torch.arange(256, dtype=torch.float32).contiguous()
            offset_pattern = (torch.arange(256, dtype=torch.int64) * 5) % 120
            offset_view = (offset_pattern * src_view.element_size()).to(torch.int32).contiguous()
            dst_view = torch.full((256,), -777.0, dtype=torch.float32).contiguous()
            vec.buffer_views[src.name] = _linear_view_from_pointer(src_view)
            vec.buffer_views[offset.name] = _linear_view_from_pointer(offset_view)
            vec.buffer_views[dst.name] = _linear_view_from_pointer(dst_view)

            vec._execute_inst(
                Instruction(
                    "gather",
                    dst=dst,
                    src=src,
                    offset=offset,
                    start_idx=16,
                    repeat=4,
                    dst_rep_stride=8,
                )
            )
            assert len(vec.v_pipe.instructions) == 1
            assert vec.v_pipe.instructions[0].opname == "gather"
            vec._execute_pipes()

            expected = _reference_gather_layout(
                torch.full((256,), -777.0, dtype=torch.float32),
                src_view,
                offset_view,
                16,
                4,
                8,
            )
            torch.testing.assert_close(dst_view, expected, rtol=1e-5, atol=1e-5)
    finally:
        _restore_a2(saved_device_type, saved_ns)


def test_sim_vec_dispatches_scatter_and_executes_byte_offsets() -> None:
    saved_device_type, saved_ns = _install_a2()
    try:
        with _GlobalContextGuard():
            vec = Vec(
                core_idx=0,
                core_num=1,
                sub_block_idx=0,
                l1=torch.empty((256 * 1024,), dtype=torch.uint8),
                ub=torch.empty((256 * 1024,), dtype=torch.uint8),
            )
            dst = Tensor(_A2_TEST.DT.float, [4, 64], _A2_TEST.Position.UB, name="dst_scatter_ub")
            src = Tensor(_A2_TEST.DT.float, [4, 64], _A2_TEST.Position.UB, name="src_scatter_ub")
            offset = Tensor(
                _A2_TEST.DT.uint32,
                [4, 64],
                _A2_TEST.Position.UB,
                name="offset_scatter_ub",
            )
            dst_view = torch.full((512,), -777.0, dtype=torch.float32).contiguous()
            src_view = torch.arange(256, dtype=torch.float32).contiguous()
            offset_pattern = (torch.arange(256, dtype=torch.int64) * 5) % 120
            offset_view = (offset_pattern * src_view.element_size()).to(torch.int32).contiguous()
            vec.buffer_views[dst.name] = _linear_view_from_pointer(dst_view)
            vec.buffer_views[src.name] = _linear_view_from_pointer(src_view)
            vec.buffer_views[offset.name] = _linear_view_from_pointer(offset_view)

            vec._execute_inst(
                Instruction(
                    "scatter",
                    dst=dst,
                    src=src,
                    offset=offset,
                    start_idx=16,
                    repeat=4,
                    src_rep_stride=8,
                )
            )
            assert len(vec.v_pipe.instructions) == 1
            assert vec.v_pipe.instructions[0].opname == "scatter"
            vec._execute_pipes()

            expected = _reference_scatter_layout(
                torch.full((512,), -777.0, dtype=torch.float32),
                src_view,
                offset_view,
                16,
                4,
                8,
            )
            torch.testing.assert_close(dst_view, expected, rtol=1e-5, atol=1e-5)
    finally:
        _restore_a2(saved_device_type, saved_ns)


def test_sim_vec_dispatches_compare_and_executes_contiguous_dst_mask() -> None:
    saved_device_type, saved_ns = _install_a2()
    try:
        with _GlobalContextGuard():
            vec = Vec(
                core_idx=0,
                core_num=1,
                sub_block_idx=0,
                l1=torch.empty((256 * 1024,), dtype=torch.uint8),
                ub=torch.empty((256 * 1024,), dtype=torch.uint8),
            )
            dst = Tensor(_A2_TEST.DT.int8, [4, 64], _A2_TEST.Position.UB, name="dst_cmp_ub")
            src1 = Tensor(_A2_TEST.DT.float, [4, 64], _A2_TEST.Position.UB, name="src1_cmp_ub")
            src2 = Tensor(_A2_TEST.DT.float, [4, 64], _A2_TEST.Position.UB, name="src2_cmp_ub")
            dst_view = torch.full((256,), -3, dtype=torch.int8).contiguous()
            src1_view = torch.linspace(-10.0, 70.0, steps=256, dtype=torch.float32).contiguous()
            src2_view = torch.linspace(5.0, 55.0, steps=256, dtype=torch.float32).contiguous()
            vec.buffer_views[dst.name] = _linear_view_from_pointer(dst_view)
            vec.buffer_views[src1.name] = _linear_view_from_pointer(src1_view)
            vec.buffer_views[src2.name] = _linear_view_from_pointer(src2_view)

            vec._execute_inst(
                Instruction(
                    "compare",
                    dst=dst,
                    src1=src1,
                    src2=src2,
                    mode=CompareMode.GT,
                    repeat=4,
                    dst_blk_stride=99,
                    src1_blk_stride=1,
                    src2_blk_stride=1,
                    dst_rep_stride=77,
                    src1_rep_stride=8,
                    src2_rep_stride=8,
                )
            )
            assert len(vec.v_pipe.instructions) == 1
            assert vec.v_pipe.instructions[0].opname == "compare"
            vec._execute_pipes()

            expected = _reference_compare_layout(
                torch.full((256,), -3, dtype=torch.int8),
                src1_view,
                src2_view,
                "GT",
                4,
                1,
                1,
                8,
                8,
            )
            torch.testing.assert_close(dst_view, expected, rtol=0.0, atol=0.0)
    finally:
        _restore_a2(saved_device_type, saved_ns)


def test_sim_vec_dispatches_compare_scalar_and_executes_contiguous_dst_mask() -> None:
    saved_device_type, saved_ns = _install_a2()
    try:
        with _GlobalContextGuard():
            vec = Vec(
                core_idx=0,
                core_num=1,
                sub_block_idx=0,
                l1=torch.empty((256 * 1024,), dtype=torch.uint8),
                ub=torch.empty((256 * 1024,), dtype=torch.uint8),
            )
            dst = Tensor(_A2_TEST.DT.int8, [4, 64], _A2_TEST.Position.UB, name="dst_cmps_ub")
            src1 = Tensor(_A2_TEST.DT.float, [4, 64], _A2_TEST.Position.UB, name="src1_cmps_ub")
            dst_view = torch.full((256,), -3, dtype=torch.int8).contiguous()
            src1_view = torch.linspace(-10.0, 70.0, steps=256, dtype=torch.float32).contiguous()
            vec.buffer_views[dst.name] = _linear_view_from_pointer(dst_view)
            vec.buffer_views[src1.name] = _linear_view_from_pointer(src1_view)

            vec._execute_inst(
                Instruction(
                    "compare_scalar",
                    dst=dst,
                    src1=src1,
                    src2=12.5,
                    mode=CompareMode.LE,
                    repeat=4,
                    dst_blk_stride=99,
                    src1_blk_stride=1,
                    dst_rep_stride=77,
                    src1_rep_stride=8,
                )
            )
            assert len(vec.v_pipe.instructions) == 1
            assert vec.v_pipe.instructions[0].opname == "compare_scalar"
            vec._execute_pipes()

            expected = _reference_compare_scalar_layout(
                torch.full((256,), -3, dtype=torch.int8),
                src1_view,
                12.5,
                "LE",
                4,
                1,
                8,
            )
            torch.testing.assert_close(dst_view, expected, rtol=0.0, atol=0.0)
    finally:
        _restore_a2(saved_device_type, saved_ns)


@pytest.mark.parametrize("scalar_rhs", [None, 3.5])
def test_sim_vec_dispatches_select_and_executes_stride_semantics(scalar_rhs) -> None:
    saved_device_type, saved_ns = _install_a2()
    try:
        with _GlobalContextGuard():
            vec = Vec(
                core_idx=0,
                core_num=1,
                sub_block_idx=0,
                l1=torch.empty((256 * 1024,), dtype=torch.uint8),
                ub=torch.empty((256 * 1024,), dtype=torch.uint8),
            )
            dst = Tensor(_A2_TEST.DT.float, [4, 64], _A2_TEST.Position.UB, name="dst_sel_ub")
            selmask = Tensor(_A2_TEST.DT.uint8, [4, 64], _A2_TEST.Position.UB, name="mask_sel_ub")
            src1 = Tensor(_A2_TEST.DT.float, [4, 64], _A2_TEST.Position.UB, name="src1_sel_ub")
            dst_view = torch.full((512,), -777.0, dtype=torch.float32).contiguous()
            mask_view = ((torch.arange(256, dtype=torch.int64) % 3) == 0).to(torch.uint8).contiguous()
            src1_view = torch.linspace(-20.0, 40.0, steps=256, dtype=torch.float32).contiguous()
            vec.buffer_views[dst.name] = _linear_view_from_pointer(dst_view)
            vec.buffer_views[selmask.name] = _linear_view_from_pointer(mask_view)
            vec.buffer_views[src1.name] = _linear_view_from_pointer(src1_view)

            if scalar_rhs is None:
                src2 = Tensor(_A2_TEST.DT.float, [4, 64], _A2_TEST.Position.UB, name="src2_sel_ub")
                src2_view = torch.linspace(5.0, 90.0, steps=320, dtype=torch.float32).contiguous()
                vec.buffer_views[src2.name] = _linear_view_from_pointer(src2_view)
                vec._execute_inst(
                    Instruction(
                        "select",
                        dst=dst,
                        selmask=selmask,
                        src1=src1,
                        src2=src2,
                        mode="TENSOR_TENSOR",
                        repeat=4,
                        dst_blk_stride=2,
                        src1_blk_stride=1,
                        src2_blk_stride=1,
                        dst_rep_stride=8,
                        src1_rep_stride=8,
                        src2_rep_stride=8,
                    )
                )
                expected = _reference_select_layout(
                    torch.full((512,), -777.0, dtype=torch.float32),
                    mask_view,
                    src1_view,
                    src2_view,
                    4,
                    2,
                    1,
                    1,
                    8,
                    8,
                    8,
                )
            else:
                vec._execute_inst(
                    Instruction(
                        "select",
                        dst=dst,
                        selmask=selmask,
                        src1=src1,
                        src2=scalar_rhs,
                        mode="TENSOR_SCALAR",
                        repeat=4,
                        dst_blk_stride=2,
                        src1_blk_stride=1,
                        src2_blk_stride=1,
                        dst_rep_stride=8,
                        src1_rep_stride=8,
                        src2_rep_stride=8,
                    )
                )
                expected = _reference_select_layout(
                    torch.full((512,), -777.0, dtype=torch.float32),
                    mask_view,
                    src1_view,
                    scalar_rhs,
                    4,
                    2,
                    1,
                    1,
                    8,
                    8,
                    8,
                )
            assert len(vec.v_pipe.instructions) == 1
            assert vec.v_pipe.instructions[0].opname == "select"
            vec._execute_pipes()
            torch.testing.assert_close(dst_view, expected, rtol=1e-5, atol=1e-5)
    finally:
        _restore_a2(saved_device_type, saved_ns)
