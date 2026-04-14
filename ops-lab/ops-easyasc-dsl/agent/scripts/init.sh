#!/usr/bin/env bash
# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
ARCHIVE_PATH="${REPO_ROOT}/agent/assets/ops-easyasc-dsl-runtime.tar.gz"

if [[ ! -f "${ARCHIVE_PATH}" ]]; then
    echo "archive not found: ${ARCHIVE_PATH}" >&2
    exit 1
fi

missing=0
for path in easyasc doc doc_cn; do
    if [[ ! -e "${REPO_ROOT}/${path}" ]]; then
        missing=1
        break
    fi
done

if [[ "${missing}" -eq 0 ]]; then
    echo "easyasc/, doc/, and doc_cn/ are already present."
    exit 0
fi

tar -xzf "${ARCHIVE_PATH}" -C "${REPO_ROOT}" --skip-old-files
echo "restored easyasc/, doc/, and doc_cn/ from ${ARCHIVE_PATH}"
