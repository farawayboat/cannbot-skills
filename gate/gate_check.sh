# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------


#!/bin/bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="${REPO_ROOT:-$(cd "$SCRIPT_DIR/.." && pwd)}"
SKILLS_DIR="$REPO_ROOT/skills"
FRAMEWORK_DIR="$SKILLS_DIR/skill-test-framework"
TEST_BOT_DEV_URL="${TEST_BOT_DEV_URL:-https://gitcode.com/cann/test-bot-dev.git}"
TARGET_BRANCH="${CI_MERGE_REQUEST_TARGET_BRANCH_NAME:-master}"

# =========================================================================
# Phase 1: 环境初始化
# =========================================================================
echo "=== Phase 1: Environment Setup ==="
echo "Repository root: $REPO_ROOT"

# =========================================================================
# Phase 2: 检测变更文件
# =========================================================================
echo "=== Phase 2: Detect Changed Files ==="
if [ -z "${CHANGED_FILES:-}" ]; then
    git fetch origin "$TARGET_BRANCH" --depth=1 2>/dev/null || true
    CHANGED_FILES=$(git diff --name-only "origin/$TARGET_BRANCH"...HEAD 2>/dev/null || true)
fi

if [ -z "$CHANGED_FILES" ]; then
    echo "No changed files detected. Exiting."
    exit 0
fi
echo "Changed files:"
echo "$CHANGED_FILES"

readarray -t changed_files_array <<< "$CHANGED_FILES"

# =========================================================================
# Phase 3: 拉取 skill-test-framework
# =========================================================================
echo "=== Phase 3: Fetch skill-test-framework ==="
TEMP_DIR=$(mktemp -d)
trap "rm -rf $TEMP_DIR" EXIT

git clone --depth 1 "$TEST_BOT_DEV_URL" "$TEMP_DIR" &
CLONE_PID=$!

mkdir -p "$SKILLS_DIR"

wait "$CLONE_PID" || {
    echo "ERROR: Failed to clone test-bot-dev from $TEST_BOT_DEV_URL"
    exit 1
}

rm -rf "$FRAMEWORK_DIR"
cp -r "$TEMP_DIR/skills/skill-test-framework" "$FRAMEWORK_DIR"
echo "Framework copied to: $FRAMEWORK_DIR"

pip install -r "$FRAMEWORK_DIR/scripts/requirements.txt" --quiet

# =========================================================================
# Phase 4: 覆盖为 cannbot-skills 专用配置
# =========================================================================
echo "=== Phase 4: Override Config ==="
CONFIG_DIR="$FRAMEWORK_DIR/config"
mkdir -p "$CONFIG_DIR"

cp "$SCRIPT_DIR/skill-test.config" "$CONFIG_DIR/skill-test.config"
echo "Config overridden: $CONFIG_DIR/skill-test.config"

# =========================================================================
# Phase 5: 执行门禁检查
# =========================================================================
echo "=== Phase 5: Run Gate Check ==="

python "$FRAMEWORK_DIR/scripts/main.py" \
    --repo-root "$REPO_ROOT" \
    --changed-files "${changed_files_array[@]}"

EXIT_CODE=$?

if [ $EXIT_CODE -eq 0 ]; then
    echo "Gate check PASSED"
else
    echo "Gate check FAILED with exit code: $EXIT_CODE"
fi

exit $EXIT_CODE
