from typing import Protocol, TypedDict

from langgraph.graph import END, StateGraph
from langgraph.types import interrupt

from platforms.ascendc_operator_platform.app.models.job_state import OperatorJobState
from platforms.ascendc_operator_platform.app.models.tuning import (
    BenchmarkSummary,
    TuningCandidate,
    TuningResult,
)
from platforms.ascendc_operator_platform.app.runners.base import (
    BenchmarkRunner,
    CompileRunner,
    PrecisionRunner,
)
from platforms.ascendc_operator_platform.app.services.interrupts import (
    build_performance_candidate_review_interrupt,
)
from platforms.ascendc_operator_platform.app.services.tuning_deriver import (
    TUNING_PROFILES,
    derive_tuning_candidates,
)
from platforms.ascendc_operator_platform.app.store.artifacts import ArtifactStore
from platforms.ascendc_operator_platform.app.store.metadata import MetadataStore


class ProjectRenderer(Protocol):
    def render(self, state: OperatorJobState) -> OperatorJobState: ...


class TuningGraphState(TypedDict, total=False):
    state: OperatorJobState
    candidates: dict[str, TuningCandidate]
    tuning_result: TuningResult
    selected_candidate_id: str | None


def _apply_design_patch(
    state: OperatorJobState, candidate: TuningCandidate
) -> OperatorJobState:
    return state.model_copy(
        update={
            "design_ir": state.design_ir.model_copy(
                update={
                    "tiling_strategy": {
                        **state.design_ir.tiling_strategy,
                        **candidate.design_patch,
                    }
                }
            )
        }
    )


def _apply_codegen_patch(
    state: OperatorJobState, candidate: TuningCandidate
) -> OperatorJobState:
    return state.model_copy(
        update={
            "codegen_plan": state.codegen_plan.model_copy(
                update={
                    "symbol_plan": {
                        **state.codegen_plan.symbol_plan,
                        **candidate.codegen_patch,
                    }
                }
            )
        }
    )


