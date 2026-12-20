"""First-pass signal-chain budget calculations."""

from __future__ import annotations

import math

from .models import BudgetResult, ChainSpec, GainWindow, NoiseBudget, NoiseComponent, WarningMessage

BOLTZMANN_J_PER_K = 1.380649e-23
LOW_ADC_UTILIZATION_FRACTION = 0.5
LOW_HEADROOM_FRACTION = 0.05
NOISE_LIMITED_BITS_MARGIN = 0.5


def _gain_window(spec: ChainSpec, limit_min: float, limit_max: float) -> GainWindow:
    """Return the positive-gain interval that fits the sensor span in [limit_min, limit_max]."""
    sensor_min = spec.sensor.min_v
    sensor_max = spec.sensor.max_v

    if limit_min > limit_max:
        return GainWindow(feasible=False, min_v_per_v=None, max_v_per_v=None)

    # If the sensor span includes 0 V, positive gain keeps that point at 0 V.
    if sensor_min <= 0.0 <= sensor_max and not (limit_min <= 0.0 <= limit_max):
        return GainWindow(feasible=False, min_v_per_v=None, max_v_per_v=None)

    lower = 0.0
    upper = math.inf

    if sensor_max > 0.0:
        upper = min(upper, limit_max / sensor_max)
    if sensor_min < 0.0:
        upper = min(upper, limit_min / sensor_min)
    if sensor_min > 0.0:
        lower = max(lower, limit_min / sensor_min)
    if sensor_max < 0.0:
        lower = max(lower, limit_max / sensor_max)

    if upper <= 0.0 or lower > upper:
        return GainWindow(feasible=False, min_v_per_v=None, max_v_per_v=None)

    return GainWindow(
        feasible=True,
        min_v_per_v=lower if lower > 0.0 else None,
        max_v_per_v=upper if math.isfinite(upper) else None,
    )


