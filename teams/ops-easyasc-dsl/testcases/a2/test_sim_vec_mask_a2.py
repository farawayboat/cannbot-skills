import importlib

import torch

from easyasc import globvars
from easyasc.simulator.pipe_base import SimInstruction
from easyasc.simulator.pipe_v import VPipe
from easyasc.simulator.vec import Vec
from easyasc.utils.Tensor import Tensor
from easyasc.utils.instruction import Instruction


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


def _expected_mask_from_parts(low: int, high: int) -> torch.Tensor:
    mask = torch.ones((256,), dtype=torch.uint8)
    for bit in range(64):
        mask[bit] = (low >> bit) & 1
        mask[64 + bit] = (high >> bit) & 1
    return mask


def _mask_prefix(elems: int, enabled_count: int) -> tuple[int, int]:
    low = 0
    high = 0
    for idx in range(min(enabled_count, elems)):
        if idx < 64:
            low |= 1 << idx
        else:
            high |= 1 << (idx - 64)
    return low, high


def _suffix_invalid_mask(valid_count: int, lanes: int = 64) -> int:
    mask = 0
    invalid_count = lanes - valid_count
    for _ in range(invalid_count):
        mask = mask * 2 + 1
    for _ in range(valid_count):
        mask = mask * 2
    return mask


def test_sim_vpipe_set_mask_and_reset_mask_maintain_vector_mask_state() -> None:
    pipe = VPipe(core_idx=0, call_micro_executor=lambda instruction: None)
    torch.testing.assert_close(pipe.current_mask, torch.ones((256,), dtype=torch.uint8), rtol=0.0, atol=0.0)

    low = 0x8000000000000001
    high = 0x0000000000000003
    pipe.execute_instruction(
        SimInstruction(
            opname="set_mask",
            args={"low": low, "high": high},
            tensors={},
            tensor_dtypes={},
        )
    )
    expected = _expected_mask_from_parts(low, high)
    torch.testing.assert_close(pipe.current_mask, expected, rtol=0.0, atol=0.0)

    pipe.execute_instruction(SimInstruction(opname="reset_mask", args={}, tensors={}, tensor_dtypes={}))
    torch.testing.assert_close(pipe.current_mask, torch.ones((256,), dtype=torch.uint8), rtol=0.0, atol=0.0)


def test_sim_vec_dispatches_set_mask_and_reset_mask() -> None:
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
            low = 0xAAAAAAAAAAAAAAAA
            high = 0x5555555555555555
            vec._execute_inst(Instruction("set_mask", low=low, high=high))
            assert len(vec.v_pipe.instructions) == 1
            assert vec.v_pipe.instructions[0].opname == "set_mask"
            vec._execute_pipes()
            torch.testing.assert_close(
                vec.vector_mask,
                _expected_mask_from_parts(low, high),
                rtol=0.0,
                atol=0.0,
            )

            vec._execute_inst(Instruction("reset_mask"))
            assert len(vec.v_pipe.instructions) == 1
            assert vec.v_pipe.instructions[0].opname == "reset_mask"
            vec._execute_pipes()
            torch.testing.assert_close(
                vec.vector_mask,
                torch.ones((256,), dtype=torch.uint8),
                rtol=0.0,
                atol=0.0,
            )
    finally:
        _restore_a2(saved_device_type, saved_ns)


def test_a2_vecmask_stub_emits_low_and_high_parts() -> None:
    saved_device_type, saved_ns = _install_a2()
    try:

        @_A2_TEST.kernel()
        def vecmask_stub_only():
            _A2_TEST.set_mask(0x5, 0xA)
            _A2_TEST.reset_mask()

        vecmask_stub_only()
        mask_insts = [inst for inst in vecmask_stub_only.instructions if inst.opname in ("set_mask", "reset_mask")]
        assert [inst.opname for inst in mask_insts] == ["set_mask", "reset_mask"]
        assert mask_insts[0].kwargs.get("low") == 0xA
        assert mask_insts[0].kwargs.get("high") == 0x5
    finally:
        _restore_a2(saved_device_type, saved_ns)


