"""
验证脚本：对 5 种算子类型各跑多个典型 case，检查 TilingData 合理性。

用法:  cd references/tiling && python3 verify_tiling.py
"""

import sys
import os

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(BASE, "broadcast", "fallback", "script"))
sys.path.insert(0, os.path.join(BASE, "conversion", "fallback", "script"))
sys.path.insert(0, os.path.join(BASE, "elewise", "fallback", "script"))
sys.path.insert(0, os.path.join(BASE, "reduction", "fallback", "script"))
sys.path.insert(0, os.path.join(BASE, "sort", "fallback", "script"))

from broadcast_tiling import compute_broadcast_tiling
from conversion_tiling import compute_conversion_tiling
from elewise_tiling import compute_elewise_tiling
from reduction_tiling import compute_reduction_tiling
from sort_tiling import compute_sort_tiling

PASS = 0
FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ✅ {name}")
    else:
        FAIL += 1
        msg = f"  ❌ {name}"
        if detail:
            msg += f"  —  {detail}"
        print(msg)


def section(title):
    print(f"\n{'='*60}")
    print(f"  {title}")
    print(f"{'='*60}")


# ============================================================
# 1. Broadcast
# ============================================================
section("1. Broadcast 广播类")

# --- Case 1a: OneDim — 同 shape 张量相加 → 合轴后单维 ---
r1 = compute_broadcast_tiling(
    input_shapes=[[1000, 256], [1000, 256]],
    output_shape=[1000, 256],
    dtype="fp16", is_dav3510=True,
)
print(f"\n  [Case 1a] Add(同shape) shape=[1000,256] → branch={r1.branch}")
check("合轴后为单维 (branch=onedim)", r1.branch == "onedim")
check("ub_former > 0", r1.ub_former > 0)
check(f"block_num({r1.block_num}) ≤ core_num({r1.core_num})", r1.block_num <= r1.core_num)
check(f"ub_tail({r1.ub_tail}) ≤ ub_former({r1.ub_former})", r1.ub_tail <= r1.ub_former)

# --- Case 1b: 多维广播 — Add(x=[4,3,8], y=[1,3,8]) ---
r2 = compute_broadcast_tiling(
    input_shapes=[[4, 3, 8], [1, 3, 8]],
    output_shape=[4, 3, 8],
    dtype="fp16", is_dav3510=True,
)
print(f"\n  [Case 1b] Add(x=[4,3,8], y=[1,3,8]) → branch={r2.branch}, strides={r2.input_strides}")
check("广播检测为 nddma 或 dynamic_ub", r2.branch in ("nddma_broadcast", "dynamic_ub"))
has_brc_stride = any(0 in s for s in r2.input_strides)
check("有广播轴 (stride=0)", has_brc_stride)
check("output_shape 合轴后非单维", len(r2.output_shape) > 1)
check("block_num ≤ core_num", r2.block_num <= r2.core_num)

# --- Case 1c: FP32 广播 ---
r3 = compute_broadcast_tiling(
    input_shapes=[[2, 1, 64], [2, 128, 64]],
    output_shape=[2, 128, 64],
    dtype="fp32", is_dav3510=True,
)
print(f"\n  [Case 1c] Mul([2,1,64], [2,128,64], fp32) → branch={r3.branch}")
check("FP32 正常路由", r3.branch in ("nddma_broadcast", "dynamic_ub", "onedim"))
check("ub_split_axis ≥ 0", r3.ub_split_axis >= 0)

# --- Case 1d: 标量广播 — Add(x=[1000], y=[1]) ---
r4 = compute_broadcast_tiling(
    input_shapes=[[1000], [1]],
    output_shape=[1000],
    dtype="fp16", is_dav3510=True,
)
print(f"\n  [Case 1d] Add([1000], [1]) 标量 → branch={r4.branch}, scalar_flags={r4.scalar_flags}")
check("标量广播走 onedim", r4.branch == "onedim")
check("检测到标量输入", any(r4.scalar_flags))

