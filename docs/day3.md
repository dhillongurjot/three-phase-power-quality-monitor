# Day 3: Simulated data acquisition, randomized verification, and dashboard

## Setup

Keep the Day 1/2 project and virtual environment. Install Day 3 dependencies:

    python -m pip install -r requirements-day3.txt
    python -m pytest -v
    python demo_day3.py --event sag --bits 12
    python -m streamlit run app.py

The dashboard opens at http://localhost:8501. Stop it using Ctrl+C.
The dashboard is configured for local-only use; no live electrical connection.
The GitHub Actions workflow now installs all Day 3 dependencies.
No physical ADC, sensor, mains connection, or FPGA is used.

## Acquisition model

For input x (V or A), sensor magnitude range ±M, reference Vref:

- Nominal attenuation G=Vref/(2M), bias B=Vref/2.
- Sensor analog voltage = B + bias_error + G*(1+gain_error)*(x+Gaussian_noise).
- Saturate to [0,Vref] and record samples outside the range as clipped.
- ADC has 2^b codes, code 0 and max code 2^b-1 represent the endpoints.
- q=round(clip(v,0,Vref)/LSB), LSB=Vref/(2^b-1).
- Reconstruct xhat=(q*LSB-B)/G; this uses nominal gain and bias, so gain
  and bias errors remain measurable.
- Input-referred LSB=2M/(2^b-1). Unclipped rounding error <= half an LSB.
  Quantization RMSE compares quantized to bounded analog inputs, while total
  RMSE compares reconstructed to ideal physical samples (includes sensor noise,
  gain/bias error and clipping).
- Default ADC 12-bit, 3.3 V; voltage ±300 V peak, current ±35 A peak;
  default Gaussian noise standard deviations 0.15 V, 0.02 A.
- No analog bandwidth, anti-aliasing transfer function, jitter or hardware calibration
  is modelled. This is ideal simultaneous sampling with mathematical quantization.

The acquisition step is between physical simulation and detection. The detector
receives only reconstructed samples and configured nominal ratings; clipping
diagnostics are separate, so a clipping-induced false alarm is possible.
The dashboard displays a clipping error warning rather than hiding it.

## Randomized evaluation protocol (frozen before evaluation)

Run:

    python -m src.monte_carlo --n 1000 --pilot 100 --paired 32 --workers 4

Use a separate output folder for new studies, e.g. --output data/new_verification.
The supplied verification/ files contain actual generated results from the
default protocol, not synthetic performance claims.

- 100 pilot scenarios (seed 20261223), thresholds inspected but not tuned.
- 1,000 held-out simulated scenarios (seed 20261224), frozen Day 2 thresholds.
- 32 independent paired ADC cases (seed 20261225) repeated at 8,10,12,16 bits,
  same underlying physics/noise seed, 128 total runs.
- Every case is 0.75 s at 15,360 Hz. 20% probability healthy, each fault 10%.
- Source amplitude 98–102% of nominal, healthy R approximately 8–13 ohms
  and L 12–25 mH, independent phase variation ±5%.
- Random event start 0.12–0.23 s, duration 0.025–0.42 s, severity spanning
  subthreshold and clearly abnormal values, affected phase, harmonic orders
  3/5/7, frequency deviations ±0.2–2.5 Hz.
- Uniformly varied ADC resolution, voltage noise 0–0.6 V, current noise
  0–0.08 A, independent sensor gain errors ±0.2%. These are educational
  distributions, not empirically measured utility fault rates.
- Expected baseline current configured from healthy circuit load and 120 V;
  monitor does not receive perturbed loads or ground-truth event fields.

### Metrics

Binary event presence: a positive case is any injected disturbance (including
subthreshold and brief cases); a positive prediction is any alarm. TP/FN and
FP/TN therefore address whether an alarm occurred, not its correctness.

