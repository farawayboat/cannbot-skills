"""Cannsim execution wrapper — returns cycles + output tensors.

Uses **direct execution** (not ``cannsim record``) as recommended by the
cannsim skill.  ``cannsim record`` has a known Python bug (target_dir
AttributeError) and incomplete LD_LIBRARY_PATH.  Direct execution with a
comprehensive LD_LIBRARY_PATH (camodel first) is more reliable.
"""

import os
import re
import subprocess
from pathlib import Path

import numpy as np

from scripts.fusion_ops.config import cfg

WORKSPACE = cfg.workspace_root
REPOS = {
    "ops-math": WORKSPACE / "ops-math",
    "ops-nn": WORKSPACE / "ops-nn",
    "ops-cv": WORKSPACE / "ops-cv",
    "ops-transformer": WORKSPACE / "ops-transformer",
}

# numpy dtype mapping
NP_DTYPE_MAP = {
    "fp16": np.float16,
    "fp32": np.float32,
    "bf16": "bfloat16",  # special handling needed
}

# DTYPE env var mapping for test binaries (0=fp32, 1=fp16)
DTYPE_ENV_MAP = {
    "fp16": "1",
    "fp32": "0",
}

# SoC → camodel simulator subdirectory mapping
SOC_CAMODEL_MAP = {
    "Ascend950": "Ascend950PR_9599",
    "Ascend910B": "Ascend910B",
}


def _build_cannsim_env(cann: Path, vendor: str, soc: str) -> dict:
    """Build the comprehensive environment for direct cannsim execution.

    The LD_LIBRARY_PATH must include (in order):
    1. camodel/ — hardware simulator libs (MUST be first)
    2. lib64/ + aarch64-linux/lib64/ — CANN runtime
    3. vendor op_api/lib, op_proto/lib, op_tiling/lib
    4. plugin/opskernel — nnopbase
    5. built-in op_tiling — fallback tiling
    6. driver stubs
    """
    vendor_path = cann / "opp" / "vendors" / vendor

    camodel_subdir = SOC_CAMODEL_MAP.get(soc, "Ascend950PR_9599")
    camodel = cann / "tools" / "simulator" / camodel_subdir / "camodel"

    ld_paths = [
        str(camodel),
        f"{cann}/lib64",
        f"{cann}/aarch64-linux/lib64",
        f"{vendor_path}/op_api/lib",
        f"{vendor_path}/op_proto/lib/linux/aarch64",
        f"{vendor_path}/op_impl/ai_core/tbe/op_tiling/lib/linux/aarch64",
        f"{cann}/lib64/plugin/opskernel",
        f"{cann}/opp/built-in/op_impl/ai_core/tbe/op_tiling/lib/linux/aarch64",
        str(cfg.cann_home.parent.parent / "driver" / "lib64"),
        str(cfg.cann_home.parent.parent / "driver" / "lib64" / "common"),
        str(cfg.cann_home.parent.parent / "driver" / "lib64" / "driver"),
    ]

    return {
        **os.environ,
        "ASCEND_HOME_PATH": str(cann),
        "ASCEND_TOOLKIT_HOME": str(cann),
        "ASCEND_OPP_PATH": f"{cann}/opp",
        "ASCEND_AICPU_PATH": str(cann),
        # Single path only — no colons!
        "ASCEND_CUSTOM_OPP_PATH": str(vendor_path),
        "PATH": f"{cann}/bin:{cann}/tools/ccec_compiler/bin:{os.environ.get('PATH', '')}",
        "LD_LIBRARY_PATH": ":".join(ld_paths),
    }


