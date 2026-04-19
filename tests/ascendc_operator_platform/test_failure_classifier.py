from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from platforms.ascendc_operator_platform.app.failures import FailureCode
from platforms.ascendc_operator_platform.app.services.failure_classifier import (
    classify_compile_result,
    classify_precision_result,
)


def test_classify_compile_result_prefers_api_illegal():
    result = {
        "compile": {
            "compile_status": "failed",
            "errors": [{"message": "no member named 'FooApi' in namespace"}],
        }
    }

    assert classify_compile_result(result) == FailureCode.API_ILLEGAL


def test_classify_compile_result_falls_back_to_build_link_error():
    result = {"compile": {"compile_status": "failed", "errors": []}}

    assert classify_compile_result(result) == FailureCode.BUILD_LINK_ERROR


def test_classify_compile_result_prefers_api_illegal_over_tiling():
    result = {
        "compile": {
            "compile_status": "failed",
            "errors": [
                {
                    "message": "no member named 'FooApi' in namespace during tiling",
                }
            ],
        }
    }

    assert classify_compile_result(result) == FailureCode.API_ILLEGAL


def test_classify_precision_result_maps_cast_failures():
    result = {
        "success": False,
        "failure_type": "csv_format",
        "failure_reason": "cast path mismatch",
    }

    assert classify_precision_result(result) == FailureCode.PRECISION_CAST_ERROR


def test_classify_precision_result_falls_back_to_accumulation_error():
    result = {"success": False, "failure_type": "unknown", "failure_reason": "other"}

    assert classify_precision_result(result) == FailureCode.PRECISION_ACCUMULATION_ERROR
