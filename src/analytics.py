"""Read the frozen evaluation and replay acquisition for relational analytics.

No detector changes; persisted alerts remain authoritative. The generator seed
reconstructs actual injection phases (including imbalance's ABC alarm label).
"""
from dataclasses import asdict
from pathlib import Path
import csv
import hashlib
import json
import math
import numpy as np
from threadpoolctl import threadpool_limits
from .adc import acquire
from .disturbances import simulate_scenario
from .detection import DetectedEvent
from .measurements import measure, rms, fundamental_phasors
from .monte_carlo import make_cases, expected_phase, match_event, summarize, LABELS
from .signal_processing import estimate_frequency, harmonic_analysis
from .symmetrical_components import sequence_components

TEXT = {"truth", "truth_phase", "predicted", "predicted_phase", "alerts_json"}
INT = {"case_id", "case_seed", "acquisition_seed", "harmonic_order", "bits",
       "alarm_count", "matched", "unmatched_alerts"}
MAGNITUDES = {
    "healthy": ("none", "not applicable"), "sag": ("pu", "retained voltage"),
    "swell": ("pu", "voltage multiplier"), "interruption": ("pu", "retained voltage"),
    "overcurrent": ("pu", "retained resistance"), "phase_loss": ("pu", "retained voltage"),
    "imbalance": ("pu", "retained voltage on injected phase"),
    "harmonics": ("pu", "harmonic amplitude / fundamental"),
    "frequency": ("Hz", "signed frequency shift"),
}

def read_cases(path):
    with Path(path).open(newline="") as f:
        return [{k: (v if k in TEXT else None if v == "" else
                     int(v) if k in INT else float(v)) for k,v in row.items()}
                for row in csv.DictReader(f)]

def close(actual, expected, label):
    if actual is None and expected is None:
        return
    if actual is None or expected is None or not math.isclose(actual, expected, rel_tol=1e-7, abs_tol=1e-8):
        raise ValueError(f"Reconciliation failed: {label}: {actual} != {expected}")

def validate_case(case, row):
    cfg, ev = case.system, case.event
    same = {"case_id":case.case_id,"case_seed":case.seed,
            "acquisition_seed":case.acquisition_seed,
            "truth":ev.kind if ev else "healthy",
            "truth_phase":expected_phase(ev) if ev else "",
            "bits":case.adc.bits,"harmonic_order":ev.harmonic_order if ev else None}
    for k,v in same.items():
        if row[k] != v: raise ValueError(f"Case {case.case_id}: {k} changed")
    numerical = {"source_v_rms":cfg.phase_voltage_rms[0],
        "start_s":ev.start_s if ev else None,"end_s":ev.end_s if ev else None,
        "magnitude":ev.magnitude if ev else None,
        "voltage_noise_std":case.voltage.noise_std,"current_noise_std":case.current.noise_std,
        "voltage_gain_error":case.voltage.gain_error,"current_gain_error":case.current.gain_error}
    for p, r, l in zip("abc",cfg.resistance_ohm,cfg.inductance_h):
        numerical[f"r_{p}"]=r; numerical[f"l_{p}"]=l
    for k,v in numerical.items(): close(row[k],v,f"case {case.case_id}: {k}")

