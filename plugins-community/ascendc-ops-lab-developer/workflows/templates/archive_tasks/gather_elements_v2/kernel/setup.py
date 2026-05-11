<<<<<<< HEAD
=======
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

>>>>>>> 9fba4bf (重构并合并 yangxiaojun0126 的 14 个提交)
import os
import glob
import subprocess
from pathlib import Path

import setuptools
from setuptools.command.build_ext import build_ext
from torch_npu.utils.cpp_extension import NpuExtension

HERE = Path(__file__).resolve().parent
BUILD_DIR = HERE / "build"


class BuildExt(build_ext):
    def run(self):
        so_files = glob.glob(str(BUILD_DIR / "gather_elements_v2_ext*.so"))
        if not so_files:
            os.makedirs(BUILD_DIR, exist_ok=True)
            soc_ver = os.environ.get("SOC_VERSION", "Ascend910B2")
            ascend = os.environ.get("ASCEND_HOME_PATH", "")
            subprocess.check_call(
                ["cmake", str(HERE),
                 f"-DSOC_VERSION={soc_ver}",
                 f"-DASCEND_CANN_PACKAGE_PATH={ascend}",
                 "-DCMAKE_BUILD_TYPE=Release"],
                cwd=BUILD_DIR)
            subprocess.check_call(
                ["make", f"-j{os.cpu_count()}"], cwd=BUILD_DIR)

        self.build_lib = str(BUILD_DIR)
        super().run()


setuptools.setup(
    name="gather_elements_v2",
    version="0.1.0",
    description="gather_elements_v2 AscendC kernel — registers torch.ops.npu.gather_elements_v2",
    ext_modules=[NpuExtension("gather_elements_v2_ext", sources=[])],
    cmdclass={"build_ext": BuildExt},
    license="BSD 3-Clause",
    python_requires=">=3.8",
)
