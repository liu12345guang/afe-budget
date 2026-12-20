import math

import pytest

from afe_budget import ChainSpec, analyze


def warning_codes(result) -> set[str]:
    return {warning.code for warning in result.warnings}


def test_nominal_and_worst_case_outputs(rtd_spec: ChainSpec) -> None:
    result = analyze(rtd_spec)

    assert result.name == "RTD front-end example"
    assert result.input_span_v == pytest.approx(0.042)
    assert result.nominal_output_min_v == pytest.approx(0.32)
    assert result.nominal_output_max_v == pytest.approx(2.0)
    assert result.nominal_output_span_v == pytest.approx(1.68)
    assert result.worst_case_output_min_v == pytest.approx(0.008 * 39.6)
    assert result.worst_case_output_max_v == pytest.approx(0.05 * 40.4)
    assert result.worst_case_output_span_v == pytest.approx(0.05 * 40.4 - 0.008 * 39.6)
    assert result.adc_utilization == pytest.approx(1.68 / 2.5)
    assert result.worst_case_adc_utilization == pytest.approx((0.05 * 40.4 - 0.008 * 39.6) / 2.5)
    assert result.amplifier_clipped is False
    assert result.adc_clipped is False
    assert result.amplifier_headroom_low_v == pytest.approx(0.008 * 39.6 - 0.1)
    assert result.amplifier_headroom_high_v == pytest.approx(3.2 - 0.05 * 40.4)
    assert result.adc_headroom_low_v == pytest.approx(0.008 * 39.6)
    assert result.adc_headroom_high_v == pytest.approx(2.5 - 0.05 * 40.4)


def test_gain_window_and_base_warnings(rtd_spec: ChainSpec) -> None:
    result = analyze(rtd_spec)

    assert result.gain_window.feasible is True
    assert result.gain_window.min_v_per_v == pytest.approx(0.1 / 0.008)
    assert result.gain_window.max_v_per_v == pytest.approx(2.5 / 0.05)
    assert warning_codes(result) == {"NOISE_LIMITED_RESOLUTION"}
    assert result.assumptions


def test_noise_budget_terms(rtd_spec: ChainSpec) -> None:
    result = analyze(rtd_spec)
    enbw = math.pi / 2.0 * 1000.0
    components = {component.name: component for component in result.noise.components}

    assert result.noise.limiting_bandwidth_hz == pytest.approx(1000.0)
    assert result.noise.equivalent_noise_bandwidth_hz == pytest.approx(enbw)
    assert result.noise.adc_lsb_v == pytest.approx(2.5 / (2**16))
    assert components["sensor"].input_referred_rms_v == pytest.approx(5e-8 * math.sqrt(enbw))
    assert components["amplifier"].input_referred_rms_v == pytest.approx(2e-8 * math.sqrt(enbw))
    assert components["source_resistance"].input_referred_rms_v == pytest.approx(
        math.sqrt(4.0 * 1.380649e-23 * 300.0 * 1000.0 * enbw)
    )
    assert components["adc_quantization"].input_referred_rms_v == pytest.approx(
        (2.5 / (2**16) / math.sqrt(12.0)) / 40.0
    )
    assert sum(component.share_of_noise_power for component in components.values()) == (
        pytest.approx(1.0)
    )
    assert result.noise.total_output_referred_rms_v == pytest.approx(
        result.noise.total_input_referred_rms_v * 40.0
    )
    assert result.noise.noise_limited_bits == pytest.approx(
        math.log2(2.5 / (result.noise.total_output_referred_rms_v * math.sqrt(12.0)))
    )
    assert result.noise.full_scale_sine_snr_db == pytest.approx(
        20.0 * math.log10((2.5 / (2.0 * math.sqrt(2.0))) / result.noise.total_output_referred_rms_v)
    )


