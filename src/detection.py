"""Windowed, measurement-only detector with educational thresholds."""
from dataclasses import dataclass
import numpy as np
from .power_system import Waveforms
from .signal_processing import sliding_rms, estimate_frequency, harmonic_analysis
from .symmetrical_components import sequence_components

@dataclass(frozen=True)
class MonitorConfig:
    sample_rate_hz: int = 15360
    nominal_frequency_hz: float = 60.
    nominal_voltage_v: tuple = (120.,120.,120.)
    nominal_current_a: tuple = (9.58165,9.58165,9.58165)
    rms_cycles: int = 1
    quality_cycles: int = 6
    hop_cycles: float = .5
    persistence: int = 2
    recovery_frames: int = 2
    sag_enter: float = .90
    sag_exit: float = .92
    swell_enter: float = 1.10
    swell_exit: float = 1.08
    loss_enter: float = .10
    loss_exit: float = .12
    overcurrent_enter: float = 1.20
    overcurrent_exit: float = 1.15
    frequency_enter_hz: float = .50
    frequency_exit_hz: float = .30
    thd_enter_percent: float = 5.
    thd_exit_percent: float = 4.
    unbalance_enter_percent: float = 2.
    unbalance_exit_percent: float = 1.5
    max_harmonic: int = 7
    stability_span_pu: float = .12

    def __post_init__(self):
        if (type(self.sample_rate_hz) is not int or not np.isfinite(self.nominal_frequency_hz)
            or not 0<self.nominal_frequency_hz<self.sample_rate_hz/2):
            raise ValueError("Invalid sample rate or nominal frequency")
        for x in (self.nominal_voltage_v,self.nominal_current_a):
            if len(x)!=3 or any(not np.isfinite(v) or v<=0 for v in x):
                raise ValueError("Nominal ratings require three positive values")
        if any(type(x) is not int or x<1 for x in (self.rms_cycles,self.quality_cycles,self.persistence,self.recovery_frames)):
            raise ValueError("Cycle and persistence counts must be positive integers")
        if not np.isfinite(self.hop_cycles) or self.hop_cycles<=0 or self.quality_cycles<3 or self.quality_cycles<self.rms_cycles:
            raise ValueError("Quality window requires at least three cycles and must cover RMS window")
        if type(self.max_harmonic) is not int or not 2<=self.max_harmonic<self.sample_rate_hz/(3*self.nominal_frequency_hz):
            raise ValueError("Invalid maximum harmonic for frequency search band")
        if not (0<self.loss_enter<self.loss_exit<self.sag_enter<self.sag_exit<1<self.swell_exit<self.swell_enter
                and 1<self.overcurrent_exit<self.overcurrent_enter):
            raise ValueError("Invalid voltage/current hysteresis")
        for lo,hi in ((self.frequency_exit_hz,self.frequency_enter_hz),(self.thd_exit_percent,self.thd_enter_percent),
                      (self.unbalance_exit_percent,self.unbalance_enter_percent)):
            if not 0<lo<hi or not np.isfinite(hi):
                raise ValueError("Invalid quality hysteresis")
        if not np.isfinite(self.stability_span_pu) or self.stability_span_pu<=0:
            raise ValueError("Invalid stability gate")

@dataclass(frozen=True)
class DetectedEvent:
    kind: str
    phase: str
    detected_s: float
    estimated_start_s: float
    estimated_end_s: float | None
    duration_s: float
    extreme_value: float
    nominal_value: float
    unit: str
    deviation_percent: float | None
    severity: str
    recovery_status: str

@dataclass(frozen=True)
class DetectionResult:
    events: tuple[DetectedEvent,...]
    rms_time_s: np.ndarray
    voltage_rms_v: np.ndarray
    current_rms_a: np.ndarray
    quality_time_s: np.ndarray
    frequency_hz: np.ndarray
    voltage_thd_percent: np.ndarray
    current_thd_percent: np.ndarray
    voltage_unbalance_percent: np.ndarray

@dataclass(frozen=True)
class Rule:
    kind: str
    phase: str
    value: float
    nominal: float
    unit: str
    enter: bool
    stay: bool
    score: float
    center: float
    end: float

