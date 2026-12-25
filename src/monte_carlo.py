"""Reproducible randomized validation. Frozen thresholds; separate pilot/evaluation."""
from dataclasses import dataclass, replace, asdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import argparse
import csv
import json
import numpy as np
from threadpoolctl import threadpool_limits
from .config import SystemConfig
from .disturbances import Disturbance, KINDS, simulate_scenario
from .adc import ADCConfig, SensorConfig, acquire
from .detection import detect
from .pipeline import monitor_for
from .signal_processing import estimate_frequency, harmonic_analysis
from .measurements import rms

LABELS=("healthy",)+KINDS
GLOBAL={"interruption","imbalance","frequency"}

@dataclass(frozen=True)
class Case:
    case_id: int
    seed: int
    system: SystemConfig
    event: Disturbance|None
    adc: ADCConfig
    voltage: SensorConfig
    current: SensorConfig
    acquisition_seed: int

def make_cases(n:int, seed:int):
    if n<1:
        raise ValueError("Positive scenario count required")
    master=np.random.SeedSequence(seed)
    for index,child in enumerate(master.spawn(n)):
        rng=np.random.default_rng(child)
        kind=str(rng.choice(LABELS,p=[.2]+[.1]*8))
        voltage=120*float(rng.uniform(.98,1.02))
        r=float(rng.uniform(8,13)); l=float(rng.uniform(.012,.025))
        system=SystemConfig(phase_voltage_rms=(voltage,)*3,
             resistance_ohm=tuple(r*rng.uniform(.95,1.05,3)),
             inductance_h=tuple(l*rng.uniform(.95,1.05,3)),duration_s=.75)
        event=None
        if kind!="healthy":
            start=float(rng.uniform(.12,.23)); duration=float(rng.uniform(.025,.42))
            phase=(int(rng.integers(0,3)),)
            if kind in ("interruption","frequency"): phase=(0,1,2)
            magnitude={
              "sag":rng.uniform(.25,.96),"swell":rng.uniform(1.04,1.35),
              "interruption":0,"phase_loss":0,"imbalance":rng.uniform(.90,.99),
              "overcurrent":rng.uniform(.18,.85),"harmonics":rng.uniform(.025,.20),
              "frequency":rng.choice([-1,1])*rng.uniform(.2,2.5),
            }[kind]
            event=Disturbance(kind,start,start+duration,phase,float(magnitude),
                              int(rng.choice([3,5,7])) if kind=="harmonics" else 3)
        yield Case(index,int(child.generate_state(1)[0]),system,event,
             ADCConfig(int(rng.choice([8,10,12,16]))),
             SensorConfig(300.,float(rng.uniform(0,.6)),float(rng.uniform(-.002,.002))),
             SensorConfig(35.,float(rng.uniform(0,.08)),float(rng.uniform(-.002,.002))),
             int(rng.integers(0,2**32)))

def expected_phase(event):
    return "ABC" if event.kind in GLOBAL else "".join("ABC"[p] for p in event.phases)

def match_event(event,events,record_end,tolerance=.12):
    """Require correct label+phase, causal detection within event+120 ms,
    and overlapping estimated interval. Return first eligible match, at most one."""
    if event is None: return None
    for e in events:
        end=record_end if e.estimated_end_s is None else e.estimated_end_s
        if (e.kind==event.kind and e.phase==expected_phase(event)
            and event.start_s<=e.detected_s<=event.end_s+tolerance
            and e.estimated_start_s<event.end_s and end>event.start_s):
            return e
    return None

