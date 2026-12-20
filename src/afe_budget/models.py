"""Pydantic models for AFE Budget inputs and results."""

from __future__ import annotations

from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    """Reject unknown fields and non-finite numbers."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class SensorSpec(StrictModel):
    """Voltage-output sensor model."""

    min_v: float = Field(description="Minimum sensor output voltage (V).")
    max_v: float = Field(description="Maximum sensor output voltage (V).")
    signal_bandwidth_hz: float = Field(
        gt=0,
        description="Bandwidth of the sensor signal of interest (Hz).",
    )
    source_resistance_ohm: float = Field(
        default=0.0,
        ge=0,
        description="Sensor source resistance used for thermal-noise estimation (ohm).",
    )
    noise_density_v_per_sqrt_hz: float = Field(
        default=0.0,
        ge=0,
        description="Sensor input-referred voltage noise density (V/sqrt(Hz)).",
    )

    @model_validator(mode="after")
    def validate_span(self) -> Self:
        if self.max_v <= self.min_v:
            raise ValueError("sensor.max_v must be greater than sensor.min_v")
        return self


class AmplifierSpec(StrictModel):
    """Positive-gain amplifier model."""

    gain_v_per_v: float = Field(gt=0, description="Nominal voltage gain (V/V).")
    gain_error_percent: float = Field(
        default=0.0,
        ge=0,
        lt=100,
        description="Symmetric worst-case gain error (percent).",
    )
    noise_density_v_per_sqrt_hz: float = Field(
        default=0.0,
        ge=0,
        description="Amplifier input-referred voltage noise density (V/sqrt(Hz)).",
    )
    bandwidth_hz: float | None = Field(
        default=None,
        gt=0,
        description="Closed-loop amplifier bandwidth at the chosen gain (Hz), if known.",
    )
    output_min_v: float = Field(description="Minimum amplifier output voltage (V).")
    output_max_v: float = Field(description="Maximum amplifier output voltage (V).")

    @model_validator(mode="after")
    def validate_output_span(self) -> Self:
        if self.output_max_v <= self.output_min_v:
            raise ValueError("amplifier.output_max_v must be greater than amplifier.output_min_v")
        return self


class FilterSpec(StrictModel):
    """Single-pole low-pass filter model."""

    cutoff_hz: float = Field(gt=0, description="First-order RC low-pass cutoff (Hz).")


class AdcSpec(StrictModel):
    """Ideal ADC model."""

    bits: int = Field(ge=1, le=32, description="Nominal ADC resolution (bits).")
    input_min_v: float = Field(description="Minimum ADC input voltage (V).")
    input_max_v: float = Field(description="Maximum ADC input voltage (V).")
    sampling_rate_hz: float | None = Field(
        default=None,
        gt=0,
        description="Sampling rate (Sa/s), if known; used for Nyquist and alias checks.",
    )

    @model_validator(mode="after")
    def validate_input_span(self) -> Self:
        if self.input_max_v <= self.input_min_v:
            raise ValueError("adc.input_max_v must be greater than adc.input_min_v")
        return self


class ChainSpec(StrictModel):
    """Complete sensor-to-ADC signal-chain specification."""

    name: str = Field(default="unnamed", min_length=1, description="Human-readable design name.")
    sensor: SensorSpec
    amplifier: AmplifierSpec
    filter: FilterSpec
    adc: AdcSpec
    temperature_k: float = Field(
        default=300.0,
        gt=0,
        description="Temperature used for source-resistor thermal noise (K).",
    )


class WarningMessage(StrictModel):
    """A machine-readable warning code with a human-readable explanation."""

    code: str
    message: str


class NoiseComponent(StrictModel):
    """One input-referred noise contribution."""

    name: Literal["sensor", "source_resistance", "amplifier", "adc_quantization"]
    input_referred_rms_v: float
    output_referred_rms_v: float
    share_of_noise_power: float


class NoiseBudget(StrictModel):
    """Combined noise estimate for the complete signal chain."""

    components: list[NoiseComponent]
    total_input_referred_rms_v: float
    total_output_referred_rms_v: float
    limiting_bandwidth_hz: float
    equivalent_noise_bandwidth_hz: float
    adc_lsb_v: float
    noise_limited_bits: float
    full_scale_sine_snr_db: float


class GainWindow(StrictModel):
    """Positive gains that keep the sensor span inside both output limits."""

    feasible: bool
    min_v_per_v: float | None
    max_v_per_v: float | None


class BudgetResult(StrictModel):
    """Complete first-pass signal-chain budget."""

    name: str
    input_span_v: float
    nominal_output_min_v: float
    nominal_output_max_v: float
    nominal_output_span_v: float
    worst_case_output_min_v: float
    worst_case_output_max_v: float
    worst_case_output_span_v: float
    adc_utilization: float = Field(
        description="Nominal output span divided by the ADC input span (fraction)."
    )
    worst_case_adc_utilization: float
    amplifier_headroom_low_v: float
    amplifier_headroom_high_v: float
    adc_headroom_low_v: float
    adc_headroom_high_v: float
    gain_window: GainWindow
    amplifier_clipped: bool
    adc_clipped: bool
    noise: NoiseBudget
    warnings: list[WarningMessage]
    assumptions: list[str]
