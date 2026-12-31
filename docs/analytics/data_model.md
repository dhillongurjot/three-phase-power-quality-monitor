# Engineering analytics data model

## Scope and reproduction

All data are simulated. The original held-out evaluation is the source of
truth: `verification/evaluation_cases.csv` and `verification/summary.json`.
The exporter regenerates the original cases using their recorded evaluation
seed, checks every configuration and random seed against the CSV, replays the
physical and acquisition models, compares acquisition errors to the frozen
benchmark, and preserves the recorded detector alerts. It does not retune or
rerun the detector. A changed generator or source file fails reconciliation
rather than silently regenerating a different experiment.

```sh
python scripts/export_analytics.py
python -m pytest -q
```

Outputs default to `analytics/datasets/`. For a new compatible evaluation use
`--source PATH --output PATH`; the original verification files are read only.
A different experiment may require changes to the fixed-benchmark regression
test; the export itself checks its own source summary.

## Grain and relationships

| Table | Grain | Primary key | Rows (frozen experiment) |
|---|---|---|---:|
| scenarios.csv | One held-out evaluation simulation | scenario_id | 1,000 |
| events.csv | One actual detector alert | event_id | 1,063 |
| measurements.csv | One phase of one scenario | measurement_id | 3,000 |
| disturbance_types.csv | One expected class | disturbance_type | 9 |
| verification_summary.csv | One reference metric per run | run_id + metric | 33 |
| adc_paired.csv | One resolution for one paired test case | paired_row_id | 128 |
| manifest.json | Export identity, source hash and record counts | run_id | 1 export |

Build single-direction one-to-many relationships:
`disturbance_types.disturbance_type -> scenarios.truth`,
`scenarios.scenario_id -> events.scenario_id`, and
`scenarios.scenario_id -> measurements.scenario_id`.
Use the scenarios table for all detection counts and scenario-level totals.
Do not join events and measurements into one flat table: each alert would
be duplicated for its three phase records. Keep the paired ADC study
separate; each paired_case_id appears four times (8, 10, 12, 16 bits).
Keep verification_summary disconnected for reference reconciliation only.

## Data dictionary

Field names identify units where applicable. pu denotes a per-unit ratio;
percent is 0–100, ratios/flags are 0–1, pp is percentage points. Blank cells
mean not applicable or unavailable, never a measured zero.

### scenarios.csv

- run_id: deterministic experiment identifier including evaluation seed and
  source CSV hash (not a SQLite dashboard run ID).
- scenario_id: unique key; case_id: original integer case number.
- case_seed, acquisition_seed: reproducible scenario/noise seeds.
- truth, predicted: injected class and first detected label, respectively;
  predicted=healthy means no alert (not necessarily actually healthy).
- truth_phase: evaluation matching phase; injected_phase: physical phase
  selected by the generator. For imbalance, truth_phase=ABC but injection
  is one phase. predicted_phase: first alert phase.
- source_v_rms: configured undisturbed source RMS voltage (V, randomized
  about 120); nominal_monitor_v_rms: detector reference 120 V.
- r_a/r_b/r_c (ohms), l_a/l_b/l_c (H): original pre-disturbance load values.
- start_s, end_s, injected_duration_s: injected disturbance timing (seconds).
- magnitude, magnitude_unit, magnitude_meaning: actual injection parameter,
  not a universal physical severity score. Retained voltage/resistance
  ratios, harmonic amplitude ratio or signed frequency shift depend on class.
  No global severity bin is assigned because these magnitudes are incomparable.
- harmonic_order: injected harmonic order; for other disturbances this is a
  generator default, not a measured harmonic. bits: ADC resolution.
- voltage_noise_std (V), current_noise_std (A): input-referred noise standard
  deviations; voltage_gain_error/current_gain_error: signed ratios.
- noise_band_v: descriptive voltage sensor noise bands [0,0.2), [0.2,0.4),
  [0.4,+infinity) V; not utility protection limits.
- disturbance, alarm: truth/prediction presence flags.
- tp, tn, fp, fn, binary_outcome: scenario-level binary outcome (exactly one).
- alarm_count: number of alert rows. matched: strict one-to-one hit (0/1);
  unmatched_alerts: alarm_count minus matched; strict_miss: disturbance
  minus matched. first_label_correct: agreement of first label and truth.
- matched_detection_s, latency_ms: matched alert timing, otherwise blank.
  duration_error_ms: estimated minus true duration, only if matched/recovered.
- voltage_rms_mae_v, current_rms_mae_a: mean of three phase absolute errors
  between acquired and ideal whole-record RMS, not deviation from nominal.
