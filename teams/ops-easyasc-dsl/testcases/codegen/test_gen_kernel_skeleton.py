import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools" / "gen_kernel_skeleton.py"


def _run(*args: str, check: bool = True):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=check,
    )


def test_print_split_m_cube_skeleton() -> None:
    result = _run(
        "--name",
        "demo_cube",
        "--topology",
        "cube-only",
        "--grid-mode",
        "tile-m",
        "--print",
    )
    text = result.stdout
    assert "def demo_cube_kernel" in text
    assert "tile_m_begin" in text
    assert "tile_n_begin" in text
    assert "m_split = Var(GetCubeNum())" in text
    assert "n_split = Var(1)" in text
    assert "for k0 in range(0, K, TILE_K):" in text


def test_mix_requires_explicit_split_factors() -> None:
    result = _run(
        "--name",
        "demo_mix",
        "--topology",
        "cube-only",
        "--grid-mode",
        "mix",
        check=False,
    )
    assert result.returncode == 1
    assert "requires both --m-split and --n-split" in result.stderr


def test_print_cube_skeleton_without_k_loop() -> None:
    result = _run(
        "--name",
        "demo_no_k_loop",
        "--topology",
        "cube-only",
        "--grid-mode",
        "tile-n",
        "--k-loop-mode",
        "never",
        "--print",
    )
    text = result.stdout
    assert "#   never" in text
    assert "for k0 in range(0, K, TILE_K):" not in text
    assert "l1x[l1_cnt] <<= x[m0:m0 + valid_m, 0:K]" in text
    assert "TILE_K = 128  # TODO: set this to the intended one-shot K width or re-enable the K loop" in text


def test_write_generated_kernel_file(tmp_path: Path) -> None:
    name = "demo_generated_cube"
    target = ROOT / "kernels" / f"{name}.py"
    if target.exists():
        target.unlink()
    try:
        result = _run(
            "--name",
            name,
            "--topology",
            "cube-only",
            "--grid-mode",
            "mix",
            "--m-split",
            "2",
            "--n-split",
            "4",
            "--formula",
            "z = x.float() @ y.float().t()",
            "--layout",
            "mknk",
        )
        assert result.stdout.strip() == f"kernels/{name}.py"
        text = target.read_text(encoding="utf-8")
        assert "m_split = Var(2)" in text
        assert "n_split = Var(4)" in text
        assert "cube_row = Var(GetCubeIdx() // n_split)" in text
        assert "z_ref = x.float() @ y.float().t()" in text
    finally:
        if target.exists():
            target.unlink()


def test_print_cube_splitk_profile() -> None:
    result = _run(
        "--name",
        "demo_cube_splitk",
        "--topology",
        "cube-only",
        "--profile",
        "splitk",
        "--grid-mode",
        "tile-m",
        "--print",
    )
    text = result.stdout
    assert "#   splitk" in text
    assert "SPLIT_K = 2" in text
    assert "for k0 in range(0, K, TILE_K):" in text
    assert "replace this placeholder with the exact split-k matmul call" in text


def test_print_cube_splitk_profile_without_outer_k_loop() -> None:
    result = _run(
        "--name",
        "demo_cube_splitk_oneshot",
        "--topology",
        "cube-only",
        "--profile",
        "splitk",
        "--grid-mode",
        "tile-m",
        "--k-loop-mode",
        "never",
        "--print",
    )
    text = result.stdout
    assert "#   splitk" in text
    assert "SPLIT_K = 2" in text
    assert "for k0 in range(0, K, TILE_K):" not in text
    assert "split-k here is the internal matmul computation loop" in text
    assert "l1x[l1_cnt] <<= x[m0:m0 + valid_m, 0:K]" in text