# --- Case 1e: 多维 OneDim 退化 — 所有维度 collapse 为1维 ---
r5 = compute_broadcast_tiling(
    input_shapes=[[2, 3, 4], [2, 3, 4]],
    output_shape=[2, 3, 4],
    dtype="bf16", is_dav3510=True,
)
print(f"\n  [Case 1e] Add(同shape [2,3,4], bf16) → branch={r5.branch}, shape_len={r5.shape_len}")
check("同shape合轴后可能仍为单维或走onedim",
      r5.branch == "onedim" or r5.shape_len == 1)


# ============================================================
# 2. Conversion (Small-Channel Transpose)
# ============================================================
section("2. Conversion 数据转换类")

# --- Case 2a: NCHW→NHWC, C=3 ---
r6 = compute_conversion_tiling(
    input_shape=[3, 224, 224], perm=[1, 2, 0],
    dtype="fp16",
)
print(f"\n  [Case 2a] Transpose [3,224,224]→[224,224,3]")
check("C=3 (small channel)", r6.C == 3)
check("N = 224*224 = 50176", r6.N == 50176)
check("tile_N 32对齐", r6.tile_N % 32 == 0)
check(f"repeats({r6.repeats}) ≤ 255", r6.repeats <= 255)
check(f"total_tiles({r6.total_tiles}) ≥ core_num({r6.core_num})",
      r6.total_tiles >= r6.core_num)
check(f"ub_bytes({r6.ub_bytes_per_tile}) ≤ ub_size({r6.ub_size})",
      r6.ub_bytes_per_tile <= r6.ub_size)

# --- Case 2b: 更小 transpose, [2,32,32]→[32,32,2] ---
r7 = compute_conversion_tiling(
    input_shape=[2, 32, 32], perm=[1, 2, 0],
    dtype="fp16",
)
print(f"\n  [Case 2b] Transpose [2,32,32]→[32,32,2]")
check("C=2", r7.C == 2)
check("tile_N ≤ N", r7.tile_N <= r7.N)
check("tile_NA 16对齐", r7.tile_NA % 16 == 0)

# --- Case 2c: C=16 边界 + fp32 ---
r8 = compute_conversion_tiling(
    input_shape=[16, 56, 56], perm=[1, 2, 0],
    dtype="fp32",
)
print(f"\n  [Case 2c] Transpose [16,56,56]→[56,56,16] fp32")
check("C=16 (边界)", r8.C == 16)
check("repeats > 0", r8.repeats > 0)
check("block_dim > 0", r8.block_dim > 0)


# ============================================================
# 3. Elementwise
# ============================================================
section("3. Elementwise 逐元素类")

# --- Case 3a: Add(fp16) → 触发升精度 ---
r9 = compute_elewise_tiling(
    shape=[1000, 256], dtype="fp16", op_type="add",
    buffer_num=3,
)
print(f"\n  [Case 3a] Add(fp16, [1000,256]) → use_fp32_cast={r9.use_fp32_cast}")
check("fp16 add 启用升精度", r9.use_fp32_cast == True)
check("K_extra > 0", r9.K_extra_buffers > 0)
check("block_former 512对齐", r9.block_former % 512 == 0)
check(f"ub_former({r9.ub_former}) 128对齐 (fp16)", r9.ub_former % 128 == 0)

# --- Case 3b: Mul(fp16) → 不升精度 ---
r10 = compute_elewise_tiling(
    shape=[1000, 256], dtype="fp16", op_type="mul",
    buffer_num=3,
)
print(f"\n  [Case 3b] Mul(fp16) → use_fp32_cast={r10.use_fp32_cast}")
check("fp16 mul 不启用升精度", r10.use_fp32_cast == False)