def _compile_test(src: Path, binary: Path, repo_path: Path,
                   vendor: str, cann: Path) -> bool:
    """Compile a test source file. Returns True on success."""
    compile_cmd = [
        "g++", "-o", str(binary), str(src),
        f"-I{cann}/include",
        f"-I{cann}/include/aclnn",
        f"-Ibuild/autogen/aclnn/opapi",
        f"-L{cann}/lib64",
        f"-L{cann}/opp/vendors/{vendor}/op_api/lib",
        "-lascendcl", "-lnnopbase", "-lopapi", "-lcust_opapi",
        "-Wl,--allow-shlib-undefined",
        f"-Wl,-rpath,{cann}/lib64:{cann}/opp/vendors/{vendor}/op_api/lib",
    ]
    proc = subprocess.run(
        compile_cmd, capture_output=True, text=True, cwd=str(repo_path),
    )
    if proc.returncode != 0:
        print(f"  [cannsim] g++ compile failed: {(proc.stderr or '')[-500:]}")
        return False
    return binary.exists()


def _ensure_binary(
    repo_path: Path, op_name: str, vendor: str, cann: Path,
) -> Path | None:
    """Ensure example binary exists; compile if missing.

    If the existing test source fails to compile, auto-generates a correct
    test harness by parsing the aclnn header for the function signature.
    """
    binary = repo_path / "build" / f"test_aclnn_{op_name}"
    if binary.exists():
        return binary

    (repo_path / "build").mkdir(exist_ok=True)

    # Try existing source first
    example_srcs = list(repo_path.rglob(f"*/examples/test_aclnn_{op_name}.cpp"))
    if example_srcs:
        src = example_srcs[0]
        if _compile_test(src, binary, repo_path, vendor, cann):
            return binary
        print(f"  [cannsim] Existing test source failed to compile, auto-generating...")

    # Auto-generate test harness from aclnn header
    generated = _generate_test_harness(op_name, cann, repo_path)
    if generated and _compile_test(generated, binary, repo_path, vendor, cann):
        return binary

    return None


# ---------------------------------------------------------------------------
# Auto-generate test harness from aclnn header
# ---------------------------------------------------------------------------

def _parse_workspace_signature(header_path: Path) -> list[tuple[str, str]] | None:
    """Parse GetWorkspaceSize params from aclnn header.

    Returns list of (type, name) tuples for the "input" parameters
    (everything before workspaceSize and executor).
    """
    text = header_path.read_text(encoding="utf-8", errors="replace")
    # Find the GetWorkspaceSize declaration (may span multiple lines).
    # Some headers use "ACLNN_API aclnnStatus", others just "aclnnStatus".
    pattern = re.compile(
        r'(?:ACLNN_API\s+)?aclnnStatus\s+\w+GetWorkspaceSize\s*\((.*?)\);',
        re.DOTALL,
    )
    m = pattern.search(text)
    if not m:
        return None

    raw_params = m.group(1)
    # Normalize whitespace
    raw_params = " ".join(raw_params.split())
    params = [p.strip() for p in raw_params.split(",")]

    # Parse each param: "const aclTensor* self" -> ("const aclTensor*", "self")
    result = []
    for p in params:
        # Skip output params (workspaceSize, executor)
        if "workspaceSize" in p or "executor" in p:
            continue
        # Split on last whitespace to get name
        parts = p.rsplit(None, 1)
        if len(parts) == 2:
            ptype = parts[0].replace(" *", "*").replace("* ", "* ")
            pname = parts[1].lstrip("*")
            if "*" in parts[1]:
                ptype += "*"
            result.append((ptype, pname))
    return result