def analyze(spec: ChainSpec) -> BudgetResult:
    """Calculate headroom, noise, and first-pass design warnings for one chain."""
    sensor = spec.sensor
    amplifier = spec.amplifier
    filter_spec = spec.filter
    adc = spec.adc

    gain = amplifier.gain_v_per_v
    gain_low = gain * (1.0 - amplifier.gain_error_percent / 100.0)
    gain_high = gain * (1.0 + amplifier.gain_error_percent / 100.0)

    nominal_min = gain * sensor.min_v
    nominal_max = gain * sensor.max_v
    nominal_span = nominal_max - nominal_min

    worst_endpoints = [
        gain_low * sensor.min_v,
        gain_low * sensor.max_v,
        gain_high * sensor.min_v,
        gain_high * sensor.max_v,
    ]
    worst_min = min(worst_endpoints)
    worst_max = max(worst_endpoints)
    worst_span = worst_max - worst_min

    amplifier_span = amplifier.output_max_v - amplifier.output_min_v
    adc_span = adc.input_max_v - adc.input_min_v

    amplifier_clipped = worst_min < amplifier.output_min_v or worst_max > amplifier.output_max_v
    adc_clipped = worst_min < adc.input_min_v or worst_max > adc.input_max_v

    amplifier_headroom_low = worst_min - amplifier.output_min_v
    amplifier_headroom_high = amplifier.output_max_v - worst_max
    adc_headroom_low = worst_min - adc.input_min_v
    adc_headroom_high = adc.input_max_v - worst_max

    adc_utilization = nominal_span / adc_span
    worst_case_adc_utilization = worst_span / adc_span

    filter_cutoff = filter_spec.cutoff_hz
    effective_cutoff = filter_cutoff
    if amplifier.bandwidth_hz is not None:
        effective_cutoff = min(effective_cutoff, amplifier.bandwidth_hz)
    enbw = (math.pi / 2.0) * effective_cutoff

    sensor_noise = sensor.noise_density_v_per_sqrt_hz * math.sqrt(enbw)
    source_thermal_noise = math.sqrt(
        4.0 * BOLTZMANN_J_PER_K * spec.temperature_k * sensor.source_resistance_ohm * enbw
    )
    amplifier_noise = amplifier.noise_density_v_per_sqrt_hz * math.sqrt(enbw)
    adc_lsb = adc_span / (2**adc.bits)
    quant_noise_input = (adc_lsb / math.sqrt(12.0)) / gain

    input_noise = {
        "sensor": sensor_noise,
        "source_resistance": source_thermal_noise,
        "amplifier": amplifier_noise,
        "adc_quantization": quant_noise_input,
    }
    total_input_noise = math.sqrt(sum(value * value for value in input_noise.values()))
    total_output_noise = total_input_noise * gain

    components = [
        NoiseComponent(
            name=name,  # type: ignore[arg-type]
            input_referred_rms_v=value,
            output_referred_rms_v=value * gain,
            share_of_noise_power=(value * value) / (total_input_noise * total_input_noise),
        )
        for name, value in input_noise.items()
    ]

    noise_limited_bits = math.log2(adc_span / (total_output_noise * math.sqrt(12.0)))
    full_scale_sine_snr_db = 20.0 * math.log10(
        (adc_span / (2.0 * math.sqrt(2.0))) / total_output_noise
    )

    noise = NoiseBudget(
        components=components,
        total_input_referred_rms_v=total_input_noise,
        total_output_referred_rms_v=total_output_noise,
        limiting_bandwidth_hz=effective_cutoff,
        equivalent_noise_bandwidth_hz=enbw,
        adc_lsb_v=adc_lsb,
        noise_limited_bits=noise_limited_bits,
        full_scale_sine_snr_db=full_scale_sine_snr_db,
    )

    limit_min = max(amplifier.output_min_v, adc.input_min_v)
    limit_max = min(amplifier.output_max_v, adc.input_max_v)
    gain_window = _gain_window(spec, limit_min, limit_max)

    warnings: list[WarningMessage] = []

    if not gain_window.feasible:
        warnings.append(
            WarningMessage(
                code="NO_FEASIBLE_GAIN",
                message=(
                    "No positive gain can keep the sensor span inside both the amplifier "
                    "output swing and the ADC input range."
                ),
            )
        )
    if amplifier_clipped:
        warnings.append(
            WarningMessage(
                code="AMP_CLIPPING",
                message=(
                    f"Worst-case output ({worst_min:.4g} V to {worst_max:.4g} V) falls "
                    f"outside amplifier swing ({amplifier.output_min_v:.4g} V to "
                    f"{amplifier.output_max_v:.4g} V)."
                ),
            )
        )
    if adc_clipped:
        warnings.append(
            WarningMessage(
                code="ADC_CLIPPING",
                message=(
                    f"Worst-case output ({worst_min:.4g} V to {worst_max:.4g} V) falls "
                    f"outside ADC input range ({adc.input_min_v:.4g} V to "
                    f"{adc.input_max_v:.4g} V)."
                ),
            )
        )
    if adc_utilization < LOW_ADC_UTILIZATION_FRACTION:
        warnings.append(
            WarningMessage(
                code="LOW_ADC_UTILIZATION",
                message=(
                    f"Nominal output span uses {adc_utilization * 100.0:.1f}% of the ADC "
                    "input span; consider more gain or a narrower ADC range."
                ),
            )
        )
    if (
        not amplifier_clipped
        and min(amplifier_headroom_low, amplifier_headroom_high)
        < LOW_HEADROOM_FRACTION * amplifier_span
    ):
        warnings.append(
            WarningMessage(
                code="LOW_AMPLIFIER_HEADROOM",
                message=(
                    "Worst-case output leaves less than 5% of the amplifier output span "
                    "as headroom on at least one side."
                ),
            )
        )
    if (
        not adc_clipped
        and min(adc_headroom_low, adc_headroom_high) < LOW_HEADROOM_FRACTION * adc_span
    ):
        warnings.append(
            WarningMessage(
                code="LOW_ADC_HEADROOM",
                message=(
                    "Worst-case output leaves less than 5% of the ADC input span as "
                    "headroom on at least one side."
                ),
            )
        )
    if filter_spec.cutoff_hz < sensor.signal_bandwidth_hz:
        warnings.append(
            WarningMessage(
                code="FILTER_BELOW_SIGNAL_BANDWIDTH",
                message=(
                    f"Filter cutoff ({filter_spec.cutoff_hz:.4g} Hz) is below the signal "
                    f"bandwidth ({sensor.signal_bandwidth_hz:.4g} Hz)."
                ),
            )
        )
    if amplifier.bandwidth_hz is not None and amplifier.bandwidth_hz < sensor.signal_bandwidth_hz:
        warnings.append(
            WarningMessage(
                code="AMPLIFIER_BELOW_SIGNAL_BANDWIDTH",
                message=(
                    f"Amplifier bandwidth ({amplifier.bandwidth_hz:.4g} Hz) is below the "
                    f"signal bandwidth ({sensor.signal_bandwidth_hz:.4g} Hz)."
                ),
            )
        )
    if adc.sampling_rate_hz is not None:
        if adc.sampling_rate_hz < 2.0 * sensor.signal_bandwidth_hz:
            warnings.append(
                WarningMessage(
                    code="SAMPLING_BELOW_NYQUIST",
                    message=(
                        f"Sampling rate ({adc.sampling_rate_hz:.4g} Sa/s) is below twice the "
                        f"signal bandwidth ({sensor.signal_bandwidth_hz:.4g} Hz)."
                    ),
                )
            )
        if filter_spec.cutoff_hz > adc.sampling_rate_hz / 2.0:
            warnings.append(
                WarningMessage(
                    code="FILTER_CUTOFF_ABOVE_NYQUIST",
                    message=(
                        f"Filter cutoff ({filter_spec.cutoff_hz:.4g} Hz) is above the "
                        f"Nyquist frequency ({adc.sampling_rate_hz / 2.0:.4g} Hz); "
                        "aliasing attenuation is uncertain."
                    ),
                )
            )
    if noise_limited_bits < adc.bits - NOISE_LIMITED_BITS_MARGIN:
        warnings.append(
            WarningMessage(
                code="NOISE_LIMITED_RESOLUTION",
                message=(
                    f"Total output noise limits resolution to {noise_limited_bits:.2f} bits, "
                    f"more than {NOISE_LIMITED_BITS_MARGIN:g} bit below the {adc.bits}-bit ADC."
                ),
            )
        )

    assumptions = [
        "Noise sources are white and input-referred; each is integrated over "
        "ENBW = (pi / 2) * f_eff.",
        "f_eff is the smaller of the RC filter cutoff and the amplifier closed-loop "
        "bandwidth (if supplied); other poles and peaking are ignored.",
        f"Source-resistor thermal noise uses T = {spec.temperature_k:g} K; 1/f noise "
        "and excess resistor noise are ignored.",
        "ADC quantization noise is LSB / sqrt(12), referred to the ADC input and then "
        "divided by the nominal gain.",
        "Reference noise, INL/DNL, aperture jitter, ADC input loading, amplifier offset, "
        "drift, distortion, and slew-rate limits are not modeled.",
        f"Gain error is a worst-case +/-{amplifier.gain_error_percent:g}% applied to "
        "the nominal gain.",
        "The feasible gain window intersects the amplifier output swing and the ADC "
        "input range and does not include gain error.",
        "The sensor signal bandwidth is used only for bandwidth and Nyquist checks; it "
        "does not set the integrated noise bandwidth.",
        "Low-utilization (<50%), low-headroom (<5%), and noise-limited-resolution "
        "(>0.5 bit loss) warnings are heuristics, not sign-off criteria.",
    ]

    return BudgetResult(
        name=spec.name,
        input_span_v=sensor.max_v - sensor.min_v,
        nominal_output_min_v=nominal_min,
        nominal_output_max_v=nominal_max,
        nominal_output_span_v=nominal_span,
        worst_case_output_min_v=worst_min,
        worst_case_output_max_v=worst_max,
        worst_case_output_span_v=worst_span,
        adc_utilization=adc_utilization,
        worst_case_adc_utilization=worst_case_adc_utilization,
        amplifier_headroom_low_v=amplifier_headroom_low,
        amplifier_headroom_high_v=amplifier_headroom_high,
        adc_headroom_low_v=adc_headroom_low,
        adc_headroom_high_v=adc_headroom_high,
        gain_window=gain_window,
        amplifier_clipped=amplifier_clipped,
        adc_clipped=adc_clipped,
        noise=noise,
        warnings=warnings,
        assumptions=assumptions,
    )