- frequency_abs_error_hz: absolute frequency error in the first clean 0.1 s.
  thd_abs_error_pp: mean phase absolute THD error in same clean window.
- voltage/current_quantization_rmse_v/a: quantization-only deviation;
  voltage/current_total_rmse_v/a: full reconstruction error; clip_pct:
  percentage of samples clipped; all original benchmark definitions.
- nominal_frequency_hz, sample_rate_hz, record_duration_s: replay settings.
- measured_mean_phase_voltage_rms_v, measured_mean_phase_current_rms_a:
  average across three phases of full-record RMS (not line-to-line).
- active_power_w, fundamental_reactive_var, arithmetic_apparent_va,
  arithmetic_power_factor, neutral_current_rms_a, energy_kwh: whole-record
  metrics from acquired samples. Q1 uses nominal-frequency fit; S is
  arithmetic sum of phase VA rather than vector sum.
- clean_frequency_hz, clean_mean_voltage_thd_pct: clean first six cycles
  only (0.1 s); not during-disturbance extrema.
- whole_record_voltage_vuf_pct: nominal-frequency negative/positive voltage
  sequence ratio over entire record. Not instantaneous VUF during a fault;
  interpret cautiously when frequency shifts or the signal is nonstationary.

### events.csv

- run_id, scenario_id, event_id: export/run linkage and unique alert key.
- expected_kind/expected_phase: scenario ground truth; kind/phase: detected
  alert class and phase. Multiple alerts per scenario are legitimate.
- detected_s, estimated_start_s, estimated_end_s, duration_s: estimated
  event timing (seconds); blank estimated end means active at record end.
- extreme_value, nominal_value, unit: detector-specific measurement and
  reference; do not aggregate values across different units.
- deviation_percent: deviation from nominal when defined; blank otherwise.
- severity: detector rule warning/high, not a common injected severity.
- recovery_status: recovered/active at record end as recorded by detector.
- strict_match, alert_outcome, matched_latency_ms: one matched alert at most
  per disrupted scenario, other alerts unmatched; latency only on match.
  An unmatched alert may be a legitimate secondary effect rather than a
  physically false alarm.

### measurements.csv

- run_id, scenario_id, measurement_id, phase: IDs and A/B/C.
- nominal_voltage_rms_v, nominal_current_rms_a: configured detector references;
  current reference uses nominal voltage and pre-disturbance load impedance.
- ideal_voltage_rms_v, ideal_current_rms_a: pre-ADC whole-record RMS; includes
  injected disturbance, not necessarily nominal.
- measured_voltage_rms_v, measured_current_rms_a: acquired whole-record RMS.
- voltage_abs_error_v, current_abs_error_a: |measured - ideal|.
- voltage_deviation_pct, current_deviation_pct: 100*(measured/nominal-1).
- active_power_w, fundamental_reactive_var, apparent_power_va,
  true_power_factor, displacement_power_factor: per-phase whole-record
  sample-based measures; fundamental fit uses nominal frequency.
- clean_voltage_thd_pct, clean_current_thd_pct: first six cycles only, orders
  2–7 relative to fundamental; not event-window THD.

### disturbance_types.csv
disturbance_type is the class key; magnitude_unit/magnitude_meaning describe
the injected parameter. See src/disturbances.py for exact source model.

### verification_summary.csv
run_id, metric, value: Python reference numbers for reconciliation (counts,
ratios, latency in ms, errors in named units). Do not sum heterogeneous metrics.

### adc_paired.csv
paired_case_id identifies a common physical case; paired_row_id uniquely
identifies case + ADC bits. The remaining columns retain the original benchmark
scenario fields, excluding nested alert JSON. disturbance/alarm are binary flags.
Use the paired study independently to compare acquisition error per resolution,
not to inflate the main 1,000-scenario evaluation.

## Reconciliation targets

- 1,000 scenarios: 789 disturbed, 211 healthy.
- Binary TP=663, TN=211, FP=0, FN=126; precision=100%, recall=84.0304%,
  F1=91.3223%, false alarm rate=0/211.
- Strict matches=632; strict misses=157; unmatched alerts=431;
  strict recall=632/789=80.1014%; strict alert precision=632/1063=59.4544%.
- Mean matched latency=36.6525 ms; P95=86.2857 ms; maximum=116.1891 ms.
- Mean per-scenario voltage RMS MAE=0.116038 V; current RMS MAE=0.0095697 A.

All reference metrics are synthetic. The healthy-case false alarm count does
not establish a zero population false alarm probability. No measurement-error
or monitoring threshold in this project is a utility compliance specification.
