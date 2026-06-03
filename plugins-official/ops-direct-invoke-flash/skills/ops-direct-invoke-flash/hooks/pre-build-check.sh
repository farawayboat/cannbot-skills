#!/bin/bash
# Pre-build hook: grep kernel source files for host-only helpers that will fail
# in __aicore__ device compilation context.
#
# Assumes CWD is the project root (standard for Claude Code hooks).
#
# Exit 0 = allow build
# Exit 2 = block build (host-only helpers found)

KERNEL_DIRS=""
for dir in "asc-kernel/src" "csrc"; do
  if [ -d "$dir" ]; then
    KERNEL_DIRS="$KERNEL_DIRS $dir"
  fi
done

if [ -z "$KERNEL_DIRS" ]; then
  exit 0
fi

# Known host-only helpers that fail in device compilation (failed 3+ times historically).
# Extend this list when new offenders are discovered.
HOST_ONLY_PATTERN='ceil_div|align_down|align_up'

MATCHES=$(grep -rn -E "\b($HOST_ONLY_PATTERN)\b" --include='*.cpp' --include='*.asc' $KERNEL_DIRS 2>/dev/null || true)

if [ -n "$MATCHES" ]; then
  echo "BLOCKED: Host-only helpers found in kernel code (will fail in __aicore__ compilation):" >&2
  echo "$MATCHES" >&2
  echo "" >&2
  echo "Replace with inline arithmetic: e.g., (a + b - 1) / b instead of ceil_div(a, b)" >&2
  exit 2
fi

# Ascend950 Reg API guardrails. These checks are intentionally lexical: they
# catch common forbidden APIs before a slow build reaches device compilation.
FORBIDDEN_PATTERN='AscendC::MicroAPI|MicroAPI|Membase::|Membase|membase'
FORBIDDEN_MATCHES=$(grep -rn -E "$FORBIDDEN_PATTERN" --include='*.cpp' --include='*.asc' $KERNEL_DIRS 2>/dev/null || true)

if [ -n "$FORBIDDEN_MATCHES" ]; then
  echo "BLOCKED: Forbidden Ascend950/Reg API family found in kernel code:" >&2
  echo "$FORBIDDEN_MATCHES" >&2
  echo "" >&2
  echo "Use AscendC::Reg for operator compute; do not use MicroAPI or Membase." >&2
  exit 2
fi

RAW_ASC_MATCHES=$(grep -rn -E '\basc_[A-Za-z0-9_]+\s*\(' --include='*.cpp' --include='*.asc' $KERNEL_DIRS 2>/dev/null | grep -v 'asc_vf_call' || true)

if [ -n "$RAW_ASC_MATCHES" ]; then
  echo "BLOCKED: Raw asc_* C API calls found in kernel code:" >&2
  echo "$RAW_ASC_MATCHES" >&2
  echo "" >&2
  echo "In Reg paths, asc_vf_call is the only allowed raw asc_* entrypoint." >&2
  exit 2
fi

CLASSIC_COMPUTE_PATTERN='AscendC::(Mul|Muls|Add|Adds|Sub|Div|Exp|Sqrt|Sigmoid|Cast|ReduceSum|Duplicate)\s*\('
REG_MODE_FILES=$(
  {
    grep -rl -E 'AscendC::Reg::|__simd_vf__|asc_vf_call' --include='*.cpp' --include='*.asc' $KERNEL_DIRS 2>/dev/null
    find $KERNEL_DIRS -type f \( -name '*.cpp' -o -name '*.asc' \) -path '*dav-3510*' 2>/dev/null
  } | sort -u
)
CLASSIC_COMPUTE_MATCHES=""
if [ -n "$REG_MODE_FILES" ]; then
  CLASSIC_COMPUTE_MATCHES=$(grep -n -E "$CLASSIC_COMPUTE_PATTERN" $REG_MODE_FILES 2>/dev/null | grep -v 'AscendC::Reg::' || true)
fi

if [ -n "$CLASSIC_COMPUTE_MATCHES" ]; then
  echo "BLOCKED: Classic AscendC compute/cast/reduce calls found in kernel code:" >&2
  echo "$CLASSIC_COMPUTE_MATCHES" >&2
  echo "" >&2
  echo "For Ascend950 Reg paths, wrap vector compute/cast/reduce with __simd_vf__ + AscendC::Reg + asc_vf_call." >&2
  exit 2
fi

exit 0
