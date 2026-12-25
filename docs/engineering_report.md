# Three-phase power quality monitoring and fault detection

**Technical engineering report | Simulation-based project | December 2026**

## Abstract

This project implements a simulation-only three-phase power quality monitor
for a 120/208 V, 60 Hz grounded-wye RL circuit. A time-domain circuit model
generates physical waveforms and eight configurable disturbances. A simulated
sensor chain scales, biases and digitizes these signals. Independent detection
uses overlapping RMS and spectral windows, frequency tracking, symmetrical
components, hysteresis and persistence. A dashboard, persistent SQLite event
history and workbook export expose the numerical results.

The default healthy simulation agrees with the analytical current and active
power within approximately 0.005%. A held-out set of 1,000 synthetic cases
produced 87.40% binary alarm accuracy and 80.10% strict type/phase/timing recall.
The 211 healthy cases generated no alarms, while 126 disturbed records generated
none and 431 detected alerts remained unmatched under the strict protocol.
These are synthetic benchmark observations, not field-performance claims.

## 1. Requirements and architecture

The system must generate voltage/current samples, calculate electrical
measurements without accessing the load simulator, distinguish ground truth
from observations, detect configurable disturbances, characterize measurement
errors and preserve reproducible evidence. The monitoring application is local
and must not interact with live electrical infrastructure.

```mermaid
flowchart LR
    S[Ideal three-phase source] --> L[RL transient model]
    D[Scenario configuration] --> S
    D --> L
    L --> A[Measurement acquisition]
    A --> P[Electrical metrics]
    A --> M[Windowed monitor]
    M --> E[Detected event records]
    E --> DB[(SQLite)]
    P --> UI[Dashboard / reports]
    E --> UI
    D -. verification only .-> MC[Scenario matching]
    E --> MC
    MC --> UI
```

## 2. Electrical model

For phase k, the source voltage is v(t)=sqrt(2) V_rms sin(2πft+φ_k).
ABC sequence offsets are 0, -120 and +120 degrees. Balanced phase voltages
sum to zero; line voltages are voltage differences and have RMS sqrt(3)*120
=207.846 V. The implementation computes line voltage directly from samples,
so this identity is not assumed in an unbalanced system.

For a series RL branch, Z=R+jωL. At 60 Hz, R=10 Ω and L=20 mH:

- X_L=7.53982 Ω.
- |Z|≈12.524 Ω.
- I_rms=120/|Z|≈9.5817 A.
- Current lag=atan(X_L/R)≈37.0156°.
- P=3I²R≈2754.243 W.
- Q=3I²X_L≈2076.650 var.
- S=3VI≈3449.395 VA.
- PF=R/|Z|≈0.798471.

These balanced sinusoidal identities serve as independent verification only.
The time-domain solver is needed for transient behavior. Kirchhoff's law
gives L di/dt+Ri=v(t). Integrating over a sample interval with v linearly
interpolated between adjacent samples gives the recurrence:

x=RΔt/L; a=exp(-x); m=1-a;
b1=(1-m/x)/R; b0=m/R-b1;
i[k]=a i[k-1]+b0 v[k-1]+b1 v[k].

This is exact for the assumed linearly interpolated input, not the original
continuous sinusoid. Stable small-x coefficient evaluation avoids unnecessary
cancellation. At L=0 the branch is purely resistive. Healthy simulation starts
from the analytical periodic current. During a resistor switch, the inductive
current remains continuous; the derivative changes.

| Quantity | Analytical | Numerical |
|---|---:|---:|
| Current RMS (A) | 9.5817 | 9.5812 |
| P (W) | 2754.243 | 2754.105 |
| Q1 (var) | 2076.650 | 2076.546 |
| S (VA) | 3449.395 | 3449.222 |

The difference is numerical interpolation error. A separate DC step-response
test compares the solver with I(t)=(V/R)(1-exp(-Rt/L)).

## 3. Measurement algorithms

