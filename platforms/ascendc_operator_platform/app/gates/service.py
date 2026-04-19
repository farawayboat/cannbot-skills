from platforms.ascendc_operator_platform.app.failures import FailureCode
from platforms.ascendc_operator_platform.app.gates.models import GateResult
from platforms.ascendc_operator_platform.app.models.job_state import OperatorJobState


class GateService:
    def evaluate(self, gate_name: str, state: OperatorJobState) -> GateResult:
        if gate_name == "post_spec":
            if state.operator_spec is None:
                return GateResult(
                    gate_name=gate_name,
                    passed=False,
                    failures=[FailureCode.SPEC_MISSING_CONSTRAINT],
                )
            return GateResult(gate_name=gate_name, passed=True)

        if gate_name == "post_design":
            if state.design_ir is None:
                return GateResult(
                    gate_name=gate_name,
                    passed=False,
                    failures=[FailureCode.DESIGN_PLATFORM_MISMATCH],
                )
            return GateResult(gate_name=gate_name, passed=True)

        if gate_name == "post_compile":
            compile_evidence = state.evidence.get("compile", {})
            passed = compile_evidence.get("status") == "passed"
            return GateResult(
                gate_name=gate_name,
                passed=passed,
                failures=[] if passed else [FailureCode.BUILD_LINK_ERROR],
                details=compile_evidence,
            )

        if gate_name == "precision":
            precision_evidence = state.evidence.get("precision", {})
            passed = precision_evidence.get("status") == "passed"
            return GateResult(
                gate_name=gate_name,
                passed=passed,
                failures=[] if passed else [FailureCode.PRECISION_ACCUMULATION_ERROR],
                details=precision_evidence,
            )

        raise ValueError(f"unsupported gate: {gate_name}")