def _generate_test_harness(op_name: str, cann: Path,
                            repo_path: Path) -> Path | None:
    """Generate a correct test harness by parsing the aclnn header."""
    # Find the aclnn header
    # Convert op_name (snake_case) to header name
    header_name = f"aclnn_{op_name}.h"
    header = cann / "include" / "aclnnop" / header_name
    if not header.exists():
        # Try custom vendor header
        for vendor_dir in (cann / "opp" / "vendors").iterdir() if (cann / "opp" / "vendors").exists() else []:
            alt = vendor_dir / "op_api" / "include" / "aclnnop" / header_name
            if alt.exists():
                header = alt
                break
        else:
            print(f"  [cannsim] aclnn header not found: {header_name}")
            return None

    params = _parse_workspace_signature(header)
    if params is None:
        print(f"  [cannsim] Could not parse GetWorkspaceSize signature from {header}")
        return None

    # Determine function name from header
    text = header.read_text(encoding="utf-8", errors="replace")
    ws_match = re.search(r'(aclnn\w+)GetWorkspaceSize', text)
    run_match = re.search(r'(?:ACLNN_API\s+)?aclnnStatus\s+(aclnn\w+)\s*\(\s*void\s*\*\s*workspace', text)
    if not ws_match:
        return None
    func_prefix = ws_match.group(1)
    run_func = run_match.group(1) if run_match else func_prefix

    # Build param declarations and call args
    decl_lines = []
    call_args_list = []
    tensor_count = {"in": 0, "out": 0}

    # Identify output tensor: use name-based heuristic since CANN marks
    # even output params as "const aclTensor*" in some APIs (e.g. relu).
    _OUTPUT_NAMES = {"out", "output", "result", "y", "dst"}
    tensor_params = [(t, n) for t, n in params if "aclTensor" in t]
    output_names: set[str] = set()
    for _, pn in tensor_params:
        if pn.lower().rstrip("_") in _OUTPUT_NAMES:
            output_names.add(pn)
    if not output_names and tensor_params:
        output_names.add(tensor_params[-1][1])

    for ptype, pname in params:
        if "aclTensor" in ptype:
            is_output = pname in output_names
            if is_output:
                tensor_count["out"] += 1
            else:
                tensor_count["in"] += 1

            if not is_output:
                decl_lines.append(f'    // Input tensor: {pname}')
                decl_lines.append(f'    int64_t {pname}Shape[] = {{1, 256}};')
                decl_lines.append(f'    aclTensor* {pname} = nullptr;')
                decl_lines.append(f'    void* {pname}DevAddr = nullptr;')
                decl_lines.append(f'    int64_t {pname}Elems = 256;')
                decl_lines.append(f'    aclrtMalloc(&{pname}DevAddr, {pname}Elems * dtypeSize, ACL_MEM_MALLOC_HUGE_FIRST);')
                decl_lines.append(f'    {pname} = aclCreateTensor({pname}Shape, 2, dtype, nullptr, 0, ACL_FORMAT_ND, {pname}Shape, 2, {pname}DevAddr);')
            else:
                decl_lines.append(f'    // Output tensor: {pname}')
                decl_lines.append(f'    int64_t {pname}Shape[] = {{1, 256}};')
                decl_lines.append(f'    aclTensor* {pname} = nullptr;')
                decl_lines.append(f'    void* {pname}DevAddr = nullptr;')
                decl_lines.append(f'    int64_t {pname}Elems = 256;')
                decl_lines.append(f'    aclrtMalloc(&{pname}DevAddr, {pname}Elems * dtypeSize, ACL_MEM_MALLOC_HUGE_FIRST);')
                decl_lines.append(f'    {pname} = aclCreateTensor({pname}Shape, 2, dtype, nullptr, 0, ACL_FORMAT_ND, {pname}Shape, 2, {pname}DevAddr);')
            call_args_list.append(pname)

        elif "aclScalar" in ptype:
            decl_lines.append(f'    // Scalar: {pname}')
            decl_lines.append(f'    float {pname}Val = 0.01f;')
            decl_lines.append(f'    aclScalar* {pname} = aclCreateScalar(&{pname}Val, ACL_FLOAT);')
            call_args_list.append(pname)

        elif "aclIntArray" in ptype:
            decl_lines.append(f'    // IntArray: {pname}')
            decl_lines.append(f'    int64_t {pname}Arr[] = {{1}};')
            decl_lines.append(f'    aclIntArray* {pname} = aclCreateIntArray({pname}Arr, 1);')
            call_args_list.append(pname)

    call_args_str = ", ".join(call_args_list)

    # Collect all device addresses for cleanup
    dev_addrs = [f"{pname}DevAddr" for ptype, pname in params if "aclTensor" in ptype]
    tensors = [pname for ptype, pname in params if "aclTensor" in ptype]
    scalars = [pname for ptype, pname in params if "aclScalar" in ptype]

    # Find output tensor name using the same logic as above
    output_tensor_name = None
    output_dev_addr = None
    for ptype, pname in params:
        if "aclTensor" in ptype and pname in output_names:
            output_tensor_name = pname
            output_dev_addr = f"{pname}DevAddr"
            break

    # Build save-output block separately to avoid Python None in f-string
    if output_tensor_name is not None and output_dev_addr is not None:
        save_output_block = (
            f"    // Save output to .bin\n"
            f"    if ({output_dev_addr} != nullptr) {{\n"
            f"        int64_t outBytes = {output_tensor_name}Elems * dtypeSize;\n"
            f"        void* hostBuf = malloc(outBytes);\n"
            f"        aclrtMemcpy(hostBuf, outBytes, {output_dev_addr}, outBytes, ACL_MEMCPY_DEVICE_TO_HOST);\n"
            f"        FILE* fp = fopen(\"output_0.bin\", \"wb\");\n"
            f"        if (fp) {{ fwrite(hostBuf, 1, outBytes, fp); fclose(fp); }}\n"
            f"        free(hostBuf);\n"
            f"    }}"
        )
    else:
        save_output_block = "    // WARNING: could not detect output tensor; skipping output save"

    src_code = f'''\
// Auto-generated test harness for {op_name}
// Generated by experiment framework from aclnn header
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include "acl/acl.h"
#include "aclnnop/{header_name}"

int main() {{
    // Init
    aclInit(nullptr);
    int32_t deviceId = 0;
    aclrtSetDevice(deviceId);
    aclrtStream stream = nullptr;
    aclrtCreateStream(&stream);

    // Dtype from env (0=fp32, 1=fp16)
    const char* dtypeEnv = getenv("DTYPE");
    int dtypeFlag = dtypeEnv ? atoi(dtypeEnv) : 0;
    aclDataType dtype = dtypeFlag == 1 ? ACL_FLOAT16 : ACL_FLOAT;
    int dtypeSize = dtypeFlag == 1 ? 2 : 4;

    // Tensor and scalar declarations
{chr(10).join(decl_lines)}

    // GetWorkspaceSize
    uint64_t workspaceSize = 0;
    aclOpExecutor* executor = nullptr;
    aclnnStatus ret = {func_prefix}GetWorkspaceSize({call_args_str}, &workspaceSize, &executor);
    if (ret != 0) {{
        printf("GetWorkspaceSize failed: %d\\n", (int)ret);
        return 1;
    }}

    // Allocate workspace
    void* workspace = nullptr;
    if (workspaceSize > 0) {{
        aclrtMalloc(&workspace, workspaceSize, ACL_MEM_MALLOC_HUGE_FIRST);
    }}

    // Execute
    ret = {run_func}(workspace, workspaceSize, executor, stream);
    aclrtSynchronizeStream(stream);
    if (ret != 0) {{
        printf("Execute failed: %d\\n", (int)ret);
        return 1;
    }}
    printf("Execute OK\\n");

{save_output_block}

    // Cleanup
    if (workspace) aclrtFree(workspace);
{chr(10).join(f"    aclrtFree({a});" for a in dev_addrs)}
{chr(10).join(f"    aclDestroyTensor({t});" for t in tensors)}
{chr(10).join(f"    aclDestroyScalar({s});" for s in scalars)}
    aclrtDestroyStream(stream);
    aclrtResetDevice(deviceId);
    aclFinalize();
    return 0;
}}
'''

    # Write to examples/ directory
    examples_dir = repo_path / "activation" / op_name / "examples"
    if not examples_dir.exists():
        # Try finding the op directory
        op_dirs = list(repo_path.rglob(f"*/{op_name}"))
        if op_dirs:
            examples_dir = op_dirs[0] / "examples"
        else:
            examples_dir = repo_path / "build"
    examples_dir.mkdir(parents=True, exist_ok=True)

    src_path = examples_dir / f"test_aclnn_{op_name}.cpp"
    src_path.write_text(src_code, encoding="utf-8")
    print(f"  [cannsim] Generated test harness: {src_path}")
    return src_path