def evaluate_case(case:Case):
    cfg=case.system; event=case.event
    raw=simulate_scenario(cfg,event).measured
    acq=acquire(raw,case.adc,case.voltage,case.current,case.acquisition_seed)
    # The instrument is configured for 120 V and its known pre-disturbance RL load.
    monitor=monitor_for(replace(cfg,phase_voltage_rms=(120.,)*3))
    detected=detect(acq.measured,monitor).events
    hit=match_event(event,detected,cfg.duration_s)
    kind=event.kind if event else "healthy"
    first=detected[0] if detected else None
    # Measurement study: paired raw/reconstructed whole-record RMS;
    # frequency/THD on clean first 6 cycles (all injected events start later).
    n=round(.1*cfg.sample_rate_hz)
    v=acq.measured.voltage_v[:n]; ref=raw.voltage_v[:n]
    f=estimate_frequency(v,cfg.sample_rate_hz)
    thd=harmonic_analysis(v,cfg.sample_rate_hz,cfg.frequency_hz,7).thd_percent
    thd_ref=harmonic_analysis(ref,cfg.sample_rate_hz,cfg.frequency_hz,7).thd_percent
    # Known nominal frequency only for this controlled acquisition-error test.
    return dict(case_id=case.case_id,case_seed=case.seed,acquisition_seed=case.acquisition_seed,
        truth=kind,truth_phase=expected_phase(event) if event else "",
        source_v_rms=cfg.phase_voltage_rms[0],
        r_a=cfg.resistance_ohm[0],r_b=cfg.resistance_ohm[1],r_c=cfg.resistance_ohm[2],
        l_a=cfg.inductance_h[0],l_b=cfg.inductance_h[1],l_c=cfg.inductance_h[2],
        start_s=event.start_s if event else None,end_s=event.end_s if event else None,
        magnitude=event.magnitude if event else None,harmonic_order=event.harmonic_order if event else None,
        bits=case.adc.bits,voltage_noise_std=case.voltage.noise_std,current_noise_std=case.current.noise_std,
        voltage_gain_error=case.voltage.gain_error,current_gain_error=case.current.gain_error,
        predicted=first.kind if first else "healthy",predicted_phase=first.phase if first else "",
        alarm_count=len(detected),matched=int(hit is not None),
        alerts_json=json.dumps([asdict(e) for e in detected],allow_nan=False),
        matched_detection_s=hit.detected_s if hit else None,
        unmatched_alerts=len(detected)-int(hit is not None),
        latency_ms=(hit.detected_s-event.start_s)*1000 if hit else None,
        duration_error_ms=(hit.duration_s-(event.end_s-event.start_s))*1000 if hit and hit.estimated_end_s is not None else None,
        voltage_rms_mae_v=float(np.mean(np.abs(rms(acq.measured.voltage_v)-rms(raw.voltage_v)))),
        current_rms_mae_a=float(np.mean(np.abs(rms(acq.measured.current_a)-rms(raw.current_a)))),
        frequency_abs_error_hz=abs(f-cfg.frequency_hz) if np.isfinite(f) else None,
        thd_abs_error_pp=float(np.mean(np.abs(thd-thd_ref))),
        voltage_quantization_rmse_v=acq.voltage.quantization_rmse,current_quantization_rmse_a=acq.current.quantization_rmse,
        voltage_total_rmse_v=acq.voltage.total_rmse,current_total_rmse_a=acq.current.total_rmse,
        voltage_clip_pct=acq.voltage.clipping_percent,current_clip_pct=acq.current.clipping_percent)

def ratio(a,b): return a/b if b else None

def average(rows,field):
    x=[r[field] for r in rows if r[field] is not None and np.isfinite(r[field])]
    return float(np.mean(x)) if x else None

