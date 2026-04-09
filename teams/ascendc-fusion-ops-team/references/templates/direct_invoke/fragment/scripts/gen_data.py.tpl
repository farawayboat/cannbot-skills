#!/usr/bin/env python3
"""Generate test data for {{OpName}} fragment: {{fragment_name}} ({{fragment_type}}).

Fragment inputs:  {{fragment_inputs}}
Fragment outputs: {{fragment_outputs}}
Math definition:  {{fragment_math}}
"""

import numpy as np
import os

os.makedirs("input", exist_ok=True)
os.makedirs("output", exist_ok=True)

# ===== Fragment shape & dtype parameters =====
# TODO: implementer fills from fragment table in design.md
# shape = (...)
# dtype = np.float16

# ===== Generate fragment input data =====
# np.random.seed(42)
# TODO: implementer generates input data matching fragment's input tensors

# ===== Golden computation (implements fragment's math definition) =====
# TODO: implementer writes Python reference matching the fragment's math_definition
# For data_move fragments: golden = input (bit-exact copy)
# For compute fragments: golden = math_definition(input)

# ===== Save files =====
# TODO: implementer saves input/*.bin and output/golden_*.bin