def test_print_cube_kmkn_profile() -> None:
    result = _run(
        "--name",
        "demo_cube_kmkn",
        "--topology",
        "cube-only",
        "--profile",
        "kmkn",
        "--layout",
        "kmkn",
        "--grid-mode",
        "tile-m",
        "--print",
    )
    text = result.stdout
    assert "#   kmkn" in text
    assert "l1x = DBuff(DT.half, [TILE_K, TILE_M], Position.L1)" in text
    assert "l1y = DBuff(DT.half, [TILE_K, TILE_N], Position.L1)" in text
    assert "l1x[l1_cnt][0:valid_k, 0:valid_m] <<= x[k0:k0 + valid_k, m0:m0 + valid_m]" in text
    assert "l1y[l1_cnt][0:valid_k, 0:valid_n] <<= y[k0:k0 + valid_k, n0:n0 + valid_n]" in text
    assert (
        "matmul(l0c[tile_cnt][:valid_m, :valid_n], l1x[l1_cnt].T, l1y[l1_cnt].T, m=valid_m, n=valid_n, k=valid_k, is_init=(k0 == 0))"
        in text
    )
    assert "SHAPE_BINDINGS = {" in text
    assert "0: [2, 0],  # x[K, M]" in text
    assert "def _check_dim_alignment(m: int, n: int, k: int) -> None:" in text
    assert (
        "z_kernel = OpExec(demo_cube_kmkn_kernel, simulator=True)(x, y, z, M, N, K, shape_bindings=SHAPE_BINDINGS)"
        in text
    )


def test_print_cube_kmkn_profile_without_outer_k_loop() -> None:
    result = _run(
        "--name",
        "demo_cube_kmkn_oneshot",
        "--topology",
        "cube-only",
        "--profile",
        "kmkn",
        "--layout",
        "kmkn",
        "--grid-mode",
        "tile-m",
        "--k-loop-mode",
        "never",
        "--print",
    )
    text = result.stdout
    assert "#   kmkn" in text
    assert "for k0 in range(0, K, TILE_K):" not in text
    assert "l1x[l1_cnt][0:K, 0:valid_m] <<= x[0:K, m0:m0 + valid_m]" in text
    assert "l1y[l1_cnt][0:K, 0:valid_n] <<= y[0:K, n0:n0 + valid_n]" in text
    assert "matmul(l0c[tile_cnt][:valid_m, :valid_n], l1x[l1_cnt].T, l1y[l1_cnt].T, m=valid_m, n=valid_n, k=K)" in text
    assert "_check_dim_alignment(M, N, K)" in text


def test_cube_kmkn_profile_requires_kmkn_layout() -> None:
    result = _run(
        "--name",
        "demo_cube_kmkn_bad",
        "--topology",
        "cube-only",
        "--profile",
        "kmkn",
        "--grid-mode",
        "tile-m",
        check=False,
    )
    assert result.returncode == 1
    assert "requires --layout kmkn" in result.stderr


def test_print_cube_vec_skeleton_without_k_loop() -> None:
    result = _run(
        "--name",
        "demo_cube_vec",
        "--topology",
        "cube->vec",
        "--grid-mode",
        "tile-m",
        "--k-loop-mode",
        "never",
        "--print",
    )
    text = result.stdout
    assert "#   cube->vec" in text
    assert "#   simple-post" in text
    assert "cvmutex = CvMutex" in text
    assert "def postprocess_vf" in text
    assert "for k0 in range(0, K, TILE_K):" not in text
    assert "mid_ub = DBuff(DT.float, [TILE_M, TILE_N], Position.UB)" in text
    assert "out_ub = DBuff(DT.float, [TILE_M, TILE_N], Position.UB)" in text
    assert "z[m0:m0 + valid_m, n0:n0 + valid_n] <<= out_ub[tile_cnt][0:valid_m, 0:valid_n]" in text
    assert "GetSubBlockIdx()" not in text
    assert "row_begin =" not in text


