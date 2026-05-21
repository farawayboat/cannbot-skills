#!/usr/bin/env python3
# Copyright 2026 Huawei Technologies Co., Ltd.
# All Rights Reserved.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""AscendC 实现退化检测脚本 — 通过 AST 静态分析检查生成代码是否退化为 PyTorch 原生实现.

检测四种退化类型:
  Type 1: 无 AscendC kernel 扩展导入（纯 PyTorch）
  Type 2: 有扩展导入但 forward() 未调用 kernel 函数
  Type 3: forward() 调用了 kernel 但仍有部分计算使用 torch 接口
  Type 4: forward() 中存在逐元素 Python for 循环（标量写法退化）

用法:
    python validate_ascendc_impl.py <file_path> [--json]

退出码: 0 = 通过, 1 = 检测到退化
"""
import ast
import argparse
import json
import logging
import sys

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# 白名单：forward() 中允许的 torch 调用和 tensor 方法
# ---------------------------------------------------------------------------

ALLOWED_TORCH_FUNCS = {
    "empty", "empty_like", "empty_strided",
    "zeros", "zeros_like", "ones", "ones_like",
    "full", "full_like", "tensor", "arange", "linspace",
    "as_tensor", "contiguous", "to", "view", "view_as",
    "reshape", "permute", "transpose", "expand", "expand_as",
    "flatten", "unflatten", "unsqueeze", "squeeze",
    "narrow", "clone", "detach", "t",
    "type", "float", "half", "bfloat16", "int", "long", "bool", "double",
    "cpu", "npu", "cuda", "item", "tolist",
    "requires_grad_", "zero_", "index_select",
    "is_npu", "is_cuda", "size", "shape", "stride", "numel",
    "dtype", "device", "dim", "is_contiguous", "data_ptr",
    "element_size", "storage_offset",
}

FORBIDDEN_TORCH_FUNCS = {
    "sum", "mean", "max", "min", "prod", "cumsum", "cumprod",
    "argmax", "argmin", "var", "std",
    "matmul", "mm", "bmm", "addmm",
    "add", "sub", "mul", "div", "fmod", "remainder",
    "add_", "sub_", "mul_", "div_",
    "relu", "sigmoid", "tanh", "gelu", "silu", "elu", "leaky_relu",
    "relu_", "sigmoid_", "tanh_",
    "exp", "log", "log2", "log10", "sqrt", "pow", "abs",
    "sin", "cos", "clamp", "clamp_", "ceil", "floor", "round",
    "tril", "triu", "softmax", "log_softmax",
    "norm", "normalize", "dist",
    "dot", "cross", "tensordot", "einsum",
    "conv1d", "conv2d", "conv3d", "conv_transpose1d",
    "linear", "bilinear",
    "interpolate", "upsample", "grid_sample",
    "scatter", "gather", "index_add", "index_copy",
    "sort", "argsort", "topk", "where",
    "stack", "cat", "vstack", "hstack", "dstack",
    "split", "chunk", "unbind",
    "pad", "constant_pad_nd", "zero_pad",
    "fft", "stft", "istft",
}

ALLOWED_BUILTIN_FUNCS = {
    "min", "max", "abs", "len", "range", "int", "float", "bool",
    "list", "tuple", "str", "type", "isinstance", "print",
    "enumerate", "zip", "map", "filter", "sorted", "reversed",
    "hasattr", "getattr", "setattr",
}


# ---------------------------------------------------------------------------
# AST 分析器
# ---------------------------------------------------------------------------

class AscendCImplAnalyzer(ast.NodeVisitor):
    _VISIT_METHODS = {
        ast.Import: '_visit_import',
        ast.ImportFrom: '_visit_import_from',
        ast.FunctionDef: '_visit_function_def',
    }

    def __init__(self):
        self.has_ext_import = False
        self.ext_module_name = None
        self.forward_func = None
        self.forward_calls_kernel = False
        self.forward_has_torch_compute = False
        self.forward_has_scalar_loop = False
        self.issues = []

    def visit(self, node):
        method_name = self._VISIT_METHODS.get(type(node))
        if method_name:
            method = getattr(self, method_name, self.generic_visit)
            return method(node)
        return self.generic_visit(node)

    def get_result(self):
        if not self.has_ext_import:
            return "Type1", "无 AscendC kernel 扩展导入（纯 PyTorch）"
        if not self.forward_calls_kernel:
            return "Type2", "有扩展导入但 forward() 未调用 kernel 函数"
        if self.forward_has_torch_compute:
            return "Type3", "forward() 中仍有部分计算使用 torch 接口"
        if self.forward_has_scalar_loop:
            return "Type4", "forward() 中存在逐元素 Python for 循环"
        return None, None

    def _visit_import(self, node):
        for alias in node.names:
            name = alias.name
            if self._is_ext_module(name):
                self.has_ext_import = True
                self.ext_module_name = alias.asname or name
        self.generic_visit(node)

    def _visit_import_from(self, node):
        if node.module and self._is_ext_module(node.module):
            self.has_ext_import = True
            self.ext_module_name = node.names[0].asname or node.names[0].name
        self.generic_visit(node)

    def _is_ext_module(self, name):
        return name.endswith("_ext") or "ascendc" in name.lower() or "custom" in name.lower()

    def _visit_function_def(self, node):
        if node.name == "forward":
            self.forward_func = node
            self._analyze_forward(node)
        self.generic_visit(node)

    def _analyze_forward(self, node):
        for child in ast.walk(node):
            self._check_call(child)
            self._check_loop(child)

    def _check_call(self, node):
        if not isinstance(node, ast.Call):
            return
        func_name = self._get_call_name(node.func)
        self._detect_kernel_call(func_name)
        self._detect_torch_compute(func_name)

    def _detect_kernel_call(self, func_name):
        if not func_name:
            return
        if self._is_kernel_call(func_name):
            self.forward_calls_kernel = True

    def _is_kernel_call(self, func_name):
        has_kernel = "kernel" in func_name.lower()
        if self.ext_module_name:
            return has_kernel or self.ext_module_name in func_name
        return has_kernel

    def _detect_torch_compute(self, func_name):
        if not func_name:
            return
        parts = func_name.split(".")
        base = parts[-1] if parts else func_name
        if base in FORBIDDEN_TORCH_FUNCS:
            self.forward_has_torch_compute = True
            self.issues.append(f"Type3: forward() 中禁止调用 torch.{base}")

    def _check_loop(self, node):
        if not isinstance(node, ast.For):
            return
        if self._is_scalar_element_loop(node):
            self.forward_has_scalar_loop = True
            self.issues.append("Type4: forward() 中存在逐元素 Python for 循环")

    def _get_call_name(self, node):
        if isinstance(node, ast.Name):
            return node.id
        if isinstance(node, ast.Attribute):
            parts = []
            n = node
            while isinstance(n, ast.Attribute):
                parts.append(n.attr)
                n = n.value
            if isinstance(n, ast.Name):
                parts.append(n.id)
            return ".".join(reversed(parts))
        return None

    def _is_scalar_element_loop(self, node):
        """检测是否为逐元素遍历 tensor 的 for 循环."""
        iter_var = node.target.id if isinstance(node.target, ast.Name) else None
        if not iter_var:
            return False
        return self._has_subscript_with_var(node, iter_var)

    def _has_subscript_with_var(self, node, iter_var):
        for child in ast.walk(node):
            if not isinstance(child, ast.Subscript):
                continue
            if isinstance(child.value, ast.Name) and child.value.id == iter_var:
                return True
            if isinstance(child.slice, ast.Name) and child.slice.id == iter_var:
                return True
        return False


def main():
    parser = argparse.ArgumentParser(description="AscendC 实现退化检测")
    parser.add_argument("file_path", help="待检测的 Python 文件路径")
    parser.add_argument("--json", action="store_true", help="输出 JSON 格式")
    args = parser.parse_args()

    try:
        with open(args.file_path, "r", encoding="utf-8") as f:
            source = f.read()
        tree = ast.parse(source)
    except Exception as e:
        logger.error("解析文件失败: %s", e)
        sys.exit(1)

    analyzer = AscendCImplAnalyzer()
    analyzer.visit(tree)

    dtype, reason = analyzer.get_result()

    result = {
        "file": args.file_path,
        "passed": dtype is None,
        "degradation_type": dtype,
        "reason": reason,
        "issues": analyzer.issues,
    }

    if args.json:
        logger.info(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        if dtype:
            logger.error("[退化检测失败] %s: %s", dtype, reason)
            for issue in analyzer.issues:
                logger.warning("  - %s", issue)
        else:
            logger.info("[退化检测通过] 未检测到 PyTorch 退化")

    sys.exit(0 if dtype is None else 1)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    main()