class EventTracker:
    """Two-state tracker per measurement rule, with enter and clear persistence."""
    def __init__(self,cfg):
        self.cfg=cfg
        self.pending={}
        self.active={}
        self.finished=[]

    def _record(self,key,state,end,final_time):
        first,extreme,detected,_,_=state
        duration=max(0,(end if end is not None else final_time)-first.center)
        deviation=100*(extreme.value-first.nominal)/first.nominal if first.nominal else None
        # Transparent educational severity based on ratio to entry threshold.
        severity="high" if extreme.score>=2 or first.kind in ("interruption","phase_loss") else "warning"
        self.finished.append(DetectedEvent(first.kind,first.phase,detected,first.center,end,duration,
                             extreme.value,first.nominal,first.unit,deviation,severity,
                             "recovered" if end is not None else "active_at_end"))

    def update(self,rule):
        key=(rule.kind,rule.phase)
        if key in self.active:
            first,extreme,detected,clears,clear_start=self.active[key]
            if rule.stay:
                if rule.score>extreme.score:
                    extreme=rule
                self.active[key]=(first,extreme,detected,0,None)
            else:
                clears+=1
                if clear_start is None:
                    clear_start=rule.center
                state=(first,extreme,detected,clears,clear_start)
                if clears>=self.cfg.recovery_frames:
                    self._record(key,state,clear_start,rule.end)
                    del self.active[key]
                else:
                    self.active[key]=state
        elif rule.enter:
            count,first,extreme=self.pending.get(key,(0,rule,rule))
            count+=1
            if rule.score>extreme.score:
                extreme=rule
            if count>=self.cfg.persistence:
                self.active[key]=(first,extreme,rule.end,0,None)
                self.pending.pop(key,None)
            else:
                self.pending[key]=(count,first,extreme)
        else:
            self.pending.pop(key,None)

    def unknown(self,kind,phase):
        """Missing quality data is not evidence of recovery."""
        key=(kind,phase)
        self.pending.pop(key,None)
        if key in self.active:
            first,extreme,detected,_,_=self.active[key]
            self.active[key]=(first,extreme,detected,0,None)

    def finish(self,final_time):
        for key,state in self.active.items():
            self._record(key,state,None,final_time)
        return tuple(sorted(self.finished,key=lambda e:(e.detected_s,e.kind,e.phase)))

