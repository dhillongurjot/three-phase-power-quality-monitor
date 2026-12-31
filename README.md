# Three-Phase Power Quality Monitor

[![Tests](https://github.com/dhillongurjot/three-phase-power-quality-monitor/actions/workflows/tests.yml/badge.svg)](https://github.com/dhillongurjot/three-phase-power-quality-monitor/actions/workflows/tests.yml)

A Python application that simulates a three-phase electrical power system and monitors its power quality. It measures voltage, current, power and harmonic distortion, detects electrical disturbances, and displays the results through an interactive dashboard.

The system models a 120/208 V, 60 Hz grounded-wye RL circuit, including sensor noise and ADC quantization. All measurements and alarms are derived from simulated digital samples. No physical electrical connection or external hardware is required.

## Features

- Three-phase AC circuit simulation with configurable resistance, inductance and supply frequency.
- RMS voltage and current, active and reactive power, power factor and energy measurement.
- Detection of voltage sag, swell, interruption, overcurrent, phase-voltage loss, imbalance, harmonics and frequency deviation.
- Digital acquisition with configurable ADC resolution, sensor noise, gain error and clipping.
- FFT spectrum, harmonic distortion (THD) and symmetrical component analysis.
- Interactive Streamlit dashboard, SQLite event logging and Excel/CSV exports.

## Engineering knowledge applied

This project combines concepts from my Computer Engineering studies at Toronto Metropolitan University:

| Course / subject | Application |
| --- | --- |
| Electrical circuit analysis | Three-phase AC circuits, impedance, phasors, RL transients and complex power. |
| Signals and systems (ELE 532 concepts) | Sampling, Fourier analysis, frequency estimation, harmonic analysis and numerical signal processing. |
| Microprocessor Systems (COE 538) | ADC resolution, quantization, sampling and conversion of sensor signals into digital data. |
| Analog electronics (ELE 404) | Sensor scaling, gain, bias, noise and measurement limitations. |
| Object-oriented programming (COE 428 concepts) | Modular design, separation of responsibilities, testing and maintainable interfaces. |
| Engineering mathematics and probability | Differential equations, complex arithmetic, least-squares fitting and randomized verification. |

## System architecture

```mermaid
flowchart LR
    S[Three-phase RL system] --> A[Sensor and ADC model]
    A --> M[Digital measurements]
    M --> D[Event detection]
    M --> U[Dashboard and reports]
    D --> U
    D --> L[(SQLite event log)]
```

The detector uses acquired waveforms and configured nominal ratings. The injected disturbance label is not passed to the detector; it is used as ground truth for verification.

## Demonstration

A simulated phase A voltage sag reduces the supply to 65% of nominal between 0.25 and 0.75 s. The 12-bit acquisition chain measures approximately 78 V RMS and confirms the disturbance at 0.2667 s (16.7 ms after onset).

![Phase A voltage sag and measured RMS trend](docs/assets/sag_detection.png)

## Dashboard

### Healthy system overview

![Healthy system overview](docs/assets/dashboard-overview.png)

### Voltage sag detection

![Voltage sag detection](docs/assets/dashboard-sag.png)

### Harmonic and FFT analysis

![Harmonic and FFT analysis](docs/assets/dashboard-harmonics.png)

### Verification results

![Randomized verification results](docs/assets/dashboard-verification.png)

## Verification

A randomized evaluation of 1,000 simulated cases, separate from 100 pilot cases, measured performance using frozen detector thresholds.

| Metric | Result |
| --- | ---: |
| Binary alarm accuracy | 87.40% |
| Binary alarm F1 score | 91.32% |
| Strict event recall (type, phase and timing) | 80.10% (632/789) |
| Strict alert precision | 59.45% |
| Healthy cases with alarms | 0/211 |
| Mean matched-event detection latency | 36.65 ms |
| RMS voltage mean absolute error | 0.1160 V |
| RMS current mean absolute error | 0.00957 A |

![Strict event recall by disturbance type](docs/assets/strict_recall.png)

Binary alarm accuracy does not measure correct disturbance classification. Strict precision includes unmatched secondary and transition alerts; imbalance detection remains a notable limitation. Full evaluation data and the paired ADC study are available in [verification](verification/) and the [verification protocol](docs/verification.md).

## Getting started

Python 3.12 is recommended. From the repository root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-analytics.txt
python -m pytest -q
python -m streamlit run app.py
```

Open http://127.0.0.1:8501. Select a disturbance, run the simulation, and inspect the results. The Engineering reports page exports the current record as an Excel workbook or CSV files.

### Command-line examples

```bash
make demo          # healthy electrical model
make disturbances  # supported disturbances
make adc           # acquisition example
make report        # generate Excel report
make verify        # reproduce randomized evaluation
make test          # regression tests
```

## Repository structure

```text
app.py                  Interactive dashboard
demo.py                 Electrical baseline
demo_disturbances.py    Disturbance examples and plots
demo_acquisition.py     Sensor and ADC example
export_report.py        Excel report generator
generate_figures.py     Reproducible documentation plots
src/                    Simulation, acquisition, DSP and detection
tests/                  Regression and integration tests
verification/           Reproducible evaluation data
docs/                   Technical documentation and figures
.github/workflows/      Automated tests
```

Local generated data, SQLite databases, reports and virtual environments are excluded from version control.

## Documentation

- [Technical engineering report](docs/engineering_report.md)
- [Disturbance detection and DSP](docs/signal_processing.md)
- [Acquisition and verification protocol](docs/verification.md)
- [Demonstration guide](docs/demo_guide.md)
- [Technical walkthrough](docs/technical_walkthrough.md)

## Limitations

This is a simulation-based educational project, not a certified protection system or live-grid monitor. It assumes ideal sources, linear RL loads and a single injected disturbance per record. It does not model a feeder short circuit, physical open conductor, analog anti-aliasing or hardware calibration. The evaluation is synthetic and does not establish field performance or compliance with electrical standards.

<!-- EXCEL ANALYTICS START -->

## Engineering Data Analytics

An automated Python-to-Excel analytics pipeline for electrical
performance analysis and disturbance detection verification.

- 1,000 simulated scenarios and 1,063 detector alerts.
- Automated Excel dashboards and statistical analysis.
- Interactive PivotTables, PivotCharts and slicers.
- Power Query data transformation and refresh.
- 49 passing automated tests.

### Executive Dashboard

![Excel Dashboard](docs/assets/excel-dashboard.png)

### Interactive Disturbance Analysis

![Disturbance Analysis](docs/assets/excel-pivot-analysis.png)

### Power Query

![Power Query](docs/assets/excel-power-query.png)

All electrical measurements are simulated.

<!-- EXCEL ANALYTICS END -->
