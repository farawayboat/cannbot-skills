from uuid import uuid4

from platforms.ascendc_operator_platform.app.models.job_state import (
    JobStatus,
    OperatorJobState,
)
from platforms.ascendc_operator_platform.app.models.request_spec import RequestSpec
from platforms.ascendc_operator_platform.app.store.metadata import MetadataStore
from platforms.ascendc_operator_platform.app.workflows.generation import (
    build_generation_graph,
)
from platforms.ascendc_operator_platform.app.workflows.repair import (
    build_repair_graph,
)


class JobOrchestrator:
    def __init__(self, metadata_store: MetadataStore, generation_graph=None):
        self.metadata_store = metadata_store
        self.generation_graph = (
            build_generation_graph() if generation_graph is None else generation_graph
        )
        self.repair_graph = build_repair_graph()

    def create_job(self, request: RequestSpec, session_id: str) -> OperatorJobState:
        state = OperatorJobState(
            job_id=str(uuid4()),
            session_id=session_id,
            status=JobStatus.INTAKE,
            request=request,
        )
        state = self.generation_graph.invoke({"state": state})["state"]
        self.metadata_store.save_state(state)
        return state

    def get_job(self, job_id: str) -> OperatorJobState:
        return self.metadata_store.load_state(job_id)

    def repair_job(self, job_id: str) -> OperatorJobState:
        state = self.get_job(job_id)
        state = self.repair_graph.invoke({"state": state})["state"]
        self.metadata_store.save_state(state)
        return state
