#!/bin/bash
# Post-edit hook for kernel .cpp files: check for common pitfalls.
#
# This hook provides warnings (exit 0) rather than blocking (exit 2),
# since edits may be incremental and issues fixed in later steps.

if ! command -v jq &>/dev/null; then
  echo "WARNING: jq not found; post-edit kernel checks skipped" >&2
  exit 0
fi

INPUT=$(cat)
FILE_PATH=$(echo "$INPUT" | jq -r '.tool_input.file_path // empty' 2>/dev/null)

if [ -z "$FILE_PATH" ]; then
  exit 0
fi

WARNINGS=""

# Check 1: TBuf::Get() without if constexpr guard
# Heuristic: may over-warn. Manual verification still needed.
if grep -q 'TBuf.*Get\|\.Get<' "$FILE_PATH" 2>/dev/null; then
  GET_COUNT=$(grep -c 'TBuf.*Get\|\.Get<' "$FILE_PATH" 2>/dev/null || echo "0")
  GUARD_COUNT=$(grep -c 'if constexpr' "$FILE_PATH" 2>/dev/null || echo "0")
  if [ "$GET_COUNT" -gt "$GUARD_COUNT" ]; then
    WARNINGS="${WARNINGS}WARNING: Found $GET_COUNT TBuf::Get() calls but only $GUARD_COUNT if-constexpr guards. Every Get() must be guarded by the same condition as its InitBuffer().\n"
  fi
fi

# Check 2: Host-only helpers in device code
if grep -qE '\b(ceil_div|align_down|align_up)\b' "$FILE_PATH" 2>/dev/null; then
  WARNINGS="${WARNINGS}WARNING: Host-only helpers detected. Replace with inline arithmetic before building.\n"
fi

# Check 3: DataCopyPad without byte-count comment
if grep -q 'DataCopyPad' "$FILE_PATH" 2>/dev/null; then
  if ! grep -q 'bytes\|sizeof' "$FILE_PATH" 2>/dev/null; then
    WARNINGS="${WARNINGS}REMINDER: DataCopyPad blockLen is in bytes, not elements. Verify byte counts.\n"
  fi
fi

# Check 4: Missing template instantiations
if grep -q 'template.*Run\|RunOnDevice\|process_tile' "$FILE_PATH" 2>/dev/null; then
  if ! grep -q 'uint16_t\|std::uint16_t' "$FILE_PATH" 2>/dev/null; then
    WARNINGS="${WARNINGS}REMINDER: Explicit template instantiation for uint16_t (fp16) may be missing.\n"
  fi
fi

# Check 5: Ascend950 Reg API forbidden families
if grep -qE 'AscendC::MicroAPI|MicroAPI|Membase::|Membase|membase' "$FILE_PATH" 2>/dev/null; then
  WARNINGS="${WARNINGS}WARNING: Forbidden Ascend950/Reg API family detected. Use AscendC::Reg; do not use MicroAPI or Membase.\n"
fi

# Check 6: raw asc_* calls other than asc_vf_call
RAW_ASC=$(grep -n -E '\basc_[A-Za-z0-9_]+\s*\(' "$FILE_PATH" 2>/dev/null | grep -v 'asc_vf_call' || true)
if [ -n "$RAW_ASC" ]; then
  WARNINGS="${WARNINGS}WARNING: Raw asc_* call detected. In Reg paths, asc_vf_call is the only allowed raw asc_* entrypoint.\n"
fi

# Check 7: classic AscendC compute in a file that appears to use Reg
if grep -q 'AscendC::Reg::\|__simd_vf__\|asc_vf_call' "$FILE_PATH" 2>/dev/null; then
  if grep -qE 'AscendC::(Mul|Muls|Add|Adds|Sub|Div|Exp|Sqrt|Sigmoid|Cast|ReduceSum|Duplicate)\s*\(' "$FILE_PATH" 2>/dev/null; then
    WARNINGS="${WARNINGS}WARNING: Classic AscendC compute/cast/reduce call detected in a Reg-looking file. Prefer __simd_vf__ + AscendC::Reg wrappers.\n"
  fi