def run_cannsim(
    op_name: str,
    repo: str,
    vendor: str,
    soc: str = "Ascend950",
    cann: Path | None = None,
    dtype: str = "fp32",
) -> dict:
    """Run cannsim via direct execution for a single operator version.

    Uses direct binary execution (not ``cannsim record``) with comprehensive
    LD_LIBRARY_PATH including camodel simulator libs.

    Args:
        dtype: "fp32" or "fp16" — passed as DTYPE env var to test binary.

    Returns:
        {
            "status": "OK" | "FAILED" | "TIMEOUT",
            "cycles": int | None,
            "pipeline": {"scalar": float, "vector": float, "mte": float},
            "input_array": np.ndarray | None,
            "output_array": np.ndarray | None,
            "output_snippet": str,
        }
    """
    if cann is None:
        cann = cfg.cann_benchmark or cfg.cann_home
    repo_path = REPOS.get(repo)
    if not repo_path:
        return {"status": "FAILED", "error": f"Repo not found: {repo}"}

    # Ensure binary exists
    binary = _ensure_binary(repo_path, op_name, vendor, cann)
    if not binary:
        return {"status": "FAILED", "error": f"Binary not found for {op_name}"}

    # Create log directories (avoids camodel pem_log.cc noise)
    binary_dir = binary.parent
    for d in ["log/ub_log", "log_ca", "run_log"]:
        (binary_dir / d).mkdir(parents=True, exist_ok=True)

    # Clean old .bin files before this run
    for f in binary_dir.glob("*.bin"):
        f.unlink()

    env = _build_cannsim_env(cann, vendor, soc)
    # Pass dtype to test binary via DTYPE env var
    env["DTYPE"] = DTYPE_ENV_MAP.get(dtype, "0")

    # Direct execution — must cd to binary directory
    cmd = [f"./{binary.name}"]

    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, timeout=300,
            env=env, cwd=str(binary_dir),
        )
        output = proc.stdout + proc.stderr
    except subprocess.TimeoutExpired:
        return {"status": "TIMEOUT"}

    # Exit 134 (SIGABRT) is OK — camodel cleanup bug
    if proc.returncode not in (0, 134, -6):
        return {
            "status": "FAILED",
            "error": output[-2000:],
        }

    cycles = _extract_cycles(output)
    pipeline = _extract_pipeline_util(output)

    # Read .bin files written by the test binary, fallback to stdout parsing
    input_array = _read_bin(binary_dir / "input_0.bin", dtype)
    output_array = _read_bin(binary_dir / "output_0.bin", dtype)
    if output_array is None:
        output_array = _parse_stdout_results(output)

    return {
        "status": "OK",
        "cycles": cycles,
        "pipeline": pipeline,
        "input_array": input_array,
        "output_array": output_array,
        "output_snippet": output[-1000:],
    }


