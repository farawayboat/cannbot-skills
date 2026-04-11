# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

from .common import Any, Dict, List, Number, Tensor, Tuple, Var, torch


class RuntimeCallMicroMixin:
    def _resolve_call_micro(
        self,
        name: Any,
        args: Any,
    ) -> Tuple[str, List[Any], Dict[str, torch.Tensor], Dict[str, Number]]:
        if not isinstance(name, str):
            raise TypeError(f"call_micro requires str name, got: {type(name)}")
        if not isinstance(args, (list, tuple)):
            raise TypeError(f"call_micro requires list/tuple args, got: {type(args)}")
        micro = self._micro_defs.get(name)
        if micro is None:
            raise ValueError(f"call_micro references unknown MicroModule: {name}")
        micro_inputs = getattr(micro, "input_list", None)
        micro_insts = getattr(micro, "instructions", None)
        if not isinstance(micro_inputs, list):
            raise TypeError(f"MicroModule {name} input_list must be list, got: {type(micro_inputs)}")
        if not isinstance(micro_insts, list):
            raise TypeError(f"MicroModule {name} instructions must be list, got: {type(micro_insts)}")
        if len(args) != len(micro_inputs):
            raise ValueError(
                f"call_micro argument mismatch: expected={len(micro_inputs)}, actual={len(args)}"
            )
        tensor_views: Dict[str, torch.Tensor] = {}
        var_values: Dict[str, Number] = {}
        for formal, actual in zip(micro_inputs, args):
            if isinstance(formal, Tensor):
                if not isinstance(actual, Tensor):
                    raise TypeError(
                        f"call_micro tensor argument mismatch for {formal.name}: got {type(actual)}"
                    )
                tensor_views[formal.name] = self.lookup_tensor_view(actual)
                continue
            if isinstance(formal, Var):
                var_values[formal.name] = self._vec._resolve_scalar(actual)
                continue
            raise TypeError(f"MicroModule argument type is unsupported in simulator: {type(formal)}")
        return name, list(micro_insts), tensor_views, var_values

    def build_call_micro_payload(self, inst: "Instruction") -> Dict[str, Any]:
        name = inst.kwargs.get("name")
        args = inst.kwargs.get("args")
        micro_name, _, tensor_views, var_values = self._resolve_call_micro(name, args)
        return {
            "name": micro_name,
            "tensor_views": tensor_views,
            "var_values": var_values,
        }

    def execute_call_micro_payload(self, payload: Dict[str, Any]) -> None:
        if not isinstance(payload, dict):
            raise TypeError(f"call_micro payload must be dict, got: {type(payload)}")
        name = payload.get("name")
        if not isinstance(name, str):
            raise TypeError(f"call_micro payload requires str name, got: {type(name)}")
        tensor_views = payload.get("tensor_views")
        var_values = payload.get("var_values")
        if not isinstance(tensor_views, dict):
            raise TypeError(
                f"call_micro payload requires tensor_views dict, got: {type(tensor_views)}"
            )
        if not isinstance(var_values, dict):
            raise TypeError(f"call_micro payload requires var_values dict, got: {type(var_values)}")
        micro = self._micro_defs.get(name)
        if micro is None:
            raise ValueError(f"call_micro references unknown MicroModule: {name}")
        micro_insts = getattr(micro, "instructions", None)
        if not isinstance(micro_insts, list):
            raise TypeError(f"MicroModule {name} instructions must be list, got: {type(micro_insts)}")
        context_tensor_views: Dict[str, torch.Tensor] = {}
        context_var_values: Dict[str, Number] = {}
        for key, value in tensor_views.items():
            if not isinstance(key, str):
                raise TypeError(f"call_micro tensor view key must be str, got: {type(key)}")
            if not isinstance(value, torch.Tensor):
                raise TypeError(
                    f"call_micro tensor view value must be torch.Tensor, got: {type(value)}"
                )
            context_tensor_views[key] = value
        for key, value in var_values.items():
            if not isinstance(key, str):
                raise TypeError(f"call_micro var value key must be str, got: {type(key)}")
            if not isinstance(value, (int, float, bool)):
                raise TypeError(
                    f"call_micro var value must be int/float/bool, got: {type(value)}"
                )
            context_var_values[key] = value

        self._micro_stack.append(
            {"tensor_views": context_tensor_views, "var_values": context_var_values}
        )
        try:
            self._vec._execute_block(micro_insts, 0, len(micro_insts))
        finally:
            self._micro_stack.pop()

    def execute_call_micro_instruction(self, inst: "SimInstruction") -> None:
        payload = inst.args.get("payload")
        if not isinstance(payload, dict):
            raise TypeError(f"call_micro sim instruction requires payload dict, got: {type(payload)}")
        self.execute_call_micro_payload(payload)