def detect(waves: Waveforms, cfg: MonitorConfig = MonitorConfig()) -> DetectionResult:
    """Only measured samples and fixed monitor configuration cross this interface.

    RMS windows are trailing and timestamped at the exclusive right edge.
    Long-window quality rules are gated during gross amplitude disturbances and
    nonstationary windows to avoid calling transient spectral leakage harmonics.
    """
    t=np.asarray(waves.time_s)
    v=np.asarray(waves.voltage_v)
    i=np.asarray(waves.current_a)
    fs=cfg.sample_rate_hz
    if (t.ndim!=1 or len(t)<4 or v.shape!=(len(t),3) or i.shape!=v.shape or
        not np.all(np.isfinite(t)) or not np.all(np.isfinite(v)) or not np.all(np.isfinite(i))
        or not np.allclose(np.diff(t),1/fs,rtol=1e-7,atol=1e-12)):
        raise ValueError("Expected finite ABC waveforms and matching uniform timestamps")
    ncycle=round(fs/cfg.nominal_frequency_hz)
    fast=ncycle*cfg.rms_cycles
    slow=ncycle*cfg.quality_cycles
    hop=max(1,round(ncycle*cfg.hop_cycles))
    if len(t)<slow:
        raise ValueError("Record shorter than quality window")
    ends,vr=sliding_rms(v,fast,hop)
    _,ir=sliding_rms(i,fast,hop)
    vn=np.asarray(cfg.nominal_voltage_v)
    inn=np.asarray(cfg.nominal_current_a)
    tracker=EventTracker(cfg)
    qtime=[]; fq=[]; vthd=[]; ithd=[]; vuf=[]
    phases="ABC"
    for k,e in enumerate(ends):
        right=t[0]+e/fs
        center=right-fast/(2*fs)
        pu=vr[k]/vn
        ipu=ir[k]/inn
        all_low=np.max(pu)<cfg.loss_enter
        all_low_hold=np.max(pu)<cfg.loss_exit
        def rule(kind,phase,value,nominal,unit,enter,stay,score,ct=center,valid=True):
            if not valid:
                tracker.unknown(kind,phase)
                return
            tracker.update(Rule(kind,phase,float(value),float(nominal),unit,bool(enter),bool(stay),float(score),ct,right))
        # System interruption is distinguished from one/two-phase voltage loss.
        rule("interruption","ABC",np.max(pu)*100,100,"% nominal",all_low,all_low_hold,
             (1-np.max(pu))/(1-cfg.loss_enter))
        for p,ph in enumerate(phases):
            a=pu[p]; b=ipu[p]
            rule("phase_loss",ph,vr[k,p],vn[p],"V",a<cfg.loss_enter and not all_low,
                 a<cfg.loss_exit and not all_low_hold,(1-a)/(1-cfg.loss_enter))
            rule("sag",ph,vr[k,p],vn[p],"V",cfg.loss_enter<=a<cfg.sag_enter,
                 cfg.loss_enter<=a<cfg.sag_exit,(1-a)/(1-cfg.sag_enter))
            rule("swell",ph,vr[k,p],vn[p],"V",a>cfg.swell_enter,a>cfg.swell_exit,
                 (a-1)/(cfg.swell_enter-1))
            rule("overcurrent",ph,ir[k,p],inn[p],"A",b>cfg.overcurrent_enter,b>cfg.overcurrent_exit,
                 (b-1)/(cfg.overcurrent_enter-1))
        if e<slow:
            continue
        vv=v[e-slow:e]; ii=i[e-slow:e]
        ct=right-slow/(2*fs)
        cycle_rms=np.sqrt(np.mean(vv.reshape(cfg.quality_cycles,ncycle,3)**2,axis=1))/vn
        stable=(np.all(cycle_rms>=cfg.sag_enter) and np.all(cycle_rms<=cfg.swell_enter)
                and np.all(np.ptp(cycle_rms,axis=0)<cfg.stability_span_pu))
        f=estimate_frequency(vv,fs,cfg.nominal_frequency_hz,min_rms=.1*min(vn))
        vt=np.full(3,np.nan); it=np.full(3,np.nan); unb=np.nan
        if stable and np.isfinite(f):
            vh=harmonic_analysis(vv,fs,f,cfg.max_harmonic)
            ih=harmonic_analysis(ii,fs,f,cfg.max_harmonic)
            vt=vh.thd_percent; it=ih.thd_percent
            unb=sequence_components(vh.phasors_rms[0]).unbalance_percent
        dev=abs(f-cfg.nominal_frequency_hz)
        rule("frequency","ABC",f,cfg.nominal_frequency_hz,"Hz",
             stable and dev>cfg.frequency_enter_hz,stable and dev>cfg.frequency_exit_hz,
             dev/cfg.frequency_enter_hz,ct,valid=stable and np.isfinite(f))
        rule("imbalance","ABC",unb,0,"% VUF",unb>cfg.unbalance_enter_percent,
             unb>cfg.unbalance_exit_percent,unb/cfg.unbalance_enter_percent,ct,valid=np.isfinite(unb))
        for p,ph in enumerate(phases):
            val=vt[p]
            rule("harmonics",ph,val,0,"% voltage THD",val>cfg.thd_enter_percent,
                 val>cfg.thd_exit_percent,val/cfg.thd_enter_percent,ct,valid=np.isfinite(val))
        qtime.append(right); fq.append(f if stable else np.nan)
        vthd.append(vt); ithd.append(it); vuf.append(unb)
    return DetectionResult(tracker.finish(t[0]+len(t)/fs),t[0]+ends/fs,vr,ir,
                           np.asarray(qtime),np.asarray(fq),np.asarray(vthd),np.asarray(ithd),np.asarray(vuf))