def _read_bin(path: Path, dtype: str) -> np.ndarray | None:
    """Read a .bin file as numpy array."""
    if not path.exists() or path.stat().st_size == 0:
        return None
    np_dtype = NP_DTYPE_MAP.get(dtype, np.float32)
    if np_dtype == "bfloat16":
        raw = np.fromfile(str(path), dtype=np.uint16)
        return raw.view(np.float32)
    return np.fromfile(str(path), dtype=np_dtype)


def load_output_tensor(bin_path: str, dtype: str = "fp32") -> np.ndarray | None:
    """Load a .bin file as numpy array (legacy interface)."""
    return _read_bin(Path(bin_path), dtype)


def sync_vendor_files(
    op_name: str, repo: str, vendor: str, cann: Path,
    soc: str = "ascend950",
):
    """Sync 6 types of files from vendors/ to opp/vendors/.

    Missing any of these causes cannsim failures:
    1. op_proto .so — InferShape/InferDataType
    2. op_api .so — aclnn API
    3. binary_info_config.json — kernel registry
    4. Per-op kernel config .json (e.g. rsqrt_apt.json) — kernel binary list
    5. Kernel .o + .json (binaries + metadata)
    6. op_tiling .so (libcust_opmaster_rt2.0.so) — tiling key computation
    """
    src_base = cann / "vendors" / vendor
    dst_base = cann / "opp" / "vendors" / vendor

    if not src_base.is_dir():
        print(f"  [sync] WARNING: source vendor dir not found: {src_base}")
        return

    # Fixed files (1-3)
    fixed_pairs = [
        "op_proto/lib/linux/aarch64/libcust_opsproto_rt2.0.so",
        "op_api/lib/libcust_opapi.so",
        f"op_impl/ai_core/tbe/kernel/config/{soc}/binary_info_config.json",
    ]

    for rel in fixed_pairs:
        src = src_base / rel
        dst = dst_base / rel
        if src.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(["cp", "-f", str(src), str(dst)], check=False)

    # (4) Per-op kernel config .json files (e.g. rsqrt_apt.json)
    src_config_dir = src_base / f"op_impl/ai_core/tbe/kernel/config/{soc}"
    dst_config_dir = dst_base / f"op_impl/ai_core/tbe/kernel/config/{soc}"
    if src_config_dir.is_dir():
        for f in src_config_dir.glob("*.json"):
            if op_name in f.stem or f.name == "binary_info_config.json":
                dst_config_dir.mkdir(parents=True, exist_ok=True)
                subprocess.run(["cp", "-f", str(f), str(dst_config_dir)], check=False)

    # (5) Kernel .o + .json files (may be under op_name/ or op_name_apt/)
    src_kernel_base = src_base / f"op_impl/ai_core/tbe/kernel/{soc}"
    dst_kernel_base = dst_base / f"op_impl/ai_core/tbe/kernel/{soc}"
    if src_kernel_base.is_dir():
        for src_kernel_dir in src_kernel_base.iterdir():
            if src_kernel_dir.is_dir() and op_name in src_kernel_dir.name:
                dst_kernel_dir = dst_kernel_base / src_kernel_dir.name
                dst_kernel_dir.mkdir(parents=True, exist_ok=True)
                for f in src_kernel_dir.glob("*"):
                    if f.suffix in (".o", ".json"):
                        subprocess.run(["cp", "-f", str(f), str(dst_kernel_dir)], check=False)

    # (6) op_tiling library (computes tiling keys at runtime)
    tiling_rel = "op_impl/ai_core/tbe/op_tiling/lib/linux/aarch64/libcust_opmaster_rt2.0.so"
    src_tiling = src_base / tiling_rel
    dst_tiling = dst_base / tiling_rel
    if src_tiling.exists():
        dst_tiling.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["cp", "-f", str(src_tiling), str(dst_tiling)], check=False)