For N samples, RMS=sqrt(sum(x²)/N). Active power equals mean(v*i).
Per-phase apparent power is Vrms*Irms. True PF is P/S; displacement PF is
the cosine of fundamental voltage-current phase difference. For sinusoidal
balanced operation, Q1 is the imaginary part of V1*conj(I1), where the
phasors are RMS values. For the whole-record display, fundamental estimates
use the configured nominal frequency; during off-nominal or transient
records the fit is not a stationary physical phasor estimate.

Total apparent power is the arithmetic phase sum, not an IEEE effective
apparent power definition. Neutral magnitude is RMS(iA+iB+iC) for the
ideal grounded-wye model. Net energy integrates instantaneous total power
with a uniform sample interval and divides joules by 3.6e6 for kWh.
Peak measurements are sampled peaks, not continuous-time extrema.

## 4. Disturbance modelling and detection

Voltage sag/swell/imbalance/loss/interruption scale the physical applied
source. Harmonics add sinusoidal components. Overcurrent reduces resistance
temporarily while preserving inductor state. Frequency deviation uses the
integral of instantaneous frequency to avoid discontinuous phase.

The RMS monitor uses a trailing nominal cycle (256 samples) with half-cycle
hop (128 samples). Prefix sums of squares avoid repeated full-window sums.
Quality uses six nominal cycles. The alarm rule enters after two consecutive
qualifying windows and recovers after two clear windows. Separate thresholds
introduce hysteresis. The reported onset is estimated from the first qualifying
window centre; the detection timestamp is its confirmation window's right edge.
Missing quality data does not prove recovery.

| Rule | Activate | Clear |
|---|---|---|
| Sag | below 0.90 pu, above collapse band | at least 0.92 pu or classified as loss |
| Swell | above 1.10 pu | at most 1.08 pu |
| Loss/interruption | below 0.10 pu | at least 0.12 pu |
| Overcurrent | above 1.20 pu | at most 1.15 pu |
| Frequency deviation | above 0.50 Hz | at most 0.30 Hz |
| Voltage THD | above 5% | at most 4% |
| Voltage VUF | above 2% | at most 1.5% |

The thresholds are educational design choices. They are not standard compliance
limits. The detector reports measured conditions rather than root causes;
e.g. swell-induced overcurrent can be a genuine secondary event.

## 5. Signal processing

Sampling at 15,360 Hz gives a nominal 65.10 μs interval and Nyquist frequency
7,680 Hz. FFT bin spacing is fs/N; six cycles yield 10 Hz spacing. A periodic
Hann window reduces distant sidelobes while widening the main lobe.
For a coherent interior sinusoidal bin, single-sided RMS amplitude is
sqrt(2)*abs(Xw[k])/sum(w). DC and even-N Nyquist bins are not multiplied by
sqrt(2). Off-bin tones cannot be reliably measured from one bin alone.

Positive-going zero-crossing times are linearly interpolated; the median
period across usable phases estimates frequency. A joint least-squares fit
of DC, sine and cosine components at h*f gives RMS harmonic phasors. THD is
100*sqrt(sum(Vh² for h>=2))/V1; zero fundamental is unavailable. The
120 V fundamental + 12 V third + 6 V fifth reference has 11.1803% THD.

For ABC phasors, define a=exp(j2π/3). The Fortescue transformation is:
V0=(Va+Vb+Vc)/3; V+=(Va+aVb+a²Vc)/3; V-=(Va+a²Vb+aVc)/3.
VUF=100|V-|/|V+|. The same transform applies to currents. A balanced ABC
system has zero negative and zero sequence. A phase B voltage of 110.4 V
with the other phases at 120 V gives 116.8 V positive sequence and 3.2 V
negative sequence, or 2.740% VUF.

Quality metrics are gated during gross voltage disturbances and nonstationary
windows to reduce transient spectral artefacts. This also limits concurrent
disturbance detection. The selected dashboard spectral window is exploratory,
and its estimates during nonstationary conditions must be interpreted carefully.

