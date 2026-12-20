import pytest
from pydantic import ValidationError

from afe_budget import ChainSpec


def test_unknown_field_rejected(rtd_spec: ChainSpec) -> None:
    data = rtd_spec.model_dump()
    data["sensor"]["unexpected"] = 1
    with pytest.raises(ValidationError):
        ChainSpec.model_validate(data)


def test_sensor_span_must_be_positive(rtd_spec: ChainSpec) -> None:
    data = rtd_spec.model_dump()
    data["sensor"]["max_v"] = data["sensor"]["min_v"]
    with pytest.raises(ValidationError, match="sensor.max_v must be greater"):
        ChainSpec.model_validate(data)


def test_amplifier_gain_must_be_positive(rtd_spec: ChainSpec) -> None:
    data = rtd_spec.model_dump()
    data["amplifier"]["gain_v_per_v"] = 0.0
    with pytest.raises(ValidationError):
        ChainSpec.model_validate(data)


def test_amplifier_gain_error_is_bounded(rtd_spec: ChainSpec) -> None:
    data = rtd_spec.model_dump()
    data["amplifier"]["gain_error_percent"] = 100.0
    with pytest.raises(ValidationError):
        ChainSpec.model_validate(data)


def test_amplifier_output_span_must_be_positive(rtd_spec: ChainSpec) -> None:
    data = rtd_spec.model_dump()
    data["amplifier"]["output_max_v"] = data["amplifier"]["output_min_v"]
    with pytest.raises(ValidationError, match="amplifier.output_max_v must be greater"):
        ChainSpec.model_validate(data)


def test_adc_bits_are_bounded(rtd_spec: ChainSpec) -> None:
    data = rtd_spec.model_dump()
    data["adc"]["bits"] = 0
    with pytest.raises(ValidationError):
        ChainSpec.model_validate(data)


def test_adc_input_span_must_be_positive(rtd_spec: ChainSpec) -> None:
    data = rtd_spec.model_dump()
    data["adc"]["input_max_v"] = data["adc"]["input_min_v"]
    with pytest.raises(ValidationError, match="adc.input_max_v must be greater"):
        ChainSpec.model_validate(data)


def test_non_finite_input_is_rejected(rtd_spec: ChainSpec) -> None:
    data = rtd_spec.model_dump()
    data["filter"]["cutoff_hz"] = float("nan")
    with pytest.raises(ValidationError):
        ChainSpec.model_validate(data)