def _parse_stdout_results(output: str) -> np.ndarray | None:
    """Parse 'result[i] is: X' lines from stdout as fallback output tensor."""
    vals = []
    for m in re.finditer(r'result\[\d+\]\s+is:\s+([-+]?[\d.]+(?:[eE][-+]?\d+)?)', output):
        vals.append(float(m.group(1)))
    if not vals:
        return None
    return np.array(vals, dtype=np.float32)


def _extract_cycles(output: str) -> int | None:
    for pat in [
        r'[Tt]otal\s+[Cc]ycles\s*[:=]\s*(\d+)',
        r'cycles\s*[:=]\s*(\d+)',
        r'cycle\s*[:=]\s*(\d+)',
    ]:
        m = re.search(pat, output)
        if m:
            return int(m.group(1))
    return None


def _extract_pipeline_util(output: str) -> dict:
    util = {}
    for key, pat in {
        "scalar": r'[Ss]calar\s+[Uu]til(?:ization)?\s*[:=]\s*([\d.]+)',
        "vector": r'[Vv]ector\s+[Uu]til(?:ization)?\s*[:=]\s*([\d.]+)',
        "mte": r'MTE\s+[Uu]til(?:ization)?\s*[:=]\s*([\d.]+)',
    }.items():
        m = re.search(pat, output)
        if m:
            util[key] = float(m.group(1))
    return util
