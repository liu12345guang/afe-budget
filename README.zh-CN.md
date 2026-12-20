# AFE Budget

**面向“传感器 → 模拟前端 → ADC”的一阶链路预算工具。**

[![CI](https://github.com/liu12345guang/afe-budget/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/liu12345guang/afe-budget/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

[English](README.md)

AFE Budget 是一个小型、结果确定的命令行工具和 Python 库，用于在仿真或画板之前检查传感器到 ADC 的模拟前端是否“大致自洽”。输入一份 JSON 设计，它会返回结构化预算：

- 标称输出范围，以及计入增益误差后的最坏情况输出范围
- 放大器、ADC 是否削顶，以及各侧的余量
- ADC 输入跨度利用率，以及不削顶的可行增益窗口
- 输入/输出折合噪声、等效噪声带宽、噪声受限有效位数和满量程正弦 SNR
- 警告代码和所有估计所依赖的假设

模型保持很小：一个正增益放大器、一个一阶 RC 低通、一个理想 ADC，以及白噪声形式的输入折合噪声密度。目标是快速、可复核的一阶判断，而不是替代 SPICE、器件模型或完整的电路评审。

## 快速开始

需要 Python 3.11 或更新版本，以及 [uv](https://docs.astral.sh/uv/)。

```bash
git clone https://github.com/liu12345guang/afe-budget.git
cd afe-budget
uv sync
uv run afe-budget examples/rtd-frontend.json --format markdown
```

不加 `--format markdown` 时默认输出 JSON；`--output report.md` 可写入文件；输入路径写 `-` 可从标准输入读取 JSON。

仓库里的设计是示例：即使 ADC 被建模为理想 16 位，总输出噪声仍会把有效分辨率限制在约 13 位；工具会显示“ADC 位数”与“噪声受限有效位数”的差距。

## 输入

设计用 JSON 表示，完整示例见 [`examples/rtd-frontend.json`](examples/rtd-frontend.json)。

| 区块 | 字段 | 含义 |
| --- | --- | --- |
| `sensor` | `min_v`, `max_v`, `signal_bandwidth_hz`, `source_resistance_ohm`（可选，默认 0）, `noise_density_v_per_sqrt_hz`（可选，默认 0） | 传感器输出范围、信号带宽、源电阻、输入折合噪声密度。 |
| `amplifier` | `gain_v_per_v`, `gain_error_percent`（可选，默认 0）, `noise_density_v_per_sqrt_hz`（可选，默认 0）, `bandwidth_hz`（可选）, `output_min_v`, `output_max_v` | 正电压增益、对称最坏增益误差、闭环带宽、输出摆幅、输入折合噪声密度。 |
| `filter` | `cutoff_hz` | 一阶 RC 低通截止频率。 |
| `adc` | `bits`, `input_min_v`, `input_max_v`, `sampling_rate_hz`（可选） | 理想 ADC 位数、输入跨度、采样率。 |
| 顶层 | `name`（可选）, `temperature_k`（可选，默认 300） | 设计名称、源电阻热噪声计算所用温度。 |

除 `gain_error_percent` 外，数值字段均使用 SI 基本单位。未知字段、非有限数值、非正增益、非正跨度、非法 ADC 位数都会被拒绝。

## 输出

`--format markdown` 生成可读报告；JSON 输出包含数值结果、警告代码和假设，便于后续处理。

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

主要结果字段：

- `amplifier_clipped`、`adc_clipped`：计及增益误差后，最坏情况输出是否越出允许范围。
- `*_headroom_*_v`：最坏输出到各限值的余量；为负表示削顶。
- `adc_utilization`、`worst_case_adc_utilization`：占 ADC 输入跨度的比例。
- `gain_window`：不计增益误差时，能把传感器跨度同时装进放大器摆幅和 ADC 输入范围的正增益区间。
- `noise.noise_limited_bits`：总噪声限制下的有效位数，可与 ADC 标称 `bits` 对照。
- `warnings`：机器可读的警告码与解释。

## 模型

对标称增益 $G$ 和增益误差 $e$，工具在传感器两端分别取 $G(1-e)$ 与 $G(1+e)$，四个值的最大值和最小值构成最坏情况输出范围。

有效噪声带宽：

```text
f_eff = min(滤波器截止频率, 放大器带宽（若给出）)
ENBW  = (pi / 2) * f_eff
```

输入折合 RMS 噪声：

```text
v_sensor = 传感器噪声密度 * sqrt(ENBW)
v_R      = sqrt(4 * k_B * T * R_source * ENBW)
v_amp    = 放大器噪声密度 * sqrt(ENBW)
v_q,in   = (LSB / sqrt(12)) / G
v_total,in = sqrt(v_sensor^2 + v_R^2 + v_amp^2 + v_q,in^2)
```

其中 `LSB = (adc.input_max_v - adc.input_min_v) / 2^bits`，$k_B$ 为玻尔兹曼常数。输出折合噪声等于输入折合噪声乘以标称增益。

噪声受限有效位数和满量程正弦 SNR：

```text
noise_limited_bits = log2(V_adc_span / (v_total,out * sqrt(12)))
SNR_FS,sine        = 20 * log10((V_adc_span / (2 * sqrt(2))) / v_total,out)
```

传感器信号带宽只用于带宽和 Nyquist 检查，不决定积分噪声带宽。

### 警告的判定条件

| 代码 | 触发条件 |
| --- | --- |
| `NO_FEASIBLE_GAIN` | 不存在正增益能把传感器跨度同时放进放大器摆幅和 ADC 输入范围。 |
| `AMP_CLIPPING`, `ADC_CLIPPING` | 最坏情况输出越出放大器或 ADC 限值。 |
| `LOW_ADC_UTILIZATION` | 标称输出跨度不足 ADC 输入跨度的 50%。 |
| `LOW_AMPLIFIER_HEADROOM`, `LOW_ADC_HEADROOM` | 最坏情况余量低于对应跨度的 5%，且尚未削顶。 |
| `FILTER_BELOW_SIGNAL_BANDWIDTH` | 滤波器截止频率低于信号带宽。 |
| `AMPLIFIER_BELOW_SIGNAL_BANDWIDTH` | 给出的放大器带宽低于信号带宽。 |
| `SAMPLING_BELOW_NYQUIST` | 采样率低于信号带宽的两倍。 |
| `FILTER_CUTOFF_ABOVE_NYQUIST` | 滤波器截止频率高于 Nyquist 频率。 |
| `NOISE_LIMITED_RESOLUTION` | 噪声受限有效位数比 ADC 标称位数低超过 0.5 bit。 |

这些警告是检查提示，不是通过/失败判据。JSON 输出会重复给出估计所依赖的假设。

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

`ChainSpec` 负责校验 JSON 输入；`analyze()` 是纯函数，结果确定；`BudgetResult` 是 Pydantic 模型，可用 `model_dump(mode="json")` 转为 JSON 数据。

## 边界

AFE Budget 不建模传感器非线性或激励、放大器输入偏置电流、失调、漂移、失真、压摆率、有限开环增益、滤波器元件容差、电阻超额噪声、1/f 噪声、ADC 基准噪声、INL/DNL、孔径抖动、输入负载、超过一个 RC 极点的抗混叠滤波器，以及 PCB 寄生。它也不做蒙特卡洛分析。

警告阈值是启发式的。真实设计应把白噪声和理想 ADC 假设替换成数据手册数值，用电路仿真复核，并在硬件上确认性能。

## 开发

```bash
uv sync
uv run ruff check .
uv run ruff format --check .
uv run pytest
uv build
```

CI 在 Ubuntu 和 Windows 上使用 Python 3.11 与 3.14 运行。项目结构：

```text
src/afe_budget/
  analysis.py   计算与警告
  cli.py        命令行接口
  models.py     Pydantic 输入/结果模型
  report.py     Markdown 报告渲染
examples/       示例设计 JSON
tests/          单元、警告和 CLI 测试
```

## 相关项目

- [EE-Kit MCP](https://github.com/liu12345guang/ee-kit-mcp) - 通过 Model Context Protocol 提供给 AI Agent 的单个电子学计算器。

## 许可证

MIT，见 [LICENSE](LICENSE)。
