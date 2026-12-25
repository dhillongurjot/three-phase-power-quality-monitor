# Technical interview preparation

## 60-second explanation

I developed a simulated three-phase power quality monitoring instrument in
Python. The electrical model generates 120/208 V, 60 Hz ABC waveforms with
linear RL loads and controlled voltage, load, frequency and harmonic
disturbances. A time-domain solver preserves the inductor response rather
than assuming instantaneous steady state. I modelled an idealized configurable
ADC acquisition chain with sensor gain, noise, clipping and quantization.
The detector independently calculates sliding RMS, frequency, harmonic
distortion and symmetrical components. It records events using thresholds,
hysteresis and persistence.

I verified the healthy model against circuit calculations and evaluated
the frozen detector on 1,000 randomized synthetic cases: 87.4% binary
alarm accuracy, 80.1% strict type/phase/timing recall and 36.65 ms mean
matched detection latency. The application includes a local Streamlit
dashboard, SQLite history and Excel/CSV reporting. It is a simulation,
not utility-certified protective equipment.

## Walk through an actual phase A sag

1. The circuit is 120 V RMS per phase, 60 Hz, R=10 Ω and L=20 mH. A healthy
   phase current is 9.5817 A RMS, lagging voltage by ~37°.
2. The generator reduces phase A voltage to 65% at 0.25 s. The physical
   input is now 78 V RMS; the steady altered current is ~6.23 A RMS.
3. The discrete RL equation integrates voltage and previous current,
   preserving current continuity across the change.
4. A ±300 V sensor scales physical voltage by 0.0055, adds a 1.65 V bias,
   then quantizes onto 4,096 endpoint codes at 12 bits. Reconstruction is
   from code, nominal gain and bias.
5. The independent monitor receives reconstructed voltage/current;
   it does not know the injected sag label.
6. Every 8.33 ms the monitor calculates a trailing 256-sample RMS.
   A sag enters below 108 V, requires two qualifying windows, and
   confirms at approximately 0.2667 s (16.7 ms latency).
7. The source recovers at 0.75 s; hysteresis and persistence determine
   event recovery. The dashboard displays the voltage trace and records
   measured extreme, timing, and recovery.
8. SQLite stores run metadata separately from detected events. The
   verification module compares the record with the isolated ground truth.

## Interview questions

**Why three phases?** Balanced sinusoidal phase voltages and currents
are separated by 120°. The phase currents sum to zero in a balanced
wye load. Their total instantaneous power is constant, unlike each
individual phase power.

**Why use phasors and a differential equation?** Phasor impedance gives
a steady sinusoidal analytical reference. A differential equation
captures changes in stored magnetic energy and current continuity.

**Why first-order hold rather than Euler?** It integrates the RL
equation exactly for linearly interpolated voltage; there is still
sampling approximation error. Compare against the steady solution
and independent exponential step response.

**How do you calculate reactive power under distortion?** Use fundamental
RMS phasors and imag(V1 conj(I1)) for Q1. True PF uses actual RMS and
average instantaneous power; displacement PF is the fundamental angle.
Do not apply balanced P/Q/S identities indiscriminately.

**Why 15,360 Hz?** It provides 256 samples per nominal 60 Hz period,
allowing coherent windows for the default model. Nyquist frequency
is 7,680 Hz. It is an educational design choice, not a measured
hardware constraint.

**Why one cycle RMS?** Gives an amplitude estimate over a period while
limiting latency. Half-cycle hops increase update rate. A shorter
window would be less stable; longer persistence can miss short faults.

**What is spectral leakage?** Finite data windows spread energy away
from an off-bin frequency. Hann windowing reduces distant sidelobes
but broadens the main lobe. Amplitude compensation and frequency-tracked
harmonic fitting address different problems.

**Why is fft bin spacing not the same as frequency estimation error?**
FFT spacing is fs/N. A crossing/interpolated or fitted model can estimate
frequencies between bins under appropriate assumptions; this is not
an assertion of unlimited physical resolution.

**What is symmetrical component analysis?** Decompose three phasors
into positive, negative and zero-sequence sets using a complex 120°
rotation. Negative/positive ratio measures imbalance. Negative sequence
can contribute to counter-rotating fields and heating in motors.

**Why use ADC simulation?** The detector should process measured
rather than perfect simulated waveforms. Noise, clipping, gain
errors and quantization affect measurements; a high bit count alone
cannot fix saturation or calibration errors.

**What does 80.1% strict recall mean?** 632 of the 789 injected events
met pre-defined type, phase and timing match criteria. The binary
alarm accuracy is 87.4%, and first-label accuracy is 72.2%; they are
different metrics with different definitions.

**Why 0 false positives yet low strict alert precision?** No alarm in the
211 healthy evaluation cases. Disturbed cases can contain extra alerts
due to transitions or physical secondary symptoms. The strict one-to-one
evaluation counts these as unmatched; it does not prove every extra was
physically wrong.

**What would you improve?** Study transition classification and
imbalance gating, add event grouping and a more robust frequency
tracker, calibrate on a development split, then report a fresh
untouched evaluation. Extend electrical and instrument physics as
needed. Do not optimize on the held-out results and claim they remain fresh.

## Resume bullets (choose 3)

- Developed a Python-based three-phase power quality monitor modelling 120/208 V,
  60 Hz RL loads and eight configurable electrical disturbances.
- Implemented a first-order-hold RL solver and sample-based electrical/DSP
  measurements, validating default current and active power within ~0.005%
  of independent analytical calculations.
- Evaluated frozen detection thresholds on 1,000 randomized synthetic scenarios,
  achieving 87.4% binary alarm accuracy and 80.1% strict event recall at 36.7 ms
  mean matched detection latency.
- Integrated configurable 8–16-bit ADC simulation, harmonic and symmetrical
  component analysis, a Streamlit dashboard, SQLite event logging and Excel/CSV
  reporting with automated regression tests.

Use the measured qualifiers; do not substitute protection relay, field-tested,
standards-compliant, or real-time hardware claims.