def summarize(rows):
    # Binary alarm presence is distinct from correct type/phase/time.
    tp=sum(r["truth"]!="healthy" and r["alarm_count"]>0 for r in rows)
    tn=sum(r["truth"]=="healthy" and r["alarm_count"]==0 for r in rows)
    fp=sum(r["truth"]=="healthy" and r["alarm_count"]>0 for r in rows)
    fn=sum(r["truth"]!="healthy" and r["alarm_count"]==0 for r in rows)
    precision=ratio(tp,tp+fp); recall=ratio(tp,tp+fn)
    matched=sum(r["matched"] for r in rows); unmatched=sum(r["unmatched_alerts"] for r in rows)
    matrix=[[sum(r["truth"]==a and r["predicted"]==b for r in rows) for b in LABELS] for a in LABELS]
    lat=[r["latency_ms"] for r in rows if r["latency_ms"] is not None]
    fields=("voltage_rms_mae_v","current_rms_mae_a","frequency_abs_error_hz","thd_abs_error_pp",
            "voltage_quantization_rmse_v","current_quantization_rmse_a","voltage_total_rmse_v","current_total_rmse_a",
            "voltage_clip_pct","current_clip_pct")
    return dict(n=len(rows),tp=tp,tn=tn,fp=fp,fn=fn,precision=precision,recall=recall,
         f1=ratio(2*tp,2*tp+fp+fn),false_alarm_rate=ratio(fp,fp+tn),missed_detection_rate=ratio(fn,tp+fn),
         accuracy=ratio(tp+tn,len(rows)),matched_events=matched,unmatched_alerts=unmatched,
         strict_recall=ratio(matched,tp+fn),strict_alert_precision=ratio(matched,matched+unmatched),
         first_label_accuracy=ratio(sum(r["truth"]==r["predicted"] for r in rows),len(rows)),
         latency_mean_ms=float(np.mean(lat)) if lat else None,
         latency_p95_ms=float(np.percentile(lat,95)) if lat else None,
         per_kind=[dict(kind=k,n=sum(r["truth"]==k for r in rows),
            matched=sum(r["matched"] for r in rows if r["truth"]==k),
            first_label_correct=sum(r["truth"]==k and r["predicted"]==k for r in rows)) for k in LABELS],
         labels=list(LABELS),confusion_matrix=matrix,**{f:average(rows,f) for f in fields})

def _init_worker():
    # A fit is tiny; prevent each worker spawning many BLAS threads.
    global BLAS_LIMIT
    BLAS_LIMIT=threadpool_limits(limits=1)

def evaluate(cases,workers=1):
    if workers<1: raise ValueError("Workers must be >=1")
    if workers==1:
        with threadpool_limits(limits=1):
            return [evaluate_case(c) for c in cases]
    with ProcessPoolExecutor(max_workers=workers,initializer=_init_worker) as pool:
        return list(pool.map(evaluate_case,cases,chunksize=4))

def write_csv(path,rows):
    with path.open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader();w.writerows(rows)

def experiment(output:Path,n=1000,pilot_n=100,paired_n=32,workers=1,
               seed=20261224,pilot_seed=20261223,paired_seed=20261225):
    if len({seed,pilot_seed,paired_seed})!=3:
        raise ValueError("Pilot, evaluation and paired seeds must differ")
    output.mkdir(parents=True,exist_ok=True)
    print(f"Pilot: {pilot_n} scenarios, seed {pilot_seed}",flush=True)
    pilot=evaluate(list(make_cases(pilot_n,pilot_seed)),workers)
    write_csv(output/"pilot_cases.csv",pilot)
    print("Pilot complete; thresholds unchanged.",flush=True)
    print(f"Evaluation: {n} scenarios, seed {seed}",flush=True)
    test=evaluate(list(make_cases(n,seed)),workers)
    write_csv(output/"evaluation_cases.csv",test)
    print("Evaluation complete.",flush=True)
    base=list(make_cases(paired_n,paired_seed))
    print(f"Paired ADC comparison: {paired_n} cases x 4 resolutions",flush=True)
    paired=evaluate([replace(c,adc=ADCConfig(bits)) for bits in (8,10,12,16) for c in base],workers)
    write_csv(output/"adc_comparison_cases.csv",paired)
    comparisons=[dict(bits=b,**summarize([r for r in paired if r["bits"]==b])) for b in (8,10,12,16)]
    summary=dict(protocol="v1 frozen detector thresholds",evaluation_seed=seed,pilot_seed=pilot_seed,
                 paired_seed=paired_seed,pilot=summarize(pilot),evaluation=summarize(test),paired_adc=comparisons)
    (output/"summary.json").write_text(json.dumps(summary,indent=2,allow_nan=False))
    print(json.dumps({k:v for k,v in summary["evaluation"].items() if k not in ("per_kind","labels","confusion_matrix")},indent=2),flush=True)
    return summary

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--n",type=int,default=1000);p.add_argument("--pilot",type=int,default=100)
    p.add_argument("--paired",type=int,default=32);p.add_argument("--workers",type=int,default=4)
    p.add_argument("--output",type=Path,default=Path("verification"))
    p.add_argument("--seed",type=int,default=20261224)
    args=p.parse_args()
    experiment(args.output,args.n,args.pilot,args.paired,args.workers,args.seed)

if __name__=="__main__": main()
