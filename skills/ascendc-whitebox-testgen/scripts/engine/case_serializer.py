"""Serialize CandidateCase to legacy 24-field test case format."""

from engine.constraint_ir import CandidateCase, InputDef, OutputDef


class CaseSerializer:
    """Serialize CandidateCase to legacy 24-field test case format."""

    REQUIRED_FIELDS = [
        'testcase_name', 'network_name', 'op_name', 'stc_op_name',
        'dyn_inputs', 'stc_inputs', 'dyn_outputs', 'stc_outputs',
        'dyn_input_dtypes', 'stc_input_dtypes', 'output_dtypes',
        'dyn_input_formats', 'stc_input_formats', 'output_formats',
        'other_compilation_params', 'other_runtime_params',
        'const_input_indexes', 'output_inplace_indexes',
        'dyn_input_as_list_distribution', 'stc_input_as_list_distribution',
        'precision_tolerances', 'input_data_ranges', 'remark', 'reason',
    ]

    def __init__(self, inputs_meta: list[InputDef], outputs_meta: list[OutputDef],
                 op_name: str = ""):
        self.inputs_meta = inputs_meta
        self.outputs_meta = outputs_meta
        self.op_name = op_name

    def serialize(self, case: CandidateCase) -> dict:
        """Convert CandidateCase to legacy 24-field dict."""
        stc_inputs = []
        dyn_inputs = []
        stc_input_dtypes = []
        dyn_input_dtypes = []
        stc_input_formats = []
        dyn_input_formats = []

        for inp in self.inputs_meta:
            name = inp.name
            present = case.input_presence.get(name, inp.param_type == "REQUIRED")

            if present:
                shape = case.input_shapes.get(name, [1])
                dtype = case.input_dtypes.get(name, inp.dtypes[0] if inp.dtypes else "float32")
            else:
                shape = [0]  # disabled optional
                dtype = inp.dtypes[0] if inp.dtypes else "float32"

            fmt = inp.formats[0] if inp.formats else "ND"
            stc_inputs.append(shape)
            dyn_inputs.append([-1] * len(shape) if present else [0])
            stc_input_dtypes.append(dtype)
            dyn_input_dtypes.append(dtype)
            stc_input_formats.append(fmt)
            dyn_input_formats.append(fmt)

        # Build outputs
        stc_outputs = []
        dyn_outputs = []
        output_dtypes = []
        output_formats = []

        for out in self.outputs_meta:
            shape = case.output_shapes.get(out.name, [1])
            dtype = case.output_dtypes.get(out.name, out.dtypes[0] if out.dtypes else "float32")
            fmt = out.formats[0] if out.formats else "ND"
            stc_outputs.append(shape)
            dyn_outputs.append([-1] * len(shape))
            output_dtypes.append(dtype)
            output_formats.append(fmt)

        # Build attrs
        compilation_params = {}
        runtime_params = {}
        for attr_name, attr_val in case.attrs.items():
            compilation_params[attr_name] = attr_val

        # Build remark and reason
        remark = f"code_path={case.code_path_id}"
        if case.claimed_tiling_key is not None:
            remark += f", key={case.claimed_tiling_key}"

        reason = case.generation_reason
        if case.coverage_intent.thresholds:
            reason += f" [{', '.join(case.coverage_intent.thresholds)}]"

        # Data ranges
        data_ranges = []
        if case.data_range_label:
            data_ranges.append(case.data_range_label)

        return {
            'testcase_name': case.case_id,
            'network_name': '',
            'op_name': self.op_name,
            'stc_op_name': self.op_name,
            'dyn_inputs': dyn_inputs,
            'stc_inputs': stc_inputs,
            'dyn_outputs': dyn_outputs,
            'stc_outputs': stc_outputs,
            'dyn_input_dtypes': dyn_input_dtypes,
            'stc_input_dtypes': stc_input_dtypes,
            'output_dtypes': output_dtypes,
            'dyn_input_formats': dyn_input_formats,
            'stc_input_formats': stc_input_formats,
            'output_formats': output_formats,
            'other_compilation_params': compilation_params,
            'other_runtime_params': runtime_params,
            'const_input_indexes': [],
            'output_inplace_indexes': [],
            'dyn_input_as_list_distribution': [],
            'stc_input_as_list_distribution': [],
            'precision_tolerances': {},
            'input_data_ranges': data_ranges,
            'remark': remark,
            'reason': reason,
        }

    def serialize_all(self, cases: list[CandidateCase]) -> list[dict]:
        return [self.serialize(c) for c in cases]