## 6. Simulated instrument

For physical input x, sensor half-range M and ADC reference Vref, G=Vref/(2M)
and B=Vref/2. The analog model is B+δB+G(1+εg)(x+n), with independent seeded
Gaussian noise. Clip to [0,Vref], quantize to the nearest endpoint code
q in 0..2^b-1, then reconstruct xhat=(q Vref/(2^b-1)-B)/G. This uses nominal
gain and bias, leaving calibration error in the result.

For 12 bits and ±300 V range, input LSB=600/4095=0.14652 V. For ideal
unclipped uniform rounding, RMS quantization error is LSB/sqrt(12)≈0.04230 V.
The 32-pair study measured 0.04227 V at 12 bits. Total reconstruction error
also includes noise, gain/bias errors and clipping. For a ±100 V sensor
on the 120 V RMS source, a separate test clipped ~59.85% of voltage samples
and generated spurious sag alarms: instrumentation limitations matter.

## 7. Statistical verification

The protocol is documented in [the evaluation protocol](verification.md). Pilot, test and paired ADC
seeds were independent; the detector thresholds were frozen before the 1,000-case
evaluation. One injected event (or healthy) per 0.75-second record. Loads,
starting time, magnitude, duration, phase, sensor noise/gain and ADC bits
were randomized. Difficult subthreshold events were retained.

| Metric | Observed |
|---|---:|
| Disturbed / healthy records | 789 / 211 |
| TP / TN / FP / FN (alarm presence) | 663 / 211 / 0 / 126 |
| Binary alarm accuracy / F1 | 87.40% / 91.32% |
| Strict matches / positive records | 632 / 789 |
| Strict recall / strict alert precision | 80.10% / 59.45% |
| Unmatched alerts | 431 |
| First detected category accuracy | 72.20% |
| Mean / p95 matched latency | 36.65 / 86.29 ms |
| Voltage / current RMS MAE | 0.1160 V / 0.00957 A |
| Baseline frequency MAE | 0.00256 Hz |
| Clean-window voltage THD MAE | 0.03655 percentage points |

Strict matching requires correct type and affected phase, causal detection no
later than 120 ms after actual event end, and overlapping estimated and actual
intervals. A match consumes at most one alert. Other alerts include secondary
symptoms and transition misclassifications. Binary precision being 100% on
these particular healthy samples is not proof that false alarms are impossible.

![Strict recall by disturbance category](assets/strict_recall.png)

Imbalance is limited (36/100) in part because the randomized distribution
contains mild imbalances below the configured 2% VUF threshold. Interruption
and phase loss often generate intermediate sag alarms at the transition.
The benchmark distributions are intentionally educational, not utility statistics.

## 8. Software integration and reporting

The acquisition pipeline separates physical scenario, acquired waveforms,
measurement results and event detection. The interface uses Plotly to visualize
waveforms, sliding RMS, quality trends, spectra and phasors. SQLite stores
each completed run atomically with zero or more event records. Reports export
typed data, measurements, configuration, detected events and the independent
benchmark, plus native editable Excel charts. Exported spreadsheets are
snapshots of the Python calculations. To change circuit parameters, run a new
simulation and regenerate the report.

Automated regression tests cover analytical electrical behavior, ADC error,
harmonic scaling, sequences, disturbance classification, numerical validation,
protocol matching, event persistence, dashboard navigation and report round-trips.
The GitHub Actions workflow installs the full dependency set and runs pytest.

## 9. Limitations and future work

This project is a simplified simulation, not a utility protection relay.
It has no physical sources, transformers, source or feeder impedance, fault
current network model, overlapping independent injections or physical relay
trip logic. ADC modeling omits bandwidth, aperture jitter, analog filters and
hardware calibration. Current THD is measured but voltage THD is the alarm
criterion. A more robust frequency tracker, improved event grouping and
additional quality metrics would merit a new untouched validation set. Field
validation and standards compliance require specialized hardware, testing and
qualified engineering review and are outside this project's scope.
