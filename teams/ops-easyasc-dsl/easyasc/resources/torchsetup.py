import logging

_LOGGER = logging.getLogger(__name__)

import os
import platform
from setuptools import setup
from torch.utils import cpp_extension


# # some global variables
ASCEND_LIBRARIES = [
    "runtime",
    "ascendcl",
    "stdc++",
    "hccl",
    "nnopbase",
    "opapi",
    "msprofiler",
    "cust_opapi",
]
ASCEND_TOOLKIT_INSTALL_PATH = os.environ["ASCEND_HOME_PATH"]
CUSTOM_OP_PATH = os.path.abspath(".")
machine = platform.machine()
if machine != "x86_64":
    machine = "aarch64"

_LOGGER.info("Ascend Home:", ASCEND_TOOLKIT_INSTALL_PATH)
_LOGGER.info("Custom Op:", CUSTOM_OP_PATH)
_LOGGER.info("CPU arch:", machine)

PYTORCH_EXTENSION_NAME = "custop_torchapi"
PYTORCH_INTERFACE_CPP_FILES = ["custop_torchapi.cpp"]


# build pytorch extension
import torch_npu

torch_npu_path = torch_npu.__file__
torch_npu_path = "/".join(torch_npu_path.split("/")[:-1])
custop_lib = CUSTOM_OP_PATH + "/vendors/customize/op_api/lib/"
extra_link_args = [f"-Wl,-rpath={torch_npu_path}/lib", f"-Wl,-rpath={custop_lib}"]
setup(
    name=PYTORCH_EXTENSION_NAME,
    ext_modules=[
        cpp_extension.CppExtension(
            PYTORCH_EXTENSION_NAME,
            PYTORCH_INTERFACE_CPP_FILES,
            include_dirs=[
                torch_npu_path + "/include",
                CUSTOM_OP_PATH + "/vendors/customize/op_api/include/",
                ASCEND_TOOLKIT_INSTALL_PATH + f"/{machine}-linux/include",
                ASCEND_TOOLKIT_INSTALL_PATH + "/acllib/include",
            ],
            library_dirs=[
                torch_npu_path + "/lib",
                ASCEND_TOOLKIT_INSTALL_PATH + "/runtime/lib64",
                ASCEND_TOOLKIT_INSTALL_PATH + f"/{machine}-linux/lib64",
                CUSTOM_OP_PATH + "/vendors/customize/op_api/lib/",
            ],
            libraries=ASCEND_LIBRARIES + ["torch_npu"],
            extra_link_args=extra_link_args,
        )
    ],
    cmdclass={"build_ext": cpp_extension.BuildExtension},
)