fi

# Check 8: Reg wrapper shape and common tail/cast hazards
if grep -q 'AscendC::Reg::' "$FILE_PATH" 2>/dev/null; then
  if ! grep -q '__simd_vf__' "$FILE_PATH" 2>/dev/null || ! grep -q 'asc_vf_call' "$FILE_PATH" 2>/dev/null; then
    WARNINGS="${WARNINGS}REMINDER: Reg compute should normally use __simd_vf__ functions called through asc_vf_call wrappers.\n"
  fi
  if grep -q 'StoreAlign' "$FILE_PATH" 2>/dev/null && ! grep -q 'UpdateMask\|CreateMask' "$FILE_PATH" 2>/dev/null; then
    WARNINGS="${WARNINGS}REMINDER: Reg stores should be protected by explicit full/tail masks; masks are element counts, not bytes.\n"
  fi
  if grep -q 'Reg::Cast' "$FILE_PATH" 2>/dev/null; then
    if ! grep -q 'CastTrait' "$FILE_PATH" 2>/dev/null; then
      WARNINGS="${WARNINGS}REMINDER: Reg casts should specify AscendC::Reg::CastTrait.\n"
    fi
    if grep -q 'bfloat16_t\|half\|uint16_t\|std::uint16_t' "$FILE_PATH" 2>/dev/null; then
      if ! grep -q 'DIST_UNPACK_B16\|DIST_PACK_B32' "$FILE_PATH" 2>/dev/null; then
        WARNINGS="${WARNINGS}REMINDER: B16 Reg casts usually need DIST_UNPACK_B16 and/or DIST_PACK_B32.\n"
      fi
    fi
  fi
  if grep -q 'GetValue' "$FILE_PATH" 2>/dev/null; then
    WARNINGS="${WARNINGS}REMINDER: Avoid pulling Reg-produced scalar values through LocalTensor::GetValue(); keep scalar finalization and broadcast inside Reg wrappers.\n"
  fi
  # Optional VF fusion limit: enforced only if VF_FUSION_LIMIT env var is set to a positive integer.
  # When unset, no limit is checked (default). Counts AscendC::Reg::{Add,Adds,Sub,Mul,Muls,Div,
  # Max,Exp,Sqrt,Reduce,Cast,Duplicate} calls inside each __simd_vf__ ... { ... } block;
  # load/store/mask helpers are excluded.
  if [ -n "${VF_FUSION_LIMIT:-}" ] && [ "${VF_FUSION_LIMIT}" -gt 0 ] 2>/dev/null; then
    OVER_FUSION=$(awk -v limit="$VF_FUSION_LIMIT" '
      /__simd_vf__/ { in_fn = 1; depth = 0; count = 0; saw_open = 0 }
      in_fn {
        s = $0
        while ((p = index(s, "{")) > 0) { depth++; saw_open = 1; s = substr(s, p + 1) }
        s = $0
        while ((p = index(s, "}")) > 0) { depth--; s = substr(s, p + 1) }
        s = $0
        while (match(s, /AscendC::Reg::(Add|Adds|Sub|Mul|Muls|Div|Max|Exp|Sqrt|Reduce|Cast|Duplicate)[^A-Za-z0-9_]/)) {
          count++
          s = substr(s, RSTART + RLENGTH)
        }
        if (saw_open && depth == 0) {
          if (count > limit) print count
          in_fn = 0
        }
      }
    ' "$FILE_PATH" 2>/dev/null)
    if [ -n "$OVER_FUSION" ]; then
      WARNINGS="${WARNINGS}WARNING: A __simd_vf__ function fuses more than the configured VF_FUSION_LIMIT=${VF_FUSION_LIMIT} VF compute instructions. Split into multiple wrappers chained via separate asc_vf_call invocations.\n"
    fi
  fi
fi

if [ -n "$WARNINGS" ]; then
  printf "%b" "$WARNINGS" >&2
fi

exit 0
