"""Markdown rendering for AFE Budget reports."""

from __future__ import annotations

from .models import BudgetResult, ChainSpec, GainWindow

_SI_PREFIXES = (
    (1e12, "T"),
    (1e9, "G"),
    (1e6, "M"),
    (1e3, "k"),
    (1.0, ""),
    (1e-3, "m"),
    (1e-6, "u"),
    (1e-9, "n"),
    (1e-12, "p"),
    (1e-15, "f"),
)


def _fmt_si(value: float, unit: str, digits: int = 3) -> str:
    if value == 0.0:
        return f"0 {unit}".strip()
    sign = "-" if value < 0.0 else ""
    magnitude = abs(value)
    for scale, prefix in _SI_PREFIXES:
        if magnitude >= scale or scale == _SI_PREFIXES[-1][0]:
            number = f"{magnitude / scale:.{digits}g}"
            return f"{sign}{number} {prefix}{unit}".strip()
    return f"{value:.{digits}g} {unit}".strip()


def _fmt_gain_window(window: GainWindow) -> str:
    if not window.feasible:
        return "No feasible positive gain"
    lower = window.min_v_per_v
    upper = window.max_v_per_v
    if lower is None and upper is None:
        return "Any positive gain"
    if lower is None:
        return f"0 < G <= {upper:.4g} V/V"
    if upper is None:
        return f"G >= {lower:.4g} V/V"
    return f"{lower:.4g} <= G <= {upper:.4g} V/V"


def render_markdown(spec: ChainSpec, result: BudgetResult) -> str:
    """Render a readable report for a design specification and its budget result."""
    sensor = spec.sensor
    amplifier = spec.amplifier
    adc = spec.adc
    amp_bandwidth = (
        _fmt_si(amplifier.bandwidth_hz, "Hz")
        if amplifier.bandwidth_hz is not None
        else "not specified"
    )
    sample_rate = (
        _fmt_si(adc.sampling_rate_hz, "Sa/s")
        if adc.sampling_rate_hz is not None
        else "not specified"
    )

    lines = [
        f"# AFE Budget Report: {result.name}",
        "",
        "## Inputs",
        "",
        "| Block | Specification |",
        "| --- | --- |",
        (
            f"| Sensor | {_fmt_si(sensor.min_v, 'V')} to {_fmt_si(sensor.max_v, 'V')}; "
            f"signal BW {_fmt_si(sensor.signal_bandwidth_hz, 'Hz')}; "
            f"source R {_fmt_si(sensor.source_resistance_ohm, 'ohm')}; "
            f"noise {_fmt_si(sensor.noise_density_v_per_sqrt_hz, 'V/sqrt(Hz)')} |"
        ),
        (
            f"| Amplifier | gain {amplifier.gain_v_per_v:g} V/V; "
            f"gain error +/-{amplifier.gain_error_percent:g}%; "
            f"bandwidth {amp_bandwidth}; "
            f"output {_fmt_si(amplifier.output_min_v, 'V')} to "
            f"{_fmt_si(amplifier.output_max_v, 'V')}; "
            f"noise {_fmt_si(amplifier.noise_density_v_per_sqrt_hz, 'V/sqrt(Hz)')} |"
        ),
        (f"| Filter | first-order low-pass; cutoff {_fmt_si(spec.filter.cutoff_hz, 'Hz')} |"),
        (
            f"| ADC | {adc.bits}-bit; input {_fmt_si(adc.input_min_v, 'V')} to "
            f"{_fmt_si(adc.input_max_v, 'V')}; sampling {sample_rate} |"
        ),
        f"| Temperature | {spec.temperature_k:g} K |",
        "",
        "## Results",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        (
            f"| Nominal output | {_fmt_si(result.nominal_output_min_v, 'V')} to "
            f"{_fmt_si(result.nominal_output_max_v, 'V')} |"
        ),
        (
            f"| Worst-case output | {_fmt_si(result.worst_case_output_min_v, 'V')} to "
            f"{_fmt_si(result.worst_case_output_max_v, 'V')} |"
        ),
        (
            f"| ADC span used | {result.adc_utilization * 100:.1f}% "
            f"(worst case {result.worst_case_adc_utilization * 100:.1f}%) |"
        ),
        (
            f"| Amplifier headroom | low {_fmt_si(result.amplifier_headroom_low_v, 'V')}, "
            f"high {_fmt_si(result.amplifier_headroom_high_v, 'V')} |"
        ),
        (
            f"| ADC headroom | low {_fmt_si(result.adc_headroom_low_v, 'V')}, "
            f"high {_fmt_si(result.adc_headroom_high_v, 'V')} |"
        ),
        f"| Feasible gain window | {_fmt_gain_window(result.gain_window)} |",
        "",
        "## Noise",
        "",
        "| Source | Input-referred RMS | Output-referred RMS | Share of noise power |",
        "| --- | --- | --- | --- |",
    ]

    for component in result.noise.components:
        lines.append(
            f"| {component.name} | {_fmt_si(component.input_referred_rms_v, 'V')} | "
            f"{_fmt_si(component.output_referred_rms_v, 'V')} | "
            f"{component.share_of_noise_power * 100:.1f}% |"
        )

    lines.extend(
        [
            "",
            (
                f"- Total input-referred noise: "
                f"{_fmt_si(result.noise.total_input_referred_rms_v, 'V')}"
            ),
            (
                f"- Total output-referred noise: "
                f"{_fmt_si(result.noise.total_output_referred_rms_v, 'V')}"
            ),
            (
                f"- Limiting bandwidth: "
                f"{_fmt_si(result.noise.limiting_bandwidth_hz, 'Hz')}; "
                f"equivalent noise bandwidth: "
                f"{_fmt_si(result.noise.equivalent_noise_bandwidth_hz, 'Hz')}"
            ),
            f"- ADC LSB: {_fmt_si(result.noise.adc_lsb_v, 'V')}",
            f"- Noise-limited bits: {result.noise.noise_limited_bits:.2f} bits",
            (
                f"- Full-scale sine SNR: "
                f"{result.noise.full_scale_sine_snr_db:.1f} dB "
                "(ideal ADC span, all listed noise included)"
            ),
            "",
            "## Warnings",
            "",
        ]
    )

    if result.warnings:
        for warning in result.warnings:
            lines.append(f"- `{warning.code}`: {warning.message}")
    else:
        lines.append("- None.")

    lines.extend(["", "## Assumptions", ""])
    lines.extend(f"- {assumption}" for assumption in result.assumptions)
    lines.append("")
    return "\n".join(lines)
