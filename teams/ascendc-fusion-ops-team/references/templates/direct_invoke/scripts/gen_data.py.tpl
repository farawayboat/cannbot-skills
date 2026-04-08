#!/usr/bin/env python3
"""Generate test data for {{OpName}} kernel direct invoke."""

import numpy as np
import os

os.makedirs("input", exist_ok=True)
os.makedirs("output", exist_ok=True)

# ===== Shape & dtype parameters =====
# TODO: tester fills from spec.json
# shape = (...)
# dtype = np.float16

# ===== Generate input data =====
# np.random.seed(42)
# TODO: tester fills input generation

# ===== Golden computation =====
# TODO: tester fills golden computation matching kernel's data path

# ===== Save files =====
# TODO: tester fills file save
