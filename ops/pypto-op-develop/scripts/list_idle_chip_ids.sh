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

if ! command -v npu-smi >/dev/null 2>&1; then
    echo "npu-smi not found" >&2
    exit 1
fi

# 使用 npu-smi info -m 获取所有 chip，再逐 chip 用 -t usages 查询 Aicore Usage 判空闲。
# -m 输出格式：NPU_ID  Chip_ID  Chip_Logic_ID  Chip_Name
# 排除 MCU（管理芯片）和 Chip_Logic_ID 为 "-" 的行。
result=""
while read -r npu_id chip_id logic_id chip_name; do
    [ "$logic_id" = "-" ] && continue
    case "$chip_name" in Mcu|MCU|mcu) continue ;; esac
    aicore=$(npu-smi info -t usages -i "$npu_id" -c "$chip_id" 2>/dev/null \
        | awk -F: '/Aicore Usage Rate/ {gsub(/[ %\t]/, "", $2); print $2}')
    if [ "${aicore:-0}" -eq 0 ]; then
        result="${result}${result:+ }${logic_id}"
    fi
done < <(npu-smi info -m 2>&1 | awk 'NR>1 && $1 ~ /^[0-9]+$/ && $2 ~ /^[0-9]+$/ {print $1, $2, $3, $4}')

[ -n "$result" ] && echo "$result"