def test_print_cube_vec_half_row_post_profile() -> None:
    result = _run(
        "--name",
        "demo_cube_vec_half",
        "--topology",
        "cube->vec",
        "--profile",
        "half-row-post",
        "--grid-mode",
        "tile-m",
        "--k-loop-mode",
        "never",
        "--print",
    )
    text = result.stdout
    assert "#   half-row-post" in text
    assert "mid_ub = DBuff(DT.float, [TILE_M // 2, TILE_N], Position.UB)" in text
    assert "out_ub = DBuff(DT.float, [TILE_M // 2, TILE_N], Position.UB)" in text
    assert "sb_idx = GetSubBlockIdx()" in text
    assert "row_begin = sb_idx * half_valid" in text
    assert "z[m0 + row_begin:m0 + row_end, n0:n0 + valid_n] <<= out_ub[tile_cnt][0:row_count, 0:valid_n]" in text


def test_print_cube_vec_normalize_simple_profile() -> None:
    result = _run(
        "--name",
        "demo_cube_vec_norm",
        "--topology",
        "cube->vec",
        "--profile",
        "normalize-simple",
        "--grid-mode",
        "tile-m",
        "--k-loop-mode",
        "always",
        "--print",
    )
    text = result.stdout
    assert "#   normalize-simple" in text
    assert "def accumulate_row_sum_vf" in text
    assert "def normalize_rows_with_sum_vf" in text
    assert "row_sum_ub = Tensor" in text
    assert "accumulate_row_sum_vf(xbuf[tile_cnt]" in text
    assert "normalize_rows_with_sum_vf(outbuf[tile_cnt]" in text


def test_print_cube_vec_normalize_two_pass_profile() -> None:
    result = _run(
        "--name",
        "demo_cube_vec_norm2",
        "--topology",
        "cube->vec",
        "--profile",
        "normalize-two-pass",
        "--grid-mode",
        "tile-m",
        "--k-loop-mode",
        "always",
        "--print",
    )
    text = result.stdout
    assert "#   normalize-two-pass" in text
    assert "pass1_cnt = Var(0)" in text
    assert "pass2_cnt = Var(0)" in text
    assert "# Pass 1: store temporary tile and update row sums." in text
    assert "# Pass 2: read temporary tiles back and normalize them with the accumulated row sums." in text
    assert "for nt in range(tile_n_begin, tile_n_end):" in text


def test_print_cube_vec_dual_output_profile() -> None:
    result = _run(
        "--name",
        "demo_cube_vec_dual",
        "--topology",
        "cube->vec",
        "--profile",
        "dual-output",
        "--grid-mode",
        "tile-m",
        "--k-loop-mode",
        "never",
        "--print",
    )
    text = result.stdout
    assert "#   dual-output" in text
    assert "def demo_cube_vec_dual_kernel(x: GMTensor, y: GMTensor, out_cube: GMTensor, out_vec: GMTensor" in text
    assert "out_cube[m0:m0 + valid_m, n0:n0 + valid_n] <<= l0c[tile_cnt][:valid_m, :valid_n]" in text
    assert (
        "out_vec[m0 + row_begin:m0 + row_end, n0:n0 + valid_n] <<= out_vec_ub[tile_cnt][0:row_count, 0:valid_n]" in text
    )
    assert "return out_cube, out_vec" in text


def test_print_vec_cube_skeleton_without_k_loop() -> None:
    result = _run(
        "--name",
        "demo_vec_cube",
        "--topology",
        "vec->cube",
        "--grid-mode",
        "tile-m",
        "--k-loop-mode",
        "never",
        "--print",
    )
    text = result.stdout
    assert "#   vec->cube" in text
    assert "#   nd-publish" in text
    assert "vcmutex = VcMutex" in text
    assert "def preprocess_vf" in text
    assert "for k0 in range(0, K, TILE_K):" not in text
    assert "l1x[l1x_cnt][0:valid_m, 0:K] <<= x_proc_ub[pre_cnt][0:valid_m, 0:K]" in text
    assert "GetSubBlockIdx()" not in text
    assert "half_rows = Var(TILE_M // 2)" not in text
    assert "for nt in range(tile_n_begin, tile_n_end):" in text
    assert "l1y[tile_cnt][0:valid_n, 0:K] <<= y[n0:n0 + valid_n, 0:K]" in text


