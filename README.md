# Three-Phase Power Quality Monitor

Simulation-based electrical power quality monitoring instrument for a 120/208 V,
60 Hz grounded-wye RL system. Models voltage and current disturbances, an idealized
sensor/ADC acquisition chain, digital measurements and independent event detection.
The local Streamlit application provides seven analysis views, SQLite event logging
and Excel/CSV exports.

**Simulation only.** This project is not certified protection equipment, a feeder
short-circuit model or a live electrical connection.

## Demonstration

![Measured phase A voltage sag and trailing-window RMS, from actual simulation](docs/assets/sag_detection.png)

A phase A voltage reduction to 65% of nominal from 0.25 to 0.75 s produces
78 V RMS during the event. The 12-bit acquisition demonstration detects it at
0.2667 s (16.7 ms latency); noise and quantization are included.

## Engineering architecture

```mermaid
flowchart TD
    C[System configuration] --> S[Three-phase source and RL model]
    E[Disturbance scenario] --> S
    S --> A[Sensor scaling, noise, clipping and ADC]
    A --> M[Sample-based electrical measurements]
    A --> D[Independent detector]
    D --> Q[Sliding RMS, frequency, harmonics and sequence components]
    Q --> T[Thresholds, hysteresis and persistence]
    M --> U[Dashboard and engineering exports]
    T --> U
    T --> DB[(SQLite event history)]
    E -. Ground truth for verification only .-> V[Monte Carlo evaluation]
    T --> V
    V --> U
```

The detector receives reconstructed waveforms and nominal operating settings,
not disturbance labels or the changed load. Ground truth is isolated to
simulation generation and evaluation.

### Electrical and signal-processing model

| Parameter | Default |
|---|---:|
| Phase voltage / line voltage | 120 / 207.846 V RMS |
| Frequency | 60 Hz |
| Resistance / inductance per phase | 10 Ω / 20 mH |
| Sampling rate | 15,360 samples/s per channel |
| Samples per nominal cycle | 256 |
| ADC / reference | 12 bits / 3.3 V |
| Voltage / current sensor range | ±300 V / ±35 A peak |

- Steady-state solution uses complex impedance, Z = R + jωL.
- Time-domain current solves the RL differential equation under a first-order-hold voltage assumption.
- Active power is the mean of instantaneous voltage-current products.
- Reactive power is fundamental-only; aggregate apparent power is the arithmetic phase sum.
- Detection uses one-cycle RMS and six-cycle quality windows, with half-cycle updates and two-window persistence.
- FFT uses Hann coherent-gain compensation; frequency-tracked least squares estimates harmonic RMS and THD.
- Fortescue transform computes positive, negative and zero sequence phasors.

Supported scenarios: sag, swell, interruption, overcurrent, phase-voltage loss,
voltage imbalance, harmonic distortion and frequency deviation. Phase loss models
a collapsed applied voltage, not a physical open conductor.

## Verification

The healthy time-domain model matches independent steady-state active power and
phase current within approximately 0.005% at the default sampling rate.

A frozen-threshold Monte Carlo evaluation used 100 separate pilot cases, 1,000
evaluation cases, and 32 paired ADC cases repeated at four resolutions.
The evaluation deliberately includes subthreshold disturbances and short events.

| Metric | Actual evaluation result |
|---|---:|
| Evaluation cases | 1,000 |
| Binary alarm accuracy | 87.40% |
| Binary alarm F1 | 91.32% |
| Strict type/phase/timing recall | 632/789 (80.10%) |
| Strict alert precision | 59.45% |
| Healthy simulations with alarms | 0/211 |
| First detected label accuracy | 72.20% |
| Matched mean / p95 latency | 36.65 / 86.29 ms |
| Phase voltage RMS MAE | 0.1160 V |
| Phase current RMS MAE | 0.00957 A |

![Actual strict recall by injected disturbance type](docs/assets/strict_recall.png)

Binary alarm presence does not establish correct classification. Unmatched
alerts include secondary effects and transition labels. Imbalance detection
is particularly limited (36/100). Full reproducible outputs are in
[`verification/`](verification/); see [the protocol](docs/day3.md) for metrics
and distributions.

![Actual paired ADC quantization error comparison](docs/assets/adc_resolution.png)

Increasing ADC resolution reduced quantization RMSE; strict recall was unchanged
across resolutions in this small paired study. Sensor error and detection
thresholds also matter.

## Local setup

Python 3.12 is recommended. Tested on macOS Apple Silicon (Day 1–3 foundation)
and a Linux development environment.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest -q
python -m streamlit run app.py
```

Open http://127.0.0.1:8501. The app binds to loopback by default. No hardware
or paid services are required. The SQLite database is created locally under
`data/` and excluded from version control.

### Commands

```sh
make demo          # analytical/time-domain baseline
make disturbances  # all eight default disturbance cases
make adc           # 12-bit sensor acquisition example
make verify        # repeat frozen experiment (100 + 1000 + 128 runs)
make report        # local Excel report under reports/
make app           # dashboard
make figures       # reproduce documentation charts
make test          # regression tests
```

The dashboard includes system overview, configuration, disturbance simulator,
power quality analysis, event history, verification and engineering reports.
The report page prepares an XLSX snapshot with numeric measurements, native
charts, events, configuration, full sampled data and the frozen verification
benchmark. CSV and JSON exports remain available.

## Repository layout

```text
src/
  config.py, power_system.py, loads.py      # circuit and transient model
  disturbances.py                         # scenario generator
  measurements.py, signal_processing.py   # numerical measurements
  symmetrical_components.py               # sequence transform
  detection.py                            # independent event state machines
  adc.py, pipeline.py                      # instrument acquisition and integration
  monte_carlo.py                          # reproducible statistical evaluation
  event_logger.py, reporting.py            # SQLite and Excel exports
app.py                                    # local dashboard
tests/                                    # analytical and integration tests
verification/                             # independent experiment outputs
docs/                                     # engineering report and demonstration guide
.github/workflows/tests.yml                # automated regression testing
```

## Documentation

- [Technical engineering report](docs/engineering_report.md)
- [Day 1 theory and modelling](docs/engineering_report.md#2-electrical-model)
- [Day 2 detection and DSP](docs/day2.md)
- [Day 3 instrumentation and verification protocol](docs/day3.md)
- [Demonstration, deployment and repository handoff](docs/demo_guide.md)
- [Technical interview preparation](docs/interview_guide.md)

## Limitations and next work

Ideal sources and neutral, fixed linear RL branches, one injected event per
record and simplified simultaneous ADC sampling. No source impedance,
transformer/feeder topology, analog anti-alias simulation or live protection logic.
The quality gate intentionally suppresses estimates during gross voltage
disturbances and can miss simultaneous anomalies. Zero crossings are susceptible
to heavy noise and distortion. Thresholds are educational and not asserted to
meet IEEE/IEC compliance. The benchmark is synthetic, not field validation.

Potential extensions include equipment/network impedance, overlapping disturbances,
frequency-tracking robust to distortion, revised alert grouping with a new
untouched validation set, and physical isolated low-voltage instrumentation.
