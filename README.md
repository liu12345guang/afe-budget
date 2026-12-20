# AFE Budget

**First-pass signal-chain budgets for sensor-to-ADC analog front ends.**

[![CI](https://github.com/liu12345guang/afe-budget/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/liu12345guang/afe-budget/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

[简体中文](README.zh-CN.md)

AFE Budget is a small deterministic command-line tool and Python library for checking a sensor-to-ADC analog front end before simulation or layout. Give it one JSON design and it returns a structured budget:

- nominal and gain-error worst-case output ranges
- amplifier and ADC clipping status and headroom
- ADC span utilization and a feasible gain window
- input- and output-referred noise contributions, effective noise bandwidth, noise-limited bits, and full-scale sine SNR
- warnings and the assumptions behind every estimate

It deliberately uses a small model: one positive-gain amplifier, one first-order RC low-pass filter, one ideal ADC, and white input-referred noise densities. The goal is a quick, reviewable first pass - not a replacement for SPICE, vendor models, or a component-level design review.

## Quick start

Requirements: Python 3.11 or newer and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/liu12345guang/afe-budget.git
cd afe-budget
uv sync
uv run afe-budget examples/rtd-frontend.json --format markdown
```

Without `--format markdown`, the command prints JSON. Use `--output report.md` to write to a file, and use `-` as the input path to read JSON from stdin.

The included design is illustrative: even with an ideal 16-bit ADC model, total output noise limits the usable resolution to about 13 bits.

## Input

Designs are JSON objects. The full example is in [`examples/rtd-frontend.json`](examples/rtd-frontend.json).

| Section | Fields | Meaning |
| --- | --- | --- |
| `sensor` | `min_v`, `max_v`, `signal_bandwidth_hz`, `source_resistance_ohm` (optional, default 0), `noise_density_v_per_sqrt_hz` (optional, default 0) | Sensor output range, signal bandwidth, source resistance, and input-referred noise density. |
| `amplifier` | `gain_v_per_v`, `gain_error_percent` (optional, default 0), `noise_density_v_per_sqrt_hz` (optional, default 0), `bandwidth_hz` (optional), `output_min_v`, `output_max_v` | Positive voltage gain, symmetric worst-case gain error, closed-loop bandwidth, output swing, and input-referred noise density. |
| `filter` | `cutoff_hz` | Cutoff of a first-order RC low-pass filter. |
| `adc` | `bits`, `input_min_v`, `input_max_v`, `sampling_rate_hz` (optional) | Ideal ADC resolution, input span, and sampling rate. |
| top level | `name` (optional), `temperature_k` (optional, default 300) | Design label and temperature for source-resistor thermal noise. |

All numeric fields use SI base units except `gain_error_percent`. Unknown fields, non-finite values, non-positive gain, non-positive spans, and invalid ADC bit counts are rejected.

## Output

`--format markdown` renders a readable report. The JSON output contains the numeric results, warning codes, and assumptions for further processing.

```text
# AFE Budget Report: RTD front-end example

## Results

| Metric | Value |
| --- | --- |
| Nominal output | 320 mV to 2 V |
| Worst-case output | 317 mV to 2.02 V |
| ADC span used | 67.2% (worst case 68.1%) |
| Amplifier headroom | low 217 mV, high 1.18 V |
| ADC headroom | low 317 mV, high 480 mV |
| Feasible gain window | 12.5 <= G <= 50 V/V |

## Noise

| Source | Input-referred RMS | Share of noise power |
| --- | --- | --- |
| sensor | 1.98 uV | 84.3% |
| source_resistance | 161 nV | 0.6% |
| amplifier | 793 nV | 13.5% |
| adc_quantization | 275 nV | 1.6% |

- Total input-referred noise: 2.16 uV
- Total output-referred noise: 86.3 uV
- Noise-limited bits: 13.03 bits
- Full-scale sine SNR: 80.2 dB

## Warnings

- `NOISE_LIMITED_RESOLUTION`: Total output noise limits resolution to 13.03 bits, more than 0.5 bit below the 16-bit ADC.
```

The key result fields are:

- `amplifier_clipped` and `adc_clipped`: whether the gain-error worst case leaves the allowed output range.
- `*_headroom_*_v`: distance from the worst-case output to each limit; negative means clipping.
- `adc_utilization` and `worst_case_adc_utilization`: fraction of the ADC input span used.
- `gain_window`: positive gains that keep the sensor span inside both the amplifier swing and the ADC input range, without gain error.
- `noise.noise_limited_bits`: effective bits set by total noise at the output; compare this with the ADC's nominal `bits`.
- `warnings`: machine-readable codes plus explanations.

## Model

For nominal gain $G$ and gain error $e$, the tool evaluates both $G(1-e)$ and $G(1+e)$ at both sensor endpoints. The minimum and maximum of those four values form the worst-case output range.

The effective noise bandwidth is

```text
f_eff = min(filter cutoff, amplifier bandwidth if supplied)
ENBW  = (pi / 2) * f_eff
```

The input-referred RMS noise terms are

```text
v_sensor = sensor noise density * sqrt(ENBW)
v_R      = sqrt(4 * k_B * T * R_source * ENBW)
v_amp    = amplifier noise density * sqrt(ENBW)
v_q,in   = (LSB / sqrt(12)) / G
v_total,in = sqrt(v_sensor^2 + v_R^2 + v_amp^2 + v_q,in^2)
```

where `LSB = (adc.input_max_v - adc.input_min_v) / 2^bits` and $k_B$ is Boltzmann's constant. Output-referred noise is the input-referred value multiplied by the nominal gain.

The reported noise-limited resolution and full-scale sine SNR are

```text
noise_limited_bits = log2(V_adc_span / (v_total,out * sqrt(12)))
SNR_FS,sine        = 20 * log10((V_adc_span / (2 * sqrt(2))) / v_total,out)
```

The sensor signal bandwidth is used only for the bandwidth and Nyquist checks. It does not set the integrated noise bandwidth.

### Warning heuristics

| Code | Trigger |
| --- | --- |
| `NO_FEASIBLE_GAIN` | No positive gain fits the sensor span inside both the amplifier swing and the ADC input range. |
| `AMP_CLIPPING`, `ADC_CLIPPING` | Worst-case output falls outside the amplifier or ADC limits. |
| `LOW_ADC_UTILIZATION` | Nominal output span uses less than 50% of the ADC input span. |
| `LOW_AMPLIFIER_HEADROOM`, `LOW_ADC_HEADROOM` | Worst-case headroom is less than 5% of the corresponding span and the block is not already clipping. |
| `FILTER_BELOW_SIGNAL_BANDWIDTH` | Filter cutoff is below the signal bandwidth. |
| `AMPLIFIER_BELOW_SIGNAL_BANDWIDTH` | Supplied amplifier bandwidth is below the signal bandwidth. |
| `SAMPLING_BELOW_NYQUIST` | Sampling rate is below twice the signal bandwidth. |
| `FILTER_CUTOFF_ABOVE_NYQUIST` | Filter cutoff is above the Nyquist frequency. |
| `NOISE_LIMITED_RESOLUTION` | Noise-limited bits are more than 0.5 bit below the ADC's nominal bits. |

These are review prompts, not pass/fail rules. The JSON output repeats the assumptions used for the estimate.

## Python API

```python
from pathlib import Path

from afe_budget import ChainSpec, analyze

spec = ChainSpec.model_validate_json(Path("examples/rtd-frontend.json").read_text(encoding="utf-8"))
result = analyze(spec)

print(result.nominal_output_min_v, result.nominal_output_max_v)
print(result.noise.noise_limited_bits)
print([warning.code for warning in result.warnings])
```

`ChainSpec` validates the JSON input. `analyze()` is pure and deterministic. The returned `BudgetResult` is a Pydantic model, so `model_dump(mode="json")` gives JSON-ready data.

## Limits

AFE Budget does not model sensor nonlinearity or excitation, amplifier input bias current, offset, drift, distortion, slew rate, finite open-loop gain, filter component tolerances, resistor excess noise, 1/f noise, ADC reference noise, INL/DNL, aperture jitter, input loading, anti-alias filter order beyond one RC pole, or PCB parasitics. It also does not perform a Monte Carlo analysis.

The warnings are intentionally heuristic. For a real design, replace the white-noise and ideal-ADC assumptions with datasheet values, verify with circuit simulation, and confirm performance on hardware.

## Development

```bash
uv sync
uv run ruff check .
uv run ruff format --check .
uv run pytest
uv build
```

CI runs the test suite on Ubuntu and Windows with Python 3.11 and 3.14. The project layout is:

```text
src/afe_budget/
  analysis.py   calculations and warnings
  cli.py        command-line interface
  models.py     Pydantic input and result models
  report.py     Markdown report renderer
examples/       example design JSON
tests/          unit, warning, and CLI tests
```

## Related

- [EE-Kit MCP](https://github.com/liu12345guang/ee-kit-mcp) - individual electronics calculators exposed to AI agents over the Model Context Protocol.

## License

MIT - see [LICENSE](LICENSE).