def test_print_vec_cube_nd_publish_with_k_loop() -> None:
    result = _run(
        "--name",
        "demo_vec_cube_k",
        "--topology",
        "vec->cube",
        "--grid-mode",
        "tile-m",
        "--k-loop-mode",
        "always",
        "--print",
    )
    text = result.stdout
    assert "#   nd-publish" in text
    assert "for k0 in range(0, K, TILE_K):" in text
    assert "x_ub[pre_cnt][0:valid_m, 0:valid_k] <<= x[m0:m0 + valid_m, k0:k0 + valid_k]" in text
    assert "l1x[l1x_cnt][0:valid_m, k0:k0 + valid_k] <<= x_proc_ub[pre_cnt][0:valid_m, 0:valid_k]" in text
    assert "GetSubBlockIdx()" not in text
    assert "for nt in range(tile_n_begin, tile_n_end):" in text
    assert "l1y[tile_cnt][0:valid_n, 0:valid_k] <<= y[n0:n0 + valid_n, k0:k0 + valid_k]" in text


def test_print_vec_cube_half_row_pre_profile() -> None:
    result = _run(
        "--name",
        "demo_vec_cube_half_pre",
        "--topology",
        "vec->cube",
        "--profile",
        "half-row-pre",
        "--grid-mode",
        "tile-m",
        "--k-loop-mode",
        "never",
        "--print",
    )
    text = result.stdout
    assert "#   half-row-pre" in text
    assert "half_rows = Var(TILE_M // 2)" in text
    assert "row_start = Var(GetSubBlockIdx() * half_rows)" in text
    assert "rows_this = Var(row_end - row_start)" in text
    assert "l1x[l1x_cnt][row_start:row_end, 0:K] <<= x_proc_ub[pre_cnt][0:rows_this, 0:K]" in text


def test_print_vec_cube_nz_publish_without_k_loop() -> None:
    result = _run(
        "--name",
        "demo_vec_cube_nz",
        "--topology",
        "vec->cube",
        "--profile",
        "nz-publish",
        "--grid-mode",
        "tile-m",
        "--k-loop-mode",
        "never",
        "--print",
    )
    text = result.stdout
    assert "#   nz-publish" in text
    assert "def preprocess_pack_nz_vf" in text
    assert "x_nd_ub = DBuff" in text
    assert "x_nz_ub = DBuff" in text
    assert ".nz()" in text
    assert "for k0 in range(0, K, TILE_K):" not in text
    assert "for nt in range(tile_n_begin, tile_n_end):" in text


def test_print_vec_cube_vec_pipeline_skeleton_without_k_loop() -> None:
    result = _run(
        "--name",
        "demo_vec_cube_vec",
        "--topology",
        "vec->cube->vec",
        "--grid-mode",
        "tile-m",
        "--k-loop-mode",
        "never",
        "--print",
    )
    text = result.stdout
    assert "#   vec->cube->vec" in text
    assert "#   overlap-basic" in text
    assert "vcmutex = VcMutex" in text
    assert "cvmutex = CvMutex" in text
    assert "for n0 in range(0, N + TILE_N, TILE_N):" in text
    assert "if n0 < N:" in text
    assert "if n0 > 0:" in text
    assert "stage1_cnt = Var(0)" in text
    assert "stage2_cnt = Var(0)" in text
    assert "prev_n0 = Var(n0 - TILE_N)" in text


def test_print_vec_cube_vec_half_row_post_profile() -> None:
    result = _run(
        "--name",
        "demo_vec_cube_vec_half",
        "--topology",
        "vec->cube->vec",
        "--profile",
        "half-row-post",
        "--grid-mode",
        "tile-m",
        "--k-loop-mode",
        "never",
        "--print",
    )
    text = result.stdout
    assert "#   half-row-post" in text
    assert "half_rows = Var(TILE_M // 2)" in text
    assert "row_begin = Var(GetSubBlockIdx() * half_rows)" in text
    assert "row_count = Var(row_end - row_begin)" in text


