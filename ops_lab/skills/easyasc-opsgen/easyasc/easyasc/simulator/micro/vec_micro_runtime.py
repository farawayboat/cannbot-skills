from .runtime import (
    RuntimeArgResolveMixin,
    RuntimeCallMicroMixin,
    RuntimeDataOpsMixin,
    RuntimeDispatchMixin,
    RuntimeMaskOpsMixin,
    RuntimeMaskRegMixin,
    RuntimeMathBitsMixin,
    RuntimeStateMixin,
    RuntimeVectorOpsMixin,
)


class VecMicroRuntime(
    RuntimeDispatchMixin,
    RuntimeCallMicroMixin,
    RuntimeMaskOpsMixin,
    RuntimeVectorOpsMixin,
    RuntimeDataOpsMixin,
    RuntimeArgResolveMixin,
    RuntimeMathBitsMixin,
    RuntimeMaskRegMixin,
    RuntimeStateMixin,
):
    pass