def build_tuning_graph(
    *,
    renderer: ProjectRenderer,
    compile_runner: CompileRunner,
    precision_runner: PrecisionRunner,
    benchmark_runner: BenchmarkRunner,
    metadata_store: MetadataStore,
    artifact_store: ArtifactStore,
    checkpointer=None,
):
    graph = StateGraph(TuningGraphState)
    hitl_enabled = checkpointer is not None

    def validate_baseline(payload: TuningGraphState) -> dict:
        state = payload["state"]
        if not (
            state.quality.compile_passed
            and state.quality.precision_passed
            and state.workspace_dir
            and state.rendered_files
            and state.operator_spec is not None
            and state.design_ir is not None
            and state.codegen_plan is not None
            and state.compile_report is not None
            and state.precision_report is not None
        ):
            raise ValueError(
                "Tuning requires an accepted baseline with passed compile+precision and renderable workspace/artifacts."
            )
        return {"state": state.model_copy(update={"tuning_status": "RUNNING"})}

    def derive_candidates_node(payload: TuningGraphState) -> dict:
        state = payload["state"]
        candidates = {
            candidate.profile: candidate for candidate in derive_tuning_candidates(state)
        }
        return {
            "state": state.model_copy(
                update={
                    "tuning_candidates": [
                        candidates[profile].candidate_id for profile in TUNING_PROFILES
                    ],
                    "best_candidate_id": None,
                    "selected_candidate_id": None,
                    "tuning_status": "RUNNING",
                }
            ),
            "candidates": candidates,
        }

    def evaluate_candidate(profile: str):
        def _node(payload: TuningGraphState) -> dict:
            state = payload["state"]
            candidate = payload["candidates"][profile]

            candidate_state = _apply_codegen_patch(
                _apply_design_patch(state, candidate),
                candidate,
            ).model_copy(
                update={
                    "workspace_dir": candidate.workspace_dir,
                    "rendered_files": [],
                }
            )
            rendered_state = renderer.render(candidate_state)

            compile_result = compile_runner.run(rendered_state)
            compile_passed = compile_result.status == "passed"
            candidate = candidate.model_copy(
                update={
                    "compile_passed": compile_passed,
                    "status": "COMPILE_FAILED" if not compile_passed else "COMPILED",
                }
            )
            if not compile_passed:
                metadata_store.save_tuning_candidate(candidate)
                return {
                    "candidates": {
                        **payload["candidates"],
                        profile: candidate,
                    }
                }

            precision_state = rendered_state.model_copy(
                update={
                    "compile_report": compile_result.details,
                    "quality": rendered_state.quality.model_copy(
                        update={"compile_passed": True}
                    ),
                }
            )
            precision_result = precision_runner.run(precision_state)
            precision_passed = precision_result.status == "passed"
            candidate = candidate.model_copy(
                update={
                    "precision_passed": precision_passed,
                    "status": (
                        "PRECISION_FAILED" if not precision_passed else "PRECISION_PASSED"
                    ),
                }
            )
            if not precision_passed:
                metadata_store.save_tuning_candidate(candidate)
                return {
                    "candidates": {
                        **payload["candidates"],
                        profile: candidate,
                    }
                }

            benchmark_state = precision_state.model_copy(
                update={
                    "precision_report": precision_result.details,
                    "quality": precision_state.quality.model_copy(
                        update={"precision_passed": True}
                    ),
                }
            )
            benchmark_result = benchmark_runner.run(
                benchmark_state,
                candidate_id=candidate.candidate_id,
                profile=profile,
            )
            summary = BenchmarkSummary.model_validate(
                benchmark_result.details["benchmark_summary"]
            )
            candidate = candidate.model_copy(
                update={
                    "benchmark_summary": summary,
                    "status": (
                        "BENCHMARKED"
                        if benchmark_result.status == "passed"
                        else "BENCHMARK_FAILED"
                    ),
                }
            )
            artifact_store.write_candidate_json(
                state.job_id,
                candidate.candidate_id,
                "benchmarks/benchmark_summary.json",
                summary.model_dump(mode="json"),
            )
            artifact_store.write_candidate_json(
                state.job_id,
                candidate.candidate_id,
                "benchmarks/artifact_manifest.json",
                {
                    "candidate_id": candidate.candidate_id,
                    "profile": profile,
                    "status": benchmark_result.status,
                    "artifacts": benchmark_result.artifacts,
                },
            )
            metadata_store.save_tuning_candidate(candidate)
            return {
                "candidates": {
                    **payload["candidates"],
                    profile: candidate,
                }
            }

        return _node

    def rank_candidates(payload: TuningGraphState) -> dict:
        state = payload["state"]
        candidates = payload["candidates"]
        surviving_candidates = [
            candidates[profile]
            for profile in TUNING_PROFILES
            if candidates[profile].compile_passed
            and candidates[profile].precision_passed
            and candidates[profile].benchmark_summary is not None
            and candidates[profile].benchmark_summary.benchmark_passed
        ]
        ranked_candidates = sorted(
            surviving_candidates,
            key=lambda candidate: candidate.benchmark_summary.latency_ms_median,
        )

        updated_candidates = dict(candidates)
        for index, candidate in enumerate(ranked_candidates, start=1):
            ranked_candidate = candidate.model_copy(update={"rank": index})
            updated_candidates[ranked_candidate.profile] = ranked_candidate
            metadata_store.save_tuning_candidate(ranked_candidate)

        best_candidate_id = ranked_candidates[0].candidate_id if ranked_candidates else None
        tuning_result = TuningResult(
            job_id=state.job_id,
            candidate_ids=[
                updated_candidates[profile].candidate_id for profile in TUNING_PROFILES
            ],
            ranked_candidates=[
                candidate.candidate_id for candidate in ranked_candidates
            ],
            best_candidate_id=best_candidate_id,
            selection_required=hitl_enabled and bool(ranked_candidates),
            selected_candidate_id=None if hitl_enabled else best_candidate_id,
        )
        metadata_store.save_tuning_result(tuning_result)

        tuning_status = (
            "PENDING_SELECTION"
            if tuning_result.selection_required
            else ("COMPLETED" if best_candidate_id is not None else "FAILED")
        )
        return {
            "state": state.model_copy(
                update={
                    "tuning_candidates": tuning_result.ranked_candidates,
                    "best_candidate_id": best_candidate_id,
                    "selected_candidate_id": tuning_result.selected_candidate_id,
                    "tuning_status": tuning_status,
                    "rendered_files": artifact_store.list_files(state.job_id),
                }
            ),
            "candidates": updated_candidates,
            "tuning_result": tuning_result,
        }

    def selection_review(payload: TuningGraphState) -> dict:
        tuning_result = payload["tuning_result"]
        if not hitl_enabled or not tuning_result.ranked_candidates:
            return {"selected_candidate_id": tuning_result.selected_candidate_id}

        ranked_candidates = [
            payload["candidates"][profile]
            for profile in TUNING_PROFILES
            if payload["candidates"][profile].candidate_id in tuning_result.ranked_candidates
        ]
        ranked_candidates.sort(key=lambda candidate: candidate.rank or 999)

        decision = interrupt(
            build_performance_candidate_review_interrupt(
                payload["state"], ranked_candidates
            ).model_dump(mode="json")
        )
        selected_candidate_id = decision.get("selected_option")
        if not selected_candidate_id:
            raise ValueError(
                "Performance candidate review requires a selected_option decision."
            )
        if selected_candidate_id not in tuning_result.ranked_candidates:
            raise ValueError(
                f"Unsupported tuning candidate selection: {selected_candidate_id}"
            )
        return {"selected_candidate_id": selected_candidate_id}

    def finalize_selection(payload: TuningGraphState) -> dict:
        state = payload["state"]
        tuning_result = payload["tuning_result"]
        selected_candidate_id = payload.get("selected_candidate_id")
        if tuning_result.selection_required:
            tuning_result = tuning_result.model_copy(
                update={"selected_candidate_id": selected_candidate_id}
            )
            metadata_store.save_tuning_result(tuning_result)
            state = state.model_copy(
                update={
                    "tuning_candidates": tuning_result.ranked_candidates,
                    "selected_candidate_id": selected_candidate_id,
                    "tuning_status": "SELECTED",
                    "rendered_files": artifact_store.list_files(state.job_id),
                }
            )
        else:
            state = state.model_copy(
                update={
                    "tuning_candidates": tuning_result.ranked_candidates,
                    "selected_candidate_id": tuning_result.selected_candidate_id,
                    "tuning_status": "COMPLETED"
                    if tuning_result.best_candidate_id is not None
                    else "FAILED",
                    "rendered_files": artifact_store.list_files(state.job_id),
                }
            )

        return {"state": state, "tuning_result": tuning_result}

    graph.add_node("validate_baseline", validate_baseline)
    graph.add_node("derive_candidates", derive_candidates_node)
    graph.add_node("evaluate_safe", evaluate_candidate("safe"))
    graph.add_node("evaluate_balanced", evaluate_candidate("balanced"))
    graph.add_node("evaluate_aggressive", evaluate_candidate("aggressive"))
    graph.add_node("rank_candidates", rank_candidates)
    graph.add_node("selection_review", selection_review)
    graph.add_node("finalize_selection", finalize_selection)

    graph.set_entry_point("validate_baseline")
    graph.add_edge("validate_baseline", "derive_candidates")
    graph.add_edge("derive_candidates", "evaluate_safe")
    graph.add_edge("evaluate_safe", "evaluate_balanced")
    graph.add_edge("evaluate_balanced", "evaluate_aggressive")
    graph.add_edge("evaluate_aggressive", "rank_candidates")
    graph.add_edge("rank_candidates", "selection_review")
    graph.add_edge("selection_review", "finalize_selection")
    graph.add_edge("finalize_selection", END)
    return graph.compile(checkpointer=checkpointer)