def expand_case(case,row,run_id):
    validate_case(case,row)
    cfg,ev=case.system,case.event
    sid=f"{run_id}-{case.case_id:04d}"
    alerts=[DetectedEvent(**d) for d in json.loads(row["alerts_json"])]
    match=match_event(ev,alerts,cfg.duration_s)
    if len(alerts)!=row["alarm_count"] or int(match is not None)!=row["matched"]:
        raise ValueError(f"Alert reconciliation failed: {sid}")
    close(match.detected_s if match else None,row["matched_detection_s"],sid)
    if row["unmatched_alerts"]!=len(alerts)-int(match is not None):
        raise ValueError(f"Unmatched count mismatch: {sid}")
    if (alerts[0].kind if alerts else "healthy")!=row["predicted"] or (alerts[0].phase if alerts else "")!=row["predicted_phase"]:
        raise ValueError(f"First label mismatch: {sid}")
    close((match.detected_s-ev.start_s)*1000 if match else None,row["latency_ms"],sid)
    disturbance=int(ev is not None); alarm=int(bool(alerts)); matched=int(match is not None)
    tp=disturbance*alarm; tn=(1-disturbance)*(1-alarm); fp=(1-disturbance)*alarm; fn=disturbance*(1-alarm)
    noise=row["voltage_noise_std"]
    scenario=dict(run_id=run_id,scenario_id=sid,**{k:v for k,v in row.items() if k!="alerts_json"},
        injected_phase="".join("ABC"[p] for p in ev.phases) if ev else "",
        magnitude_unit=MAGNITUDES[row["truth"]][0],magnitude_meaning=MAGNITUDES[row["truth"]][1],
        injected_duration_s=ev.end_s-ev.start_s if ev else None,
        nominal_monitor_v_rms=120.,nominal_frequency_hz=cfg.frequency_hz,
        sample_rate_hz=cfg.sample_rate_hz,record_duration_s=cfg.duration_s,
        disturbance=disturbance,alarm=alarm,tp=tp,tn=tn,fp=fp,fn=fn,
        strict_miss=disturbance-matched,first_label_correct=int(row["truth"]==row["predicted"]),
        binary_outcome="TP" if tp else "TN" if tn else "FP" if fp else "FN",
        noise_band_v="0–<0.2" if noise<.2 else "0.2–<0.4" if noise<.4 else "0.4+")
    event_rows=[]
    for index,a in enumerate(alerts,1):
        event_rows.append(dict(run_id=run_id,scenario_id=sid,event_id=f"{sid}-E{index:02d}",
            expected_kind=row["truth"],expected_phase=row["truth_phase"],**asdict(a),
            strict_match=int(a is match),alert_outcome="matched" if a is match else "unmatched",
            matched_latency_ms=row["latency_ms"] if a is match else None))
    # Replay only physics/acquisition; don't replace published detection.
    ideal=simulate_scenario(cfg,ev).measured
    acq=acquire(ideal,case.adc,case.voltage,case.current,case.acquisition_seed)
    w=acq.measured
    m=measure(w,cfg.frequency_hz)
    iv,ii=rms(ideal.voltage_v),rms(ideal.current_a)
    ve=np.abs(m.phase_voltage_rms_v-iv); ie=np.abs(m.current_rms_a-ii)
    close(float(ve.mean()),row["voltage_rms_mae_v"],f"{sid} voltage RMS MAE")
    close(float(ie.mean()),row["current_rms_mae_a"],f"{sid} current RMS MAE")
    for val,key in [(acq.voltage.quantization_rmse,"voltage_quantization_rmse_v"),
                    (acq.current.quantization_rmse,"current_quantization_rmse_a"),
                    (acq.voltage.total_rmse,"voltage_total_rmse_v"),
                    (acq.current.total_rmse,"current_total_rmse_a")]:
        close(val,row[key],f"{sid} {key}")
    n=round(.1*cfg.sample_rate_hz)
    f=estimate_frequency(w.voltage_v[:n],cfg.sample_rate_hz)
    thd=harmonic_analysis(w.voltage_v[:n],cfg.sample_rate_hz,cfg.frequency_hz,7).thd_percent
    ref_thd=harmonic_analysis(ideal.voltage_v[:n],cfg.sample_rate_hz,cfg.frequency_hz,7).thd_percent
    current_thd=harmonic_analysis(w.current_a[:n],cfg.sample_rate_hz,cfg.frequency_hz,7).thd_percent
    close(abs(f-cfg.frequency_hz),row["frequency_abs_error_hz"],f"{sid} frequency error")
    close(float(np.abs(thd-ref_thd).mean()),row["thd_abs_error_pp"],f"{sid} THD error")
    vuf=sequence_components(fundamental_phasors(w.time_s,w.voltage_v,cfg.frequency_hz)).unbalance_percent
    scenario.update(measured_mean_phase_voltage_rms_v=float(m.phase_voltage_rms_v.mean()),
        measured_mean_phase_current_rms_a=float(m.current_rms_a.mean()),
        active_power_w=m.total_active_w,fundamental_reactive_var=m.total_fundamental_reactive_var,
        arithmetic_apparent_va=m.total_arithmetic_apparent_va,arithmetic_power_factor=m.arithmetic_total_pf,
        neutral_current_rms_a=m.neutral_current_rms_a,energy_kwh=float(m.energy_kwh),
        clean_frequency_hz=float(f),clean_mean_voltage_thd_pct=float(thd.mean()),
        whole_record_voltage_vuf_pct=float(vuf))
    measurements=[]
    for p,phase in enumerate("ABC"):
        nominal_i=120/abs(cfg.resistance_ohm[p]+1j*2*np.pi*cfg.frequency_hz*cfg.inductance_h[p])
        measurements.append(dict(run_id=run_id,scenario_id=sid,measurement_id=f"{sid}-{phase}",phase=phase,
            nominal_voltage_rms_v=120.,nominal_current_rms_a=float(nominal_i),
            ideal_voltage_rms_v=float(iv[p]),measured_voltage_rms_v=float(m.phase_voltage_rms_v[p]),
            voltage_abs_error_v=float(ve[p]),voltage_deviation_pct=float(100*(m.phase_voltage_rms_v[p]/120-1)),
            ideal_current_rms_a=float(ii[p]),measured_current_rms_a=float(m.current_rms_a[p]),
            current_abs_error_a=float(ie[p]),current_deviation_pct=float(100*(m.current_rms_a[p]/nominal_i-1)),
            active_power_w=float(m.active_power_w[p]),fundamental_reactive_var=float(m.fundamental_reactive_var[p]),
            apparent_power_va=float(m.apparent_power_va[p]),true_power_factor=float(m.true_power_factor[p]),
            displacement_power_factor=float(m.displacement_power_factor[p]),
            clean_voltage_thd_pct=float(thd[p]),clean_current_thd_pct=float(current_thd[p])))
    return scenario,event_rows,measurements