# --- Case 3c: Sin(fp32) 大张量 ---
total = 64 * 128 * 128
r11 = compute_elewise_tiling(
    shape=[64, 128, 128], dtype="fp32", op_type="sin",
    buffer_num=2,
)
print(f"\n  [Case 3c] Sin(fp32, {total} elements)")
check("fp32 不升精度", r11.use_fp32_cast == False)
check(f"dim0={r11.dim0} = {total}", r11.dim0 == total)
check(f"block_former×block_num({r11.block_former}×{r11.block_num}) ≥ dim0",
      r11.block_former * r11.block_num >= r11.dim0)

# --- Case 3d: 极小 shape，核数应裁剪 ---
r12 = compute_elewise_tiling(
    shape=[256], dtype="fp16", op_type="exp",
    buffer_num=2,
)
print(f"\n  [Case 3d] Exp(fp16, 256 elts) → core_num={r12.core_num}")
check("小shape核数应≤可用核数", r12.core_num <= 64)
check("block_former > 0", r12.block_former > 0)

# --- Case 3e: Cos(fp16) 不升精度 ---
r13 = compute_elewise_tiling(
    shape=[512, 512], dtype="fp16", op_type="cos",
    buffer_num=2,
)
print(f"\n  [Case 3e] Cos(fp16, [512,512]) → use_fp32_cast={r13.use_fp32_cast}")
check("Cos 不触发升精度", r13.use_fp32_cast == False)
check("block_num 合理", r13.block_num > 0)


# ============================================================
# 4. Reduction
# ============================================================
section("4. Reduction 归约类")

# --- Case 4a: ReduceSum axis=-1 (尾轴) → AR ---
r14 = compute_reduction_tiling(
    shape=[32, 512], axes=[1], dtype="fp32",
)
print(f"\n  [Case 4a] ReduceSum([32,512], axis=1) → mode={r14.mode}, sub={r14.sub_mode}")
check("尾轴→AR", r14.mode == "AR")
check("A0=1", r14.A0 == 1)
check("A1=32", r14.A1 == 32)
check("used_core_num > 0", r14.used_core_num > 0)

# --- Case 4b: ReduceMax axis=0 (首轴) → ARA ---
r15 = compute_reduction_tiling(
    shape=[1000, 256], axes=[0], dtype="fp32",
)
print(f"\n  [Case 4b] ReduceMax([1000,256], axis=0) → mode={r15.mode}, sub={r15.sub_mode}")
check("首轴→ARA", r15.mode == "ARA")
check("A1=1, A0=256", r15.A1 == 1 and r15.A0 == 256)
check("Pattern::Reduce::RA", r15.use_pattern_ra == True)
check("tmp_buf_size ≥ 4096", r15.tmp_buf_size >= 4096)

# --- Case 4c: 超长 R → 分载 ---
r16 = compute_reduction_tiling(
    shape=[8, 65536], axes=[1], dtype="fp32",
)
print(f"\n  [Case 4c] ReduceSum([8,65536], axis=1) → mode={r16.mode}, sub={r16.sub_mode}")
check("大R→分载", r16.sub_mode in ("ColSplit", "RowSplit"))
check("r_chunk_size > 0", r16.r_chunk_size > 0)
check("r_chunk_size < R", r16.r_chunk_size < r16.R,
      f"chunk={r16.r_chunk_size}, R={r16.R}")

# --- Case 4d: 多轴归约合并 ---
r17 = compute_reduction_tiling(
    shape=[2, 100, 4], axes=[1, 2], dtype="fp32",
)
print(f"\n  [Case 4d] ReduceSum([2,100,4], axes=[1,2]) → mode={r17.mode}, R={r17.R}")
check("多轴归约R=400", r17.R == 400)

# --- Case 4e: ARA FullLoad 小R ---
r18 = compute_reduction_tiling(
    shape=[2, 64, 4], axes=[1], dtype="fp32",
)
print(f"\n  [Case 4e] ReduceMax([2,64,4], axis=1) → mode={r18.mode}, sub={r18.sub_mode}")
check("小R→FullLoad", r18.is_full_load == True,
      f"sub_mode={r18.sub_mode}")