Strict one-to-one matching: same event kind and phase (ABC for system rules),
detection timestamp >= true onset and <= true end + 120 ms, overlapping
estimated and true intervals. One eligible alert per case can match. Other
alerts are unmatched, including physically explainable secondary symptoms.
They should not all be interpreted as physically false alarms.

The confusion matrix uses the first detected label, or healthy when no alarm.
This is separate from strict event matching. The CSV contains all event records
as JSON for audit, first predicted label, matched detection timestamp, timing,
physical parameters, ADC parameters, and errors.

RMS MAE: physical vs acquired whole-record per-phase RMS, averaged across phases.
Frequency absolute error: first 0.1 s clean nominal window, relative to true 60 Hz.
THD MAE: same clean window, known-frequency 7th-order fit vs ideal waveform,
in percentage points; this is a controlled acquisition-error study, not
off-nominal waveform classification. Quantization errors use the full record.
Latency and duration errors are only computed on matched events (duration error
only if recovery recorded).

## Actual evaluation results

- 1,000 cases: 789 disturbed and 211 healthy.
- Binary TP=663, TN=211, FP=0, FN=126.
- Binary accuracy 87.4%, precision 100%, recall 84.03%, F1 91.32%.
- Zero alarms in the 211 healthy test records; not proof of zero population false alarms.
- Strict matches 632/789 (80.10%); 431 unmatched alerts, inclusive of secondary
  and transition symptoms. Strict alert precision 59.45%.
- First-label accuracy 72.2%.
- Matched latency mean 36.65 ms, 95th percentile 86.29 ms.
- Voltage RMS MAE 0.1160 V, current RMS MAE 0.00957 A, baseline frequency MAE
  0.00256 Hz and clean voltage THD MAE 0.03655 percentage points.
- No clipping in this study's configured range; clipping is verified by unit tests and
  the separate saturation demonstration.
- Imbalance detection is particularly limited (36/100 strict matches). Many
  mild injections are below configured VUF threshold; short windows and gates
  also cause misses. Interruption/phase loss transitions can trigger sag first.
  The full distributions include these difficult cases; no post-evaluation tuning.

Paired ADC voltage quantization RMSE (V input-referred): 8-bit 0.68747,
10-bit 0.16982, 12-bit 0.04227, 16-bit 0.002643. Paired strict recall 20/27
at each tested resolution. More bits did not improve classification in this
small paired set; threshold/window effects dominate these cases. Sensor errors
remain even as quantization improves.

## Dashboard and persistence

app.py has seven navigable pages:
- System overview: whole-record measurements, acquired waveform and sliding RMS.
- Configuration: source, load, sampling, ADC, sensor range, noise, gain and seed.
- Disturbance simulator: adjustable event interval/type/phase/magnitude;
  compare healthy reference versus acquired voltage, record runs.
- Power quality: frequency, THD, VUF, FFT, harmonics and fundamental phasors.
- Event history: SQLite run/event tables, filter and CSV export.
- Verification: stored evaluation summary, confusion matrix, per-class matches,
  latency and error distributions, paired ADC study.
- Engineering reports: initial CSV/JSON exports. Formatted Excel and full
  engineering report are Day 4.

EventLog persists one run and its events atomically. Healthy runs also persist
with zero event rows. Simulated event times use seconds within record;
record creation timestamp is actual UTC. SQLite file lives at data/events.sqlite3
and is gitignored; structured evaluation datasets are committed under verification/.

## Validation and limits

42 pytest tests passed, including the prior 30, new ADC, matching protocol,
SQLite and Streamlit AppTest coverage of all seven pages plus a simulation action.
The server launched successfully. Actual visual browser rendering could not be
inspected in the development environment; verify on the Mac.
One injected disturbance per record, no grid fault solver, no physical
instrumentation, no standard certification, no real-time electrical protection.
The results are from synthetic randomized cases, not representative of field
fault rates or evidence of utility equipment suitability.
