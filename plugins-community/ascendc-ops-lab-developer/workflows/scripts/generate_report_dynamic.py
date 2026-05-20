#!/usr/bin/env python3
# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

# Thin wrapper around the canonical ops-lab version.
# Canonical source: ops-lab/tilelang-to-ascendc/skills/ascendc-performance-analyzer/script/generate_report_dynamic.py

import sys
from pathlib import Path

_OPSLAB_SCRIPTS = (
    Path(__file__).resolve().parents[3]
    / "ops-lab"
    / "tilelang-to-ascendc"
    / "skills"
    / "ascendc-performance-analyzer"
    / "script"
)
if str(_OPSLAB_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_OPSLAB_SCRIPTS))

# All shared logic is imported from the canonical ops-lab module.
from generate_report_dynamic import (  # noqa: E402
    _is_valid_table_row,
    extract_table_data,
    _parse_args,
    _collect_trace_data,
    _write_report,
    main,
)

if __name__ == "__main__":
    main()