def test_sim_vpipe_mask_gates_unary_writeback_for_float_and_half() -> None:
    for dtype in (torch.float32, torch.float16):
        pipe = VPipe(core_idx=0, call_micro_executor=lambda instruction: None)
        elems = 256 // torch.tensor([], dtype=dtype).element_size()
        low, high = _mask_prefix(elems, elems // 2)
        pipe.execute_instruction(
            SimInstruction(
                opname="set_mask",
                args={"low": low, "high": high},
                tensors={},
                tensor_dtypes={},
            )
        )

        src = torch.linspace(-8.0, 8.0, steps=elems, dtype=torch.float32).to(dtype).contiguous()
        dst = torch.full((elems,), -7, dtype=dtype).contiguous()
        pipe.execute_instruction(
            SimInstruction(
                opname="relu",
                args={
                    "repeat": 1,
                    "dst_blk_stride": 1,
                    "src_blk_stride": 1,
                    "dst_rep_stride": 8,
                    "src_rep_stride": 8,
                },
                tensors={"dst": dst, "src": src},
                tensor_dtypes={
                    "dst": "float" if dtype == torch.float32 else "half",
                    "src": "float" if dtype == torch.float32 else "half",
                },
            )
        )
        expected = torch.where(
            _expected_mask_from_parts(low, high)[:elems].to(torch.bool),
            torch.clamp_min(src, 0),
            torch.full((elems,), -7, dtype=dtype),
        )
        torch.testing.assert_close(dst, expected, rtol=1e-3, atol=1e-3)


def test_sim_vpipe_mask_gates_binary_and_unaryscalar_writeback() -> None:
    pipe = VPipe(core_idx=0, call_micro_executor=lambda instruction: None)
    low, high = _mask_prefix(64, 16)
    pipe.execute_instruction(
        SimInstruction(
            opname="set_mask",
            args={"low": low, "high": high},
            tensors={},
            tensor_dtypes={},
        )
    )

    src1 = torch.linspace(1.0, 64.0, steps=64, dtype=torch.float32).contiguous()
    src2 = torch.linspace(101.0, 164.0, steps=64, dtype=torch.float32).contiguous()
    dst = torch.full((64,), -9.0, dtype=torch.float32).contiguous()
    pipe.execute_instruction(
        SimInstruction(
            opname="add",
            args={
                "repeat": 1,
                "dst_blk_stride": 1,
                "src1_blk_stride": 1,
                "src2_blk_stride": 1,
                "dst_rep_stride": 8,
                "src1_rep_stride": 8,
                "src2_rep_stride": 8,
            },
            tensors={"dst": dst, "src1": src1, "src2": src2},
            tensor_dtypes={"dst": "float", "src1": "float", "src2": "float"},
        )
    )
    expected_after_add = torch.where(
        _expected_mask_from_parts(low, high)[:64].to(torch.bool),
        src1 + src2,
        torch.full((64,), -9.0, dtype=torch.float32),
    )
    torch.testing.assert_close(dst, expected_after_add, rtol=1e-5, atol=1e-5)

    pipe.execute_instruction(
        SimInstruction(
            opname="adds",
            args={
                "val": 5.0,
                "repeat": 1,
                "dst_blk_stride": 1,
                "src_blk_stride": 1,
                "dst_rep_stride": 8,
                "src_rep_stride": 8,
            },
            tensors={"dst": dst, "src": src1},
            tensor_dtypes={"dst": "float", "src": "float"},
        )
    )
    expected_after_adds = torch.where(
        _expected_mask_from_parts(low, high)[:64].to(torch.bool),
        src1 + 5.0,
        expected_after_add,
    )
    torch.testing.assert_close(dst, expected_after_adds, rtol=1e-5, atol=1e-5)


def test_sim_vpipe_mask_gates_dup_writeback() -> None:
    pipe = VPipe(core_idx=0, call_micro_executor=lambda instruction: None)
    low, high = _mask_prefix(64, 16)
    pipe.execute_instruction(
        SimInstruction(
            opname="set_mask",
            args={"low": low, "high": high},
            tensors={},
            tensor_dtypes={},
        )
    )
    dst = torch.full((64,), -4.0, dtype=torch.float32).contiguous()
    pipe.execute_instruction(
        SimInstruction(
            opname="dup",
            args={
                "src": 3.5,
                "repeat": 1,
                "dst_blk_stride": 1,
                "dst_rep_stride": 8,
            },
            tensors={"dst": dst},
            tensor_dtypes={"dst": "float"},
        )
    )
    expected = torch.where(
        _expected_mask_from_parts(low, high)[:64].to(torch.bool),
        torch.full((64,), 3.5, dtype=torch.float32),
        torch.full((64,), -4.0, dtype=torch.float32),
    )
    torch.testing.assert_close(dst, expected, rtol=1e-5, atol=1e-5)


def test_sim_vpipe_dup_suffix_invalid_mask_targets_tail_columns() -> None:
    for valid_cols in (0, 10, 63, 64):
        low = _suffix_invalid_mask(valid_cols)
        pipe = VPipe(core_idx=0, call_micro_executor=lambda instruction: None)
        pipe.execute_instruction(
            SimInstruction(
                opname="set_mask",
                args={"low": low, "high": 0},
                tensors={},
                tensor_dtypes={},
            )
        )

        dst = torch.full((64,), 0.0, dtype=torch.float32).contiguous()
        pipe.execute_instruction(
            SimInstruction(
                opname="dup",
                args={
                    "src": float("-inf"),
                    "repeat": 1,
                    "dst_blk_stride": 1,
                    "dst_rep_stride": 8,
                },
                tensors={"dst": dst},
                tensor_dtypes={"dst": "float"},
            )
        )

        masked_cols = torch.nonzero(torch.isneginf(dst), as_tuple=False).flatten().tolist()
        assert masked_cols == list(range(valid_cols, 64))


def test_sim_vpipe_cast_mask_uses_wider_dtype_logical_domain_and_preserves_old_dst() -> None:
    pipe = VPipe(core_idx=0, call_micro_executor=lambda instruction: None)
    low, high = _mask_prefix(64, 16)
    pipe.execute_instruction(
        SimInstruction(
            opname="set_mask",
            args={"low": low, "high": high},
            tensors={},
            tensor_dtypes={},
        )
    )
    mask = _expected_mask_from_parts(low, high)[:64].to(torch.bool)

    src_f32 = torch.linspace(-8.0, 8.0, steps=64, dtype=torch.float32).contiguous()
    dst_f16 = torch.full((64,), -3.0, dtype=torch.float16).contiguous()
    pipe.execute_instruction(
        SimInstruction(
            opname="cast",
            args={
                "mode": "CAST_NONE",
                "repeat": 1,
                "dst_blk_stride": 97,
                "src_blk_stride": 53,
                "dst_rep_stride": 4,
                "src_rep_stride": 8,
            },
            tensors={"dst": dst_f16, "src": src_f32},
            tensor_dtypes={"dst": "half", "src": "float"},
        )
    )
    expected_f16 = torch.where(mask, src_f32.to(torch.float16), torch.full((64,), -3.0, dtype=torch.float16))
    torch.testing.assert_close(dst_f16, expected_f16, rtol=1e-3, atol=1e-3)

    src_f16 = torch.linspace(-4.0, 4.0, steps=64, dtype=torch.float32).to(torch.float16).contiguous()
    dst_f32 = torch.full((64,), 11.0, dtype=torch.float32).contiguous()
    pipe.execute_instruction(
        SimInstruction(
            opname="cast",
            args={
                "mode": "CAST_NONE",
                "repeat": 1,
                "dst_blk_stride": 97,
                "src_blk_stride": 53,
                "dst_rep_stride": 8,
                "src_rep_stride": 4,
            },
            tensors={"dst": dst_f32, "src": src_f16},
            tensor_dtypes={"dst": "float", "src": "half"},
        )
    )
    expected_f32 = torch.where(mask, src_f16.to(torch.float32), torch.full((64,), 11.0, dtype=torch.float32))
    torch.testing.assert_close(dst_f32, expected_f32, rtol=1e-5, atol=1e-5)

    pipe.execute_instruction(
        SimInstruction(opname="set_mask", args={"low": 0, "high": 0}, tensors={}, tensor_dtypes={})
    )
    dst_all_zero = torch.full((64,), 5.0, dtype=torch.float16).contiguous()
    pipe.execute_instruction(
        SimInstruction(
            opname="cast",
            args={
                "mode": "CAST_NONE",
                "repeat": 1,
                "dst_blk_stride": 97,
                "src_blk_stride": 53,
                "dst_rep_stride": 4,
                "src_rep_stride": 8,
            },
            tensors={"dst": dst_all_zero, "src": src_f32},
            tensor_dtypes={"dst": "half", "src": "float"},
        )
    )
    torch.testing.assert_close(dst_all_zero, torch.full((64,), 5.0, dtype=torch.float16), rtol=0.0, atol=0.0)


def test_sim_vec_mask_gates_relu_and_reset_restores_full_writeback() -> None:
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
            dst = Tensor(_A2_TEST.DT.float, [4, 64], _A2_TEST.Position.UB, name="dst_mask_relu")
            src = Tensor(_A2_TEST.DT.float, [4, 64], _A2_TEST.Position.UB, name="src_mask_relu")
            dst_view = torch.full((256,), -6.0, dtype=torch.float32).contiguous()
            src_view = torch.linspace(-20.0, 20.0, steps=256, dtype=torch.float32).contiguous()
            vec.buffer_views[dst.name] = dst_view
            vec.buffer_views[src.name] = src_view

            low, high = _mask_prefix(64, 16)
            vec._execute_inst(Instruction("set_mask", low=low, high=high))
            vec._execute_inst(
                Instruction(
                    "relu",
                    dst=dst,
                    src=src,
                    repeat=4,
                    dst_blk_stride=1,
                    src_blk_stride=1,
                    dst_rep_stride=8,
                    src_rep_stride=8,
                )
            )
            vec._execute_pipes()
            masked_expected = torch.where(
                _expected_mask_from_parts(low, high)[:64].repeat(4).to(torch.bool),
                torch.clamp_min(src_view, 0),
                torch.full((256,), -6.0, dtype=torch.float32),
            )
            torch.testing.assert_close(dst_view, masked_expected, rtol=1e-5, atol=1e-5)

            vec._execute_inst(Instruction("reset_mask"))
            vec._execute_inst(
                Instruction(
                    "relu",
                    dst=dst,
                    src=src,
                    repeat=4,
                    dst_blk_stride=1,
                    src_blk_stride=1,
                    dst_rep_stride=8,
                    src_rep_stride=8,
                )
            )
            vec._execute_pipes()
            torch.testing.assert_close(dst_view, torch.clamp_min(src_view, 0), rtol=1e-5, atol=1e-5)
    finally:
        _restore_a2(saved_device_type, saved_ns)


def test_sim_vpipe_mask_applies_additive_group_reduce_semantics() -> None:
    pipe = VPipe(core_idx=0, call_micro_executor=lambda instruction: None)
    low, high = _mask_prefix(64, 16)
    pipe.execute_instruction(
        SimInstruction(
            opname="set_mask",
            args={"low": low, "high": high},
            tensors={},
            tensor_dtypes={},
        )
    )
    src = torch.arange(64, dtype=torch.float32).contiguous()
    mask = _expected_mask_from_parts(low, high)[:64].to(torch.bool)
    masked_src = torch.where(mask, src, torch.zeros_like(src))

    dst_cadd = torch.full((8,), -1.0, dtype=torch.float32).contiguous()
    pipe.execute_instruction(
        SimInstruction(
            opname="cadd",
            args={
                "repeat": 1,
                "dst_rep_stride": 1,
                "src_blk_stride": 1,
                "src_rep_stride": 8,
            },
            tensors={"dst": dst_cadd, "src": src},
            tensor_dtypes={"dst": "float", "src": "float"},
        )
    )
    assert float(dst_cadd[0].item()) == float(torch.sum(masked_src).item())

    pipe.execute_instruction(
        SimInstruction(opname="set_mask", args={"low": 0, "high": 0}, tensors={}, tensor_dtypes={})
    )
    dst_cadd_all_zero = torch.full((8,), 123.0, dtype=torch.float32).contiguous()
    pipe.execute_instruction(
        SimInstruction(
            opname="cadd",
            args={
                "repeat": 1,
                "dst_rep_stride": 1,
                "src_blk_stride": 1,
                "src_rep_stride": 8,
            },
            tensors={"dst": dst_cadd_all_zero, "src": src},
            tensor_dtypes={"dst": "float", "src": "float"},
        )
    )
    torch.testing.assert_close(
        dst_cadd_all_zero,
        torch.full((8,), 123.0, dtype=torch.float32),
        rtol=0.0,
        atol=0.0,
    )

    pipe.execute_instruction(
        SimInstruction(
            opname="set_mask",
            args={"low": low, "high": high},
            tensors={},
            tensor_dtypes={},
        )
    )
    dst_cgadd = torch.full((8,), -1.0, dtype=torch.float32).contiguous()
    pipe.execute_instruction(
        SimInstruction(
            opname="cgadd",
            args={
                "repeat": 1,
                "dst_rep_stride": 1,
                "src_blk_stride": 1,
                "src_rep_stride": 8,
            },
            tensors={"dst": dst_cgadd, "src": src},
            tensor_dtypes={"dst": "float", "src": "float"},
        )
    )
    expected_cgadd = torch.full((8,), -1.0, dtype=torch.float32)
    block_mask = mask.reshape(8, 8)
    block_src = masked_src.reshape(8, 8)
    for blk in range(8):
        if bool(torch.any(block_mask[blk]).item()):
            expected_cgadd[blk] = torch.sum(block_src[blk])
    torch.testing.assert_close(dst_cgadd, expected_cgadd, rtol=1e-5, atol=1e-5)

    dst_cpadd = torch.full((32,), -1.0, dtype=torch.float32).contiguous()
    pipe.execute_instruction(
        SimInstruction(
            opname="cpadd",
            args={
                "repeat": 1,
                "dst_rep_stride": 1,
                "src_blk_stride": 1,
                "src_rep_stride": 8,
            },
            tensors={"dst": dst_cpadd, "src": src},
            tensor_dtypes={"dst": "float", "src": "float"},
        )
    )
    expected_cpadd = masked_src.reshape(32, 2).sum(dim=1)
    torch.testing.assert_close(dst_cpadd, expected_cpadd, rtol=1e-5, atol=1e-5)


def test_sim_vpipe_mask_sets_src_slots_to_neginf_for_cmax_and_cgmax() -> None:
    pipe = VPipe(core_idx=0, call_micro_executor=lambda instruction: None)
    low = (1 << 4) - 1  # only first 4 float lanes enabled in block0
    high = 0
    pipe.execute_instruction(
        SimInstruction(
            opname="set_mask",
            args={"low": low, "high": high},
            tensors={},
            tensor_dtypes={},
        )
    )
    src = torch.arange(64, dtype=torch.float32).contiguous()
    mask = _expected_mask_from_parts(low, high)[:64].to(torch.bool)
    neginf_masked_src = torch.where(mask, src, torch.full_like(src, float("-inf")))

    dst_cmax = torch.full((8,), 123.0, dtype=torch.float32).contiguous()
    pipe.execute_instruction(
        SimInstruction(
            opname="cmax",
            args={
                "repeat": 1,
                "dst_rep_stride": 1,
                "src_blk_stride": 1,
                "src_rep_stride": 8,
            },
            tensors={"dst": dst_cmax, "src": src},
            tensor_dtypes={"dst": "float", "src": "float"},
        )
    )
    assert float(dst_cmax[0].item()) == float(torch.max(neginf_masked_src).item())

    dst_cgmax = torch.full((8,), 123.0, dtype=torch.float32).contiguous()
    pipe.execute_instruction(
        SimInstruction(
            opname="cgmax",
            args={
                "repeat": 1,
                "dst_rep_stride": 1,
                "src_blk_stride": 1,
                "src_rep_stride": 8,
            },
            tensors={"dst": dst_cgmax, "src": src},
            tensor_dtypes={"dst": "float", "src": "float"},
        )
    )
    expected_cgmax = torch.full((8,), 123.0, dtype=torch.float32)
    block_mask = mask.reshape(8, 8)
    block_src = neginf_masked_src.reshape(8, 8)
    for blk in range(8):
        if bool(torch.any(block_mask[blk]).item()):
            expected_cgmax[blk] = torch.max(block_src[blk])
    torch.testing.assert_close(dst_cgmax, expected_cgmax, rtol=1e-5, atol=1e-5)


def test_sim_vpipe_mask_sets_src_slots_to_posinf_for_cmin_and_cgmin() -> None:
    pipe = VPipe(core_idx=0, call_micro_executor=lambda instruction: None)
    low = (1 << 4) - 1  # only first 4 float lanes enabled in block0
    high = 0
    pipe.execute_instruction(
        SimInstruction(
            opname="set_mask",
            args={"low": low, "high": high},
            tensors={},
            tensor_dtypes={},
        )
    )
    src = torch.arange(64, dtype=torch.float32).contiguous()
    mask = _expected_mask_from_parts(low, high)[:64].to(torch.bool)
    posinf_masked_src = torch.where(mask, src, torch.full_like(src, float("inf")))

    dst_cmin = torch.full((8,), 123.0, dtype=torch.float32).contiguous()
    pipe.execute_instruction(
        SimInstruction(
            opname="cmin",
            args={
                "repeat": 1,
                "dst_rep_stride": 1,
                "src_blk_stride": 1,
                "src_rep_stride": 8,
            },
            tensors={"dst": dst_cmin, "src": src},
            tensor_dtypes={"dst": "float", "src": "float"},
        )
    )
    assert float(dst_cmin[0].item()) == float(torch.min(posinf_masked_src).item())

    dst_cgmin = torch.full((8,), 123.0, dtype=torch.float32).contiguous()
    pipe.execute_instruction(
        SimInstruction(
            opname="cgmin",
            args={
                "repeat": 1,
                "dst_rep_stride": 1,
                "src_blk_stride": 1,
                "src_rep_stride": 8,
            },
            tensors={"dst": dst_cgmin, "src": src},
            tensor_dtypes={"dst": "float", "src": "float"},
        )
    )
    expected_cgmin = torch.full((8,), 123.0, dtype=torch.float32)
    block_mask = mask.reshape(8, 8)
    block_src = posinf_masked_src.reshape(8, 8)
    for blk in range(8):
        if bool(torch.any(block_mask[blk]).item()):
            expected_cgmin[blk] = torch.min(block_src[blk])
    torch.testing.assert_close(dst_cgmin, expected_cgmin, rtol=1e-5, atol=1e-5)


def test_sim_vpipe_mask_all_zero_keeps_old_dst_for_cmax_cgmax_cmin_cgmin() -> None:
    pipe = VPipe(core_idx=0, call_micro_executor=lambda instruction: None)
    pipe.execute_instruction(
        SimInstruction(opname="set_mask", args={"low": 0, "high": 0}, tensors={}, tensor_dtypes={})
    )
    src = torch.arange(64, dtype=torch.float32).contiguous()

    dst_cmax = torch.full((8,), 321.0, dtype=torch.float32).contiguous()
    pipe.execute_instruction(
        SimInstruction(
            opname="cmax",
            args={
                "repeat": 1,
                "dst_rep_stride": 1,
                "src_blk_stride": 1,
                "src_rep_stride": 8,
            },
            tensors={"dst": dst_cmax, "src": src},
            tensor_dtypes={"dst": "float", "src": "float"},
        )
    )
    torch.testing.assert_close(dst_cmax, torch.full((8,), 321.0, dtype=torch.float32), rtol=0.0, atol=0.0)

    dst_cgmax = torch.full((8,), 321.0, dtype=torch.float32).contiguous()
    pipe.execute_instruction(
        SimInstruction(
            opname="cgmax",
            args={
                "repeat": 1,
                "dst_rep_stride": 1,
                "src_blk_stride": 1,
                "src_rep_stride": 8,
            },
            tensors={"dst": dst_cgmax, "src": src},
            tensor_dtypes={"dst": "float", "src": "float"},
        )
    )
    torch.testing.assert_close(dst_cgmax, torch.full((8,), 321.0, dtype=torch.float32), rtol=0.0, atol=0.0)

    dst_cmin = torch.full((8,), 321.0, dtype=torch.float32).contiguous()
    pipe.execute_instruction(
        SimInstruction(
            opname="cmin",
            args={
                "repeat": 1,
                "dst_rep_stride": 1,
                "src_blk_stride": 1,
                "src_rep_stride": 8,
            },
            tensors={"dst": dst_cmin, "src": src},
            tensor_dtypes={"dst": "float", "src": "float"},
        )
    )
    torch.testing.assert_close(dst_cmin, torch.full((8,), 321.0, dtype=torch.float32), rtol=0.0, atol=0.0)

    dst_cgmin = torch.full((8,), 321.0, dtype=torch.float32).contiguous()
    pipe.execute_instruction(
        SimInstruction(
            opname="cgmin",
            args={
                "repeat": 1,
                "dst_rep_stride": 1,
                "src_blk_stride": 1,
                "src_rep_stride": 8,
            },
            tensors={"dst": dst_cgmin, "src": src},
            tensor_dtypes={"dst": "float", "src": "float"},
        )
    )
    torch.testing.assert_close(dst_cgmin, torch.full((8,), 321.0, dtype=torch.float32), rtol=0.0, atol=0.0)
