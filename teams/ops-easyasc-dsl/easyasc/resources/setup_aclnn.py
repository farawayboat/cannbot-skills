import logging

_LOGGER = logging.getLogger(__name__)

import os

ASCEND_OP_EXTENSION_NAME = "test_aclnnop"
ASCEND_OP_SRC_FILES = ["test.cpp"]
ASCEND_TOOLKIT_INSTALL_PATH = "/home/ma-user/work/ascend-toolkit/latest"
CUSTOM_OP_PATH = ASCEND_TOOLKIT_INSTALL_PATH + "/opp"

ASCEND_INCLUDE_PATHS = [
    ASCEND_TOOLKIT_INSTALL_PATH + "/aarch64-linux/include",
    ASCEND_TOOLKIT_INSTALL_PATH + "/acllib/include",
    CUSTOM_OP_PATH + "/vendors/customize/op_api/include/",
    "./",
]
# aclnn host test (test.cpp): omit hccl and opapi (not needed here; some CANN trees lack -lhccl/-lopapi).
ASCEND_LIBRARIES = [
    "runtime",
    "ascendcl",
    "stdc++",
    "nnopbase",
    "msprofiler",
    "cust_opapi",
]
ASCEND_LIBRARY_PATHS = [
    ASCEND_TOOLKIT_INSTALL_PATH + "/runtime/lib64",
    ASCEND_TOOLKIT_INSTALL_PATH + "/aarch64-linux/lib64",
    CUSTOM_OP_PATH + "/vendors/customize/op_api/lib/",
]

cmd = "g++ -O2 "
cmd += " ".join(ASCEND_OP_SRC_FILES) + " "

cmd += " ".join(["-L" + p for p in ASCEND_LIBRARY_PATHS]) + " "
cmd += " ".join(["-I" + p for p in ASCEND_INCLUDE_PATHS]) + " "
cmd += " ".join(["-l" + lib for lib in ASCEND_LIBRARIES]) + " "
cmd += "-o " + ASCEND_OP_EXTENSION_NAME + " -std=c++17 -pthread "
cmd += "-Wl,-rpath=" + ASCEND_TOOLKIT_INSTALL_PATH + "/aarch64-linux/lib64 "

_LOGGER.info("--> Compiling aclnn testcase...")
os.system(cmd)