def test_print_vec_cube_vec_delayed_post_profile() -> None:
    result = _run(
        "--name",
        "demo_vec_cube_vec_delayed",
        "--topology",
        "vec->cube->vec",
        "--profile",
        "delayed-post",
        "--grid-mode",
        "tile-m",
        "--k-loop-mode",
        "never",
        "--print",
    )
    text = result.stdout
    assert "#   delayed-post" in text
    assert "POST_DELAY_TILES = 2" in text
    assert "cvmutex = CvMutex(0, depth=POST_DELAY_TILES + 1, src_end_pipe=Pipe.FIX, dst_end_pipe=Pipe.V)" in text
    assert "for n0 in range(0, N + POST_DELAY_TILES * TILE_N, TILE_N):" in text
    assert "if n0 >= POST_DELAY_TILES * TILE_N:" in text
    assert "prev_n0 = Var(n0 - POST_DELAY_TILES * TILE_N)" in text


def test_print_cube_vec_cube_vec_lookahead_basic() -> None:
    result = _run(
        "--name",
        "demo_cvcv",
        "--topology",
        "cube->vec->cube->vec",
        "--profile",
        "lookahead-basic",
        "--grid-mode",
        "tile-m",
        "--k-loop-mode",
        "never",
        "--print",
    )
    text = result.stdout
    assert "#   cube->vec->cube->vec" in text
    assert "#   lookahead-basic" in text
    assert "#   rhs1_stream: [T, S1, K1]" in text
    assert "#   rhs2_stream: [T, N2, S1]" in text
    assert "cv_stage1 = CvMutex(0, src_end_pipe=Pipe.FIX, dst_end_pipe=Pipe.V)" in text
    assert "vc_stage2_in = VcMutex(1, src_end_pipe=Pipe.MTE3, dst_end_pipe=Pipe.MTE1)" in text
    assert "cv_stage2 = CvMutex(2, src_end_pipe=Pipe.FIX, dst_end_pipe=Pipe.V)" in text
    assert "stage1_cnt = Var(0)" in text
    assert "stage2_cnt = Var(0)" in text
    assert "half_rows = Var(TILE_M // 2)" in text
    assert "row_start = Var(GetSubBlockIdx() * half_rows)" in text
    assert "rows_this = Var(row_end - row_start)" in text
    assert "for t0 in range(0, T + 1):" in text
    assert "if t0 < T:" in text
    assert "if t0 > 0:" in text
    assert "if GetSubBlockIdx() == 0:" not in text
    assert "l1_rhs1[stage1_cnt][0:S1, 0:K1] <<= rhs1_stream[t0, 0:S1, 0:K1]" in text
    assert "l1_rhs2[stage2_cnt][0:N2, 0:S1] <<= rhs2_stream[prev_t0, 0:N2, 0:S1]" in text
    assert "l1_stage2_in[stage1_cnt][row_start:row_end, 0:S1] <<= stage2_in_ub[stage1_cnt][0:rows_this, 0:S1]" in text
    assert "out[m0 + row_start:m0 + row_end, 0:N2] <<= out_ub[0:rows_this, 0:N2]" in text
    assert "def finalize_output_vf" in text
    assert "bar_all()" in text


def test_cube_vec_cube_vec_rejects_k_loop() -> None:
    result = _run(
        "--name",
        "demo_cvcv_bad",
        "--topology",
        "cube->vec->cube->vec",
        "--grid-mode",
        "tile-m",
        "--k-loop-mode",
        "always",
        check=False,
    )
    assert result.returncode == 1
    assert "only with one-shot cube stages" in result.stderr


def test_cube_vec_cube_vec_rejects_non_tile_m_grid() -> None:
    result = _run(
        "--name",
        "demo_cvcv_bad_grid",
        "--topology",
        "cube->vec->cube->vec",
        "--grid-mode",
        "mix",
        "--m-split",
        "2",
        "--n-split",
        "2",
        "--k-loop-mode",
        "never",
        check=False,
    )
    assert result.returncode == 1
    assert "only with --grid-mode tile-m" in result.stderr


