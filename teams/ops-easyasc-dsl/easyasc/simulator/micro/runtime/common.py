from typing import Any, Callable, Dict, List, Optional, Tuple, TYPE_CHECKING, Union

import torch

from ....utils.datatype import DataTypeValue
from ....utils.reg import MaskReg, Reg
from ....utils.Tensor import Tensor
from ....utils.var import Var

Number = Union[int, float, bool]

if TYPE_CHECKING:
    pass
