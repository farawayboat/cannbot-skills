# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

from .allcore_sync import AllCoreSyncState
from .base import SimulatorBase
from .core import Core
from .cube import Cube
from .pipe import FIXPipe, MPipe, MTE1Pipe, MTE2Pipe, MTE3Pipe, PipeBase, VPipe
from .vec import Vec

__all__ = [
    "Core",
    "Cube",
    "PipeBase",
    "MTE2Pipe",
    "MTE3Pipe",
    "MTE1Pipe",
    "MPipe",
    "FIXPipe",
    "VPipe",
    "Vec",
    "SimulatorBase",
    "AllCoreSyncState",
]

# reference: https://www.hiascend.com/document/detail/zh/CANNCommunityEdition/850/opdevg/Ascendcopdevg/atlas_ascendc_10_00027.html
