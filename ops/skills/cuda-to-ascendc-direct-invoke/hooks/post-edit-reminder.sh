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

if [ -n "$WARNINGS" ]; then
  printf "%b" "$WARNINGS" >&2
fi

exit 0
