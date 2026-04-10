from typing import TYPE_CHECKING, Any, Callable, Dict, List, Optional, Tuple, Union

import torch

from ....utils.Tensor import Tensor
from ....utils.datatype import DataTypeValue
from ....utils.reg import MaskReg, Reg
from ....utils.var import Var

if TYPE_CHECKING:
    from ....utils.instruction import Instruction
    from ...pipe_base import SimInstruction
    from ...vec import Vec


Number = Union[int, float, bool]
