from platforms.ascendc_operator_platform.app.models.operator_spec import OperatorSpec


def retrieve_reference_bindings(operator_spec: OperatorSpec) -> list[dict[str, object]]:
    return [
        {
            "kind": "pattern",
            "name": operator_spec.op_family,
            "source": "built-in-bootstrap",
        }
    ]
