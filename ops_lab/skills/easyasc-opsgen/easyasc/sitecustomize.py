"""Repo-local Python startup tweaks.

Disables on-disk bytecode generation so the repository does not accumulate
`__pycache__` directories during local runs and tests.
"""

import sys

sys.dont_write_bytecode = True