# ============================================================
# 5. Sort
# ============================================================
section("5. Sort 排序类")

# --- Case 5a: Pattern A (N ≤ tileSize) ---
r19 = compute_sort_tiling(N=2000, K=10, dtype="fp16")
print(f"\n  [Case 5a] Sort(N=2000, K=10) → pattern={r19.pattern}")
check("pattern=A", r19.pattern == "A")
check("单核", r19.core_num == 1)
check("单tile", r19.total_tiles == 1)
check("elements_per_core = N", r19.elements_per_core == r19.N)

# --- Case 5b: Pattern B ---
r20 = compute_sort_tiling(N=50000, K=50, dtype="fp16")
print(f"\n  [Case 5b] Sort(N=50000, K=50) → pattern={r20.pattern}")
check("pattern=B", r20.pattern == "B")
check("每核≤1 tile", r20.tiles_per_core == 1)
check("core_num ≤ tile总数", r20.core_num <= r20.total_tiles,
      f"core_num={r20.core_num}, total_tiles={r20.total_tiles}")

# --- Case 5c: Pattern C 两级归并 ---
r21 = compute_sort_tiling(N=500000, K=100, dtype="fp16")
print(f"\n  [Case 5c] Sort(N=500000, K=100) → pattern={r21.pattern}")
check("pattern=C", r21.pattern == "C")
check("每核>1 tile", r21.tiles_per_core > 1)
check("front ≥ last tiles", r21.front_core_tiles >= r21.last_core_tiles)
check("last_tile ≤ tile_size", r21.last_tile_size <= r21.tile_size)
check("workspace > 0", r21.workspace_bytes > 0)
check("phase2 rounds > 0", r21.merge_rounds_phase2 > 0)
check("E_c = front * tileSize",
      r21.elements_per_core == r21.front_core_tiles * r21.tile_size)
check("once_max_merge > 0", r21.once_max_merge > 0)
check("once_max_output > 0", r21.once_max_output > 0)
check("K ≤ N", r21.K <= r21.N)
# log_M 合理性检查
expected_p2 = __import__("math").ceil(__import__("math").log(max(r21.tiles_per_core, 2), 4))
check(f"phase2 rounds 数学正确 (=ceil(log4({r21.tiles_per_core}))={expected_p2})",
      r21.merge_rounds_phase2 == expected_p2)

# --- Case 5d: Pattern C fp32 ---
r22 = compute_sort_tiling(N=1000000, K=500, dtype="fp32", core_num=32)
print(f"\n  [Case 5d] Sort(N=1M, K=500, fp32, 32核) → pattern={r22.pattern}")
check("pattern=C", r22.pattern == "C")
check("workspace > 0", r22.workspace_bytes > 0)
check("core_num > 0", r22.core_num > 0)

# --- Case 5e: 边界 B/C ---
r23 = compute_sort_tiling(N=262144, K=10, dtype="fp16")
print(f"\n  [Case 5e] Sort(N=262144=4096×64, K=10) → pattern={r23.pattern}")
check("边界case合法", r23.pattern in ("B", "C"))

# --- Case 5f: 极小K ---
r24 = compute_sort_tiling(N=200000, K=5, dtype="fp16")
print(f"\n  [Case 5f] Sort(N=200000, K=5) → pattern={r24.pattern}")
check("极小K仍能正常tiling", r24.pattern in ("B", "C"))
check("K=5 ≤ N", r24.K <= r24.N)


# ============================================================
# 汇总
# ============================================================
section("汇总")
print(f"\n  ✅ {PASS} passed")
print(f"  ❌ {FAIL} failed")
print(f"  总计: {PASS + FAIL} 项检查")

if FAIL > 0:
    print("\n  ⚠️  存在未通过的检查项，请检查算法实现。")
    sys.exit(1)
else:
    print("\n  🎉 全部通过！")