def test_cube_vec_cube_vec_rejects_unknown_profile() -> None:
    result = _run(
        "--name",
        "demo_cvcv_bad_profile",
        "--topology",
        "cube->vec->cube->vec",
        "--profile",
        "weird",
        "--grid-mode",
        "tile-m",
        "--k-loop-mode",
        "never",
        check=False,
    )
    assert result.returncode == 1
    assert "only --profile lookahead-basic" in result.stderr


def test_print_vec_cube_vec_cube_lookahead_basic() -> None:
    result = _run(
        "--name",
        "demo_vcvc",
        "--topology",
        "vec->cube->vec->cube",
        "--profile",
        "lookahead-basic",
        "--grid-mode",
        "tile-m",
        "--k-loop-mode",
        "never",
        "--print",
    )
    text = result.stdout
    assert "#   vec->cube->vec->cube" in text
    assert "#   lookahead-basic" in text
    assert "#   src_stream: [T, M, K1]" in text
    assert "#   rhs1: [S1, K1]" in text
    assert "#   rhs2: [N2, S1]" in text
    assert "vc_stage1 = VcMutex(0, src_end_pipe=Pipe.MTE3, dst_end_pipe=Pipe.FIX)" in text
    assert "cv_stage1 = CvMutex(1, src_end_pipe=Pipe.FIX, dst_end_pipe=Pipe.V)" in text
    assert "vc_stage2 = VcMutex(2, src_end_pipe=Pipe.MTE3, dst_end_pipe=Pipe.FIX)" in text
    assert "stage1_cnt = Var(0)" in text
    assert "stage2_cnt = Var(0)" in text
    assert "half_rows = Var(TILE_M // 2)" in text
    assert "row_start = Var(GetSubBlockIdx() * half_rows)" in text
    assert "rows_this = Var(row_end - row_start)" in text
    assert "for t0 in range(0, T + 1):" in text
    assert "if t0 < T:" in text
    assert "if t0 > 0:" in text
    assert "if GetSubBlockIdx() == 0:" not in text
    assert "l1_stage1_in[stage1_cnt][row_start:row_end, 0:K1] <<= src_proc_ub[stage1_cnt][0:rows_this, 0:K1]" in text
    assert "l1_stage2_in[stage1_cnt][row_start:row_end, 0:S1] <<= stage2_in_ub[stage1_cnt][0:rows_this, 0:S1]" in text
    assert "out[prev_t0, m0:m0 + valid_m, 0:N2] <<= l0c_stage2[stage2_cnt][:valid_m, :N2]" in text


def test_vec_cube_vec_cube_rejects_k_loop() -> None:
    result = _run(
        "--name",
        "demo_vcvc_bad",
        "--topology",
        "vec->cube->vec->cube",
        "--grid-mode",
        "tile-m",
        "--k-loop-mode",
        "always",
        check=False,
    )
    assert result.returncode == 1
    assert "only with one-shot cube stages" in result.stderr


def test_vec_cube_vec_cube_rejects_non_tile_m_grid() -> None:
    result = _run(
        "--name",
        "demo_vcvc_bad_grid",
        "--topology",
        "vec->cube->vec->cube",
        "--grid-mode",
        "mix",
        "--m-split",
        "2",
        "--n-split",
        "2",
        "--k-loop-mode",
        "never",
        check=False,
    )
    assert result.returncode == 1
    assert "only with --grid-mode tile-m" in result.stderr


def test_vec_cube_vec_cube_rejects_unknown_profile() -> None:
    result = _run(
        "--name",
        "demo_vcvc_bad_profile",
        "--topology",
        "vec->cube->vec->cube",
        "--profile",
        "weird",
        "--grid-mode",
        "tile-m",
        "--k-loop-mode",
        "never",
        check=False,
    )
    assert result.returncode == 1
    assert "only --profile lookahead-basic" in result.stderr
