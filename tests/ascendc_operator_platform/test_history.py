from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from platforms.ascendc_operator_platform.app.store.metadata import MetadataStore


def test_metadata_store_records_history_entries(tmp_path: Path):
    store = MetadataStore(tmp_path / "meta")
    store.append_history(
        "job-001",
        {
            "checkpoint_id": "cp-001",
            "event": "paused",
            "interrupt_type": "ambiguity_review",
            "status": "PAUSED",
        },
    )

    history = store.load_history("job-001")

    assert history == [
        {
            "checkpoint_id": "cp-001",
            "event": "paused",
            "interrupt_type": "ambiguity_review",
            "status": "PAUSED",
        }
    ]
