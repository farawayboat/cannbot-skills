from platforms.ascendc_operator_platform.app.failures import FailureCode


def classify_compile_result(result: dict[str, object]) -> FailureCode:
    compile_section = result.get("compile", {}) if isinstance(result, dict) else {}
    errors = compile_section.get("errors", []) if isinstance(compile_section, dict) else []
    messages = " ".join(
        str(item.get("message", "")) for item in errors if isinstance(item, dict)
    )
    lowered_messages = messages.lower()
    if "no member named" in lowered_messages or "undeclared" in lowered_messages:
        return FailureCode.API_ILLEGAL
    if "tiling" in lowered_messages:
        return FailureCode.TILING_INVALID
    return FailureCode.BUILD_LINK_ERROR


def classify_precision_result(result: dict[str, object]) -> FailureCode:
    failure_type = str(result.get("failure_type", ""))
    failure_reason = str(result.get("failure_reason", ""))
    haystack = f"{failure_type} {failure_reason}".lower()
    if "cast" in haystack or "csv_format" in haystack:
        return FailureCode.PRECISION_CAST_ERROR
    return FailureCode.PRECISION_ACCUMULATION_ERROR
