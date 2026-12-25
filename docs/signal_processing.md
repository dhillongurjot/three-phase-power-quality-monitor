# Disturbance modelling and digital signal processing

## Run from the existing project root

Install the dependencies from requirements.txt and activate the virtual environment.

    python -m pytest -v
    python demo_disturbances.py --all --csv
    python demo_disturbances.py --event sag --plot --csv
    python demo_disturbances.py --event harmonics --plot
    python demo_disturbances.py --event frequency --plot
    python demo_disturbances.py --event sag --phases AC --magnitude 0.7 --start-s 0.2 --end-s 0.6 --plot
    python demo_disturbances.py --event harmonics --harmonic-order 11 --max-harmonic 15 --magnitude 0.12 --plot

Plots and CSV event records are written under data/ (already gitignored).
Each CLI scenario selects one disturbance per 1-second record, or none.
The simulation permits a different duration through SystemConfig.

## Physical model and examples

Class | Phase | Magnitude | Meaning
---|---|---:|---
sag | A | 0.65 | 65% retained source voltage
swell | B | 1.25 | 125% retained source voltage
interruption | ABC | 0 | all source voltages temporarily zero
overcurrent | C | 0.30 | 30% retained resistance in the branch
phase_loss | A | 0 | collapsed source voltage on selected phases
imbalance | B | 0.92 | modest amplitude asymmetry
harmonics | A | 0.15 | third harmonic RMS 15% of nominal fundamental RMS
frequency | ABC | +1.5 | positive frequency shift in Hz

All defaults start at 0.25 s and end at 0.75 s.
Amplitude changes drive a fixed RL branch. The overcurrent example switches
branch resistance and preserves inductor current across the shared boundary
sample. Frequency phase is integrated continuously: theta(t)=2*pi*(f*t+
delta_f*clip(t-start,0,duration)). Harmonics are added to the actual source
voltage, not mislabeled as sensor faults. Phase loss is a collapsed-voltage
proxy, NOT an open-conductor fault or a network short-circuit model.

## Measurement algorithm

- One nominal cycle (256 samples) RMS; six nominal cycles (1536 samples) for
  quality analysis; half-cycle hop (128 samples). RMS via prefix sums of squares.
- Frequency from interpolated positive-going zero crossings, median period
  across eligible phases. Zero voltage gives an unavailable estimate.
- FFT uses a periodic Hann window, single-sided coherent-tone RMS scaling:
  abs(rFFT(x*w)) / sum(w) * sqrt(2) for interior bins; DC and even-N Nyquist
  are not doubled or multiplied by sqrt(2).
- FFT bin width fs/N = 10 Hz for six-cycle record. Off-bin tones leak;
  use joint sin/cos least-squares fit at estimated f and integer multiples
  to obtain fundamental phasors and harmonic RMS amplitudes.
- THD = 100*sqrt(sum(Vh^2, h>=2))/V1. Undefined at zero fundamental.
- Default monitor fits orders 1..7; configurable via --max-harmonic.
- Fortescue: a=exp(j*2*pi/3), V0=(Va+Vb+Vc)/3,
  V+=(Va+a*Vb+a^2*Vc)/3, V-=(Va+a^2*Vb+a*Vc)/3.
  VUF=100*abs(V-)/abs(V+), undefined at zero positive sequence.
- Quality analysis is gated when RMS cycle amplitudes are grossly abnormal
  or nonstationary. Gaps in plots represent unavailable/gated measurements.
  This reduces false harmonic labels during step changes but can miss
  simultaneous quality disturbances. Voltage THD triggers the harmonic rule;
  current THD is measured, not independently alarmed.

## Independent detector

Only Waveforms and MonitorConfig are passed to detect().
Nominal current is a configured expected operating current, not the actual
changed load resistance. Ground truth is only for evaluation and plot shading.

Rule | Enter | Clear
---|---:|---:
Sag | <0.90 pu (>=0.10) | >=0.92 pu or loss classification
Swell | >1.10 pu | <=1.08 pu
Phase loss / interruption | <0.10 pu | >=0.12 pu
Overcurrent | >1.20 pu | <=1.15 pu
Frequency deviation | >0.50 Hz | <=0.30 Hz
Voltage THD | >5% | <=4%
Voltage VUF | >2% | <=1.5%

All values educational, not standard-defined compliance thresholds.
Two consecutive qualifying windows to activate, two clear windows to recover.
A detection timestamp is the right edge of the confirming window; estimated
start/end use the centers of first qualifying/clear windows. An estimate
can lead or lag the real edge. Missing quality data resets pending/clear counts
but does not prove recovery. Events active at the end have no estimated end.
Severity is an educational rule: high for loss/interruption or normalized
threshold deviation >=2; otherwise warning. Percent deviation is undefined
for a zero baseline and reported as blank. Interruption records max retained
phase voltage in percent of nominal (near zero indicates interruption).
A swell can also cause overcurrent, which is an independent measured symptom.
This is not a root-cause classifier.

## Actual default scenario measurements

These results exercise the ideal waveform model, without sensor errors or ADC quantization.
Default scenario measurements, event onset 0.250 s:

| Kind | Detection (s) | Extreme | Est. duration (s) |
|---|---:|---:|---:|
| sag A | 0.2667 | 78 V | 0.5083 |
| swell B | 0.2667 | 150 V | 0.5083 |
| interruption ABC | 0.2750 | 0% nominal | 0.4917 |
| overcurrent C | 0.2667 | 14.934 A | 0.5083 |
| phase loss A | 0.2750 | 0 V | 0.4917 |
| imbalance ABC | 0.3333 | 2.740% VUF | 0.4750 |
| harmonics A | 0.3000 | 15.000% THD | 0.5333 |
| frequency ABC | 0.3083 | 61.500 Hz | 0.5083 |

Healthy: no detected event. Swell additionally produced a measured overcurrent
on phase B (11.979 A, confirmed at 0.275 s). These fixed scenarios are not
an estimate of field performance, accuracy or recall on random events.
For randomized performance results, see [the verification protocol](verification.md).

## Model limitations

Single requested disturbance per record. No simultaneous independent injections,
no grid fault current calculations or physical feeder/network model. The acquisition model is documented separately.
Frequency estimator is a simple crossing estimator, not robust to all possible
harmonics, noise or DC variation. Harmonic fit assumes quasi-stationary harmonics.
A short event or boundary case may be missed because of the window and persistence.
No standards or certification claims. The integrated application adds simulated instrumentation, randomized validation, event logging, and Excel/CSV reports.
