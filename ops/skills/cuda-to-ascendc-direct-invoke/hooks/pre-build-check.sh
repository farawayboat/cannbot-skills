#!/bin/bash
# Pre-build hook: grep kernel source files for host-only helpers that will fail
# in __aicore__ device compilation context.
#
# Assumes CWD is the project root when invoked from a skill runner or local shell workflow.
#
# Exit 0 = allow build
# Exit 2 = block build (host-only helpers found)

KERNEL_DIR="asc-kernel/src"

if [ ! -d "$KERNEL_DIR" ]; then
  exit 0
fi

# Known host-only helpers that fail in device compilation (failed 3+ times historically).
# Extend this list when new offenders are discovered.
HOST_ONLY_PATTERN='ceil_div|align_down|align_up'

MATCHES=$(grep -rn -E "\b($HOST_ONLY_PATTERN)\b" --include='*.cpp' "$KERNEL_DIR" 2>/dev/null || true)

if [ -n "$MATCHES" ]; then
  echo "BLOCKED: Host-only helpers found in kernel code (will fail in __aicore__ compilation):" >&2
  echo "$MATCHES" >&2
  echo "" >&2
  echo "Replace with inline arithmetic: e.g., (a + b - 1) / b instead of ceil_div(a, b)" >&2
  exit 2
fi

exit 0
