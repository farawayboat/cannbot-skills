#!/bin/bash
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ============================================================================
set -e

SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)
TEMPLATE_DIR="$SCRIPT_DIR/references/add_example"

camel_to_snake() {
  echo "$1" | sed -E 's/([A-Z])/_\1/g; s/^_//' | tr '[:upper:]' '[:lower:]'
}

if [[ "$1" =~ ^--genop= ]]; then
  GENOP="${1#*=}"
  OP_CLASS="${GENOP%%/*}"
  OP_NAME="${GENOP#*/}"

  if [[ -z "$OP_CLASS" || -z "$OP_NAME" ]]; then
    echo "用法: bash build.sh --genop=op_class/op_name"
    echo "示例: bash build.sh --genop=CustomOps/AddExample"
    exit 1
  fi

  OP_SNAKE=$(camel_to_snake "$OP_NAME")
  TARGET_DIR="$PWD/$OP_CLASS/$OP_NAME"

  if [[ -d "$TARGET_DIR" ]]; then
    echo "错误: 目录已存在: $TARGET_DIR"
    exit 1
  fi

  echo "创建算子工程: $OP_CLASS/$OP_NAME (snake_case: $OP_SNAKE)"

  mkdir -p "$(dirname "$TARGET_DIR")"
  cp -r "$TEMPLATE_DIR" "$TARGET_DIR"

  # 重命名文件: add_example → snake_case
  find "$TARGET_DIR" -depth -name '*add_example*' | while read -r f; do
    mv "$f" "${f//add_example/$OP_SNAKE}"
  done

  # 替换文件内容
  find "$TARGET_DIR" -type f \( -name '*.cpp' -o -name '*.h' -o -name '*.txt' \
    -o -name '*.md' -o -name '*.sh' -o -name '*.py' -o -name '*.ini' \) \
    -exec sed -i '' "s/add_example/$OP_SNAKE/g" {} \;

  find "$TARGET_DIR" -type f \( -name '*.cpp' -o -name '*.h' -o -name '*.md' \
    -o -name '*.txt' -o -name '*.sh' \) \
    -exec sed -i '' "s/AddExample/$OP_NAME/g" {} \;

  echo "完成: $TARGET_DIR"
  exit 0
fi

echo "用法: bash build.sh --genop=op_class/op_name"
echo "示例: bash build.sh --genop=CustomOps/AddExample"