def test_amplifier_bandwidth_limits_noise_bandwidth(rtd_spec: ChainSpec) -> None:
    spec = rtd_spec.model_copy(deep=True)
    spec.amplifier.bandwidth_hz = 500.0
    result = analyze(spec)

    assert result.noise.limiting_bandwidth_hz == pytest.approx(500.0)
    assert result.noise.equivalent_noise_bandwidth_hz == pytest.approx(math.pi / 2.0 * 500.0)


def test_adc_clipping_warning(rtd_spec: ChainSpec) -> None:
    spec = rtd_spec.model_copy(deep=True)
    spec.amplifier.gain_v_per_v = 60.0
    result = analyze(spec)

    assert result.adc_clipped is True
    assert result.amplifier_clipped is False
    assert "ADC_CLIPPING" in warning_codes(result)


def test_amplifier_clipping_warning(rtd_spec: ChainSpec) -> None:
    spec = rtd_spec.model_copy(deep=True)
    spec.amplifier.output_max_v = 1.9
    result = analyze(spec)

    assert result.amplifier_clipped is True
    assert result.adc_clipped is False
    assert "AMP_CLIPPING" in warning_codes(result)


def test_low_adc_utilization_warning(rtd_spec: ChainSpec) -> None:
    spec = rtd_spec.model_copy(deep=True)
    spec.sensor.min_v = 0.0
    spec.sensor.max_v = 0.05
    spec.amplifier.gain_v_per_v = 10.0
    spec.amplifier.output_min_v = 0.0
    spec.amplifier.output_max_v = 3.3
    result = analyze(spec)

    assert result.adc_utilization == pytest.approx(0.5 / 2.5)
    assert "LOW_ADC_UTILIZATION" in warning_codes(result)


def test_bandwidth_and_nyquist_warnings(rtd_spec: ChainSpec) -> None:
    spec = rtd_spec.model_copy(deep=True)
    spec.filter.cutoff_hz = 60.0
    spec.amplifier.bandwidth_hz = 50.0
    spec.adc.sampling_rate_hz = 100.0
    result = analyze(spec)

    assert {
        "FILTER_BELOW_SIGNAL_BANDWIDTH",
        "AMPLIFIER_BELOW_SIGNAL_BANDWIDTH",
        "SAMPLING_BELOW_NYQUIST",
        "FILTER_CUTOFF_ABOVE_NYQUIST",
    } <= warning_codes(result)


def test_no_feasible_gain_warning(rtd_spec: ChainSpec) -> None:
    spec = rtd_spec.model_copy(deep=True)
    spec.sensor.min_v = 0.0
    spec.sensor.max_v = 1.0
    spec.amplifier.output_min_v = 0.1
    spec.amplifier.output_max_v = 0.5
    spec.adc.input_min_v = 0.0
    spec.adc.input_max_v = 0.5
    result = analyze(spec)

    assert result.gain_window.feasible is False
    assert "NO_FEASIBLE_GAIN" in warning_codes(result)


def test_quantization_only_resolution(rtd_spec: ChainSpec) -> None:
    spec = rtd_spec.model_copy(deep=True)
    spec.sensor.min_v = 0.0
    spec.sensor.max_v = 3.3
    spec.sensor.source_resistance_ohm = 0.0
    spec.sensor.noise_density_v_per_sqrt_hz = 0.0
    spec.amplifier.gain_v_per_v = 1.0
    spec.amplifier.gain_error_percent = 0.0
    spec.amplifier.noise_density_v_per_sqrt_hz = 0.0
    spec.amplifier.output_min_v = 0.0
    spec.amplifier.output_max_v = 3.3
    spec.adc.bits = 12
    spec.adc.input_min_v = 0.0
    spec.adc.input_max_v = 3.3
    result = analyze(spec)

    lsb = 3.3 / (2**12)
    assert result.noise.total_output_referred_rms_v == pytest.approx(lsb / math.sqrt(12.0))
    assert result.noise.noise_limited_bits == pytest.approx(12.0)
    assert result.noise.full_scale_sine_snr_db == pytest.approx(6.02 * 12 + 1.76, abs=0.1)
    assert "NOISE_LIMITED_RESOLUTION" not in warning_codes(result)
