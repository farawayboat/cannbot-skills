#!/usr/bin/env bash
# Copyright (C) 2026 CANN. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
# =============================================================================
# Test: Skill Eval Runner
# =============================================================================
# Wrapper script to run skill evaluation tests from run-tests.sh
# Converts test-skill-eval.py output to CI-compatible format
#
# Usage:
#   ./test-skill-eval-runner.sh [skill-path] [options]
#   SKILL_PATH=/path/to/skill ./test-skill-eval-runner.sh
#
# Options:
#   --platform NAME    Platform: claude or opencode (default: PLATFORM env or opencode)
#   --ci-output PATH   Save CI-compatible JSON output to PATH
#   --no-llm           Don't use LLM to generate test cases
#   --skip-trigger     Skip trigger tests
#   --skip-functional  Skip functional tests
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TEST_SCRIPT="$SCRIPT_DIR/test-skill-eval.py"

# Parse arguments
SKILL_PATH_ARG=""
PLATFORM_ARG=""
CI_OUTPUT=""
EXTRA_ARGS=""

while [[ $# -gt 0 ]]; do
    case "$1" in
        --platform)
            PLATFORM_ARG="$2"
            shift 2
            ;;
        --ci-output)
            CI_OUTPUT="$2"
            shift 2
            ;;
        --no-llm|--skip-trigger|--skip-functional)
            EXTRA_ARGS+=" $1"
            shift
            ;;
        *)
            if [[ -z "$SKILL_PATH_ARG" ]]; then
                SKILL_PATH_ARG="$1"
            else
                EXTRA_ARGS+=" $1"
            fi
            shift
            ;;
    esac
done

# Use positional arg or environment variable
SKILL_PATH="${SKILL_PATH_ARG:-$SKILL_PATH}"

# Determine platform: arg > env > default
EVAL_PLATFORM="${PLATFORM_ARG:-${PLATFORM:-opencode}}"

if [[ -z "$SKILL_PATH" ]]; then
    echo "Error: No skill path specified"
    echo "Usage: $0 <skill-path> [--platform claude|opencode] [--ci-output PATH] [--no-llm] [--skip-trigger] [--skip-functional]"
    echo "Or set SKILL_PATH environment variable"
    exit 1
fi

if [[ ! -f "$TEST_SCRIPT" ]]; then
    echo "Error: test-skill-eval.py not found at $TEST_SCRIPT"
    exit 1
fi

if [[ ! -f "$SKILL_PATH/SKILL.md" ]]; then
    echo "Error: SKILL.md not found at $SKILL_PATH"
    exit 1
fi

# Build command
CMD="python3 $TEST_SCRIPT $SKILL_PATH --platform $EVAL_PLATFORM"

if [[ -n "$CI_OUTPUT" ]]; then
    CMD+=" --ci-output $CI_OUTPUT"
fi

[[ -n "$EXTRA_ARGS" ]] && CMD+=" $EXTRA_ARGS"

# Run tests
echo "Running skill evaluation for: $SKILL_PATH (platform: $EVAL_PLATFORM)"
eval "$CMD"

echo ""
echo "Test completed. Platform: $EVAL_PLATFORM, CI output: $CI_OUTPUT"