def write_table(path,rows):
    if not rows: raise ValueError(f"No rows for {path}")
    with path.open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)

def export(source,output):
    source,output=Path(source),Path(output)
    summary=json.loads((source/"summary.json").read_text())
    raw_path=source/"evaluation_cases.csv"
    rows=read_cases(raw_path)
    expected=summary["evaluation"]
    actual=summarize(rows)
    for key,value in actual.items():
        if isinstance(value,(int,float)) or value is None: close(value,expected[key],key)
        elif value!=expected[key]: raise ValueError(f"Summary mismatch: {key}")
    seed=summary["evaluation_seed"]
    run_id=f"evaluation-{seed}-{hashlib.sha256(raw_path.read_bytes()).hexdigest()[:12]}"
    cases=list(make_cases(len(rows),seed))
    if len({r["case_id"] for r in rows})!=len(rows) or set(r["case_id"] for r in rows)!=set(range(len(rows))):
        raise ValueError("Scenario identifiers must be complete and unique")
    scenarios=[];events=[];measurements=[]
    with threadpool_limits(limits=1):
        for r in rows:
            s,e,m=expand_case(cases[r["case_id"]],r,run_id)
            scenarios.append(s);events.extend(e);measurements.extend(m)
            if len(scenarios)%200==0: print(f"Replayed and reconciled {len(scenarios)}/{len(rows)} scenarios",flush=True)
    if len(events)!=actual["matched_events"]+actual["unmatched_alerts"] or len(measurements)!=3*len(scenarios):
        raise ValueError("Relational row counts do not reconcile")
    lat=[s["latency_ms"] for s in scenarios if s["latency_ms"] is not None]
    metrics={k:v for k,v in actual.items() if isinstance(v,(int,float)) or v is None}
    metrics.update(disturbances=actual["tp"]+actual["fn"],alerts=len(events),strict_misses=actual["tp"]+actual["fn"]-actual["matched_events"],
                   latency_max_ms=max(lat) if lat else None,latency_std_ms=float(np.std(lat,ddof=1)) if len(lat)>1 else None)
    paired=read_cases(source/"adc_comparison_cases.csv")
    paired_seed=summary["paired_seed"]
    paired_rows=[]
    for bits_summary in summary["paired_adc"]:
        bits=bits_summary["bits"]
        group=[r for r in paired if r["bits"]==bits]
        for k,v in summarize(group).items():
            if isinstance(v,(int,float)) or v is None: close(v,bits_summary[k],f"paired {bits}: {k}")
            elif v!=bits_summary[k]: raise ValueError(f"Paired summary mismatch: {bits}: {k}")
    for r in paired:
        pid=f"paired-{paired_seed}-{r['case_id']:04d}"
        paired_rows.append(dict(paired_case_id=pid,paired_row_id=f"{pid}-{r['bits']}",
            **{k:v for k,v in r.items() if k!="alerts_json"},
            disturbance=int(r["truth"]!="healthy"),alarm=int(r["alarm_count"]>0)))
    if len({r["paired_row_id"] for r in paired_rows})!=len(paired_rows):
        raise ValueError("Duplicate paired ADC row")
    output.mkdir(parents=True,exist_ok=True)
    write_table(output/"scenarios.csv",scenarios)
    write_table(output/"events.csv",events)
    write_table(output/"measurements.csv",measurements)
    write_table(output/"disturbance_types.csv",[dict(disturbance_type=k,magnitude_unit=MAGNITUDES[k][0],magnitude_meaning=MAGNITUDES[k][1]) for k in LABELS])
    write_table(output/"adc_paired.csv",paired_rows)
    write_table(output/"verification_summary.csv",[dict(run_id=run_id,metric=k,value=v) for k,v in metrics.items()])
    metadata=dict(run_id=run_id,source_sha256=hashlib.sha256(raw_path.read_bytes()).hexdigest(),
                  evaluation_seed=seed,scenario_rows=len(scenarios),event_rows=len(events),
                  measurement_rows=len(measurements),paired_adc_rows=len(paired_rows),scope="Simulated held-out evaluation main tables; separate paired ADC table; no pilot rows",
                  replay="Electrical measurements replayed against frozen RMS, frequency, THD and acquisition error metrics; alerts preserved")
    (output/"manifest.json").write_text(json.dumps(metadata,indent=2)+"\n")
    return metadata,metrics
