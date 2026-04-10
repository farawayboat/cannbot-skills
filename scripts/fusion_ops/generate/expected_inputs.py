"""Per-stage expected input registry for input trace gap analysis.

Pure data module — no I/O.  Each stage declares which knowledge files
the AI agent is expected to read.  At analysis time the list is filtered
by *target_soc* so platform-specific entries only count when relevant.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class ExpectedInput:
    """A knowledge file the agent is expected to read during a stage.

    Attributes:
        name:          Human-readable label (used in gap reports).
        path_fragment: Substring that must appear in at least one traced
                       path for the input to be considered "covered".
        required:      If True, missing this input is a gap; otherwise
                       it is an advisory.
        condition:     Platform guard — ``None`` means always expected;
                       ``"ascend950"`` / ``"ascend910b"`` means only
                       expected when *target_soc* matches.
    """
    name: str
    path_fragment: str
    required: bool = True
    condition: str | None = None


# ------------------------------------------------------------------
# Registry — keys match stage names in pipeline.py / StepResult.stage
# ------------------------------------------------------------------

EXPECTED_INPUTS: dict[str, list[ExpectedInput]] = {
    "spec": [
        ExpectedInput("spec guidelines", "spec-guidelines.md"),
        ExpectedInput("hardware_spec", "hardware_spec.md"),
    ],
    "design": [
        ExpectedInput("workflow (design appendix)", "kernel_direct_invoke.md"),
        ExpectedInput("programming guide", "ascendc_programming_guide.md"),
        ExpectedInput("tiling strategies", "tiling_strategies.md"),
        ExpectedInput("hardware_spec", "hardware_spec.md"),
        ExpectedInput("op structure guide", "op_structure_guide.md"),
        ExpectedInput("spec.json", "spec.json"),
    ],
    "implement": [
        ExpectedInput("implementer prompt", "implementer/main.md"),
        ExpectedInput("host API reference", "api_reference_host.md"),
        ExpectedInput("coding conventions", "coding_conventions.md"),
        ExpectedInput("common pitfalls", "common_pitfalls.md", required=False),
        ExpectedInput("spec.json", "spec.json"),
        ExpectedInput("design.md", "design.md"),
        ExpectedInput("API whitelist", "api_whitelist.md"),
        ExpectedInput("op structure guide", "op_structure_guide.md", required=False),
        # ascend950-only
        ExpectedInput("implementer 950 prompt", "implementer/950.md",
                      condition="ascend950"),
        ExpectedInput("regbase API reference", "api_reference_regbase.md",
                      condition="ascend950"),
        ExpectedInput("DAG API reference", "api_reference_dag.md",
                      required=False, condition="ascend950"),
            ExpectedInput("regbase pitfalls (API)", "pitfalls_api.md", required=False, condition="ascend950"),
        ExpectedInput("regbase pitfalls (structure)", "pitfalls_structure.md", required=False, condition="ascend950"),
],
    "compile_fix": [
        ExpectedInput("compile_debugger prompt", "compile_debugger.md"),
        ExpectedInput("common pitfalls", "common_pitfalls.md"),
        ExpectedInput("API whitelist", "api_whitelist.md"),
        ExpectedInput("spec.json", "spec.json"),
        ExpectedInput("design.md", "design.md"),
        # ascend950-only
        ExpectedInput("implementer 950 prompt", "implementer/950.md",
                      condition="ascend950"),
        ExpectedInput("regbase API reference", "api_reference_regbase.md",
                      condition="ascend950"),
            ExpectedInput("regbase pitfalls (API)", "pitfalls_api.md", required=False, condition="ascend950"),
],
}
