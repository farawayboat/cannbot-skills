from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from platforms.ascendc_operator_platform.app.main import app


def test_main_exposes_the_platform_app():
    assert app.title == "AscendC Operator Platform"
