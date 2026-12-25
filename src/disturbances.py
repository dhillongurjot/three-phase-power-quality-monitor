"""Educational voltage and load disturbances; never a grid fault solver."""
from dataclasses import dataclass, replace
import numpy as np
from .config import SystemConfig
from .power_system import Waveforms, generate_voltages, PHASE_OFFSETS_RAD
from .loads import integrate_rl, steady_state_currents

KINDS = ("sag", "swell", "interruption", "overcurrent", "phase_loss",
         "imbalance", "harmonics", "frequency")

@dataclass(frozen=True)
class Disturbance:
    kind: str
    start_s: float = .25
    end_s: float = .75
    phases: tuple[int, ...] = (0,)
    magnitude: float = .5
    harmonic_order: int = 3

    def validate(self, cfg: SystemConfig):
        if self.kind not in KINDS:
            raise ValueError("Unknown disturbance")
        if not (np.isfinite(self.start_s) and np.isfinite(self.end_s)
                and 0 < self.start_s < self.end_s <= cfg.duration_s):
            raise ValueError("Require 0 < start < end <= duration")
        if not self.phases or len(set(self.phases)) != len(self.phases) or any(p not in (0,1,2) for p in self.phases):
            raise ValueError("Supply unique phase indices 0, 1, 2")
        if self.kind in ("frequency","interruption") and set(self.phases) != {0,1,2}:
            raise ValueError("Frequency and three-phase interruption require ABC")
        if self.kind == "phase_loss" and len(self.phases) == 3:
            raise ValueError("Phase loss requires one or two phases")
        m = self.magnitude
        if not np.isfinite(m):
            raise ValueError("Magnitude must be finite")
        if self.kind in ("sag","imbalance","overcurrent") and not 0 < m < 1:
            raise ValueError("Magnitude must be a retained fraction in (0,1)")
        if self.kind == "swell" and m <= 1:
            raise ValueError("Swell factor must exceed one")
        if self.kind in ("phase_loss","interruption") and m != 0:
            raise ValueError("Loss/interruption magnitude must be zero")
        if self.kind == "harmonics" and (m <= 0 or type(self.harmonic_order) is not int
            or not 2 <= self.harmonic_order < cfg.sample_rate_hz/(2*cfg.frequency_hz)):
            raise ValueError("Positive harmonic fraction and order below Nyquist required")
        if self.kind == "frequency" and not 0 < cfg.frequency_hz+m < cfg.sample_rate_hz/2:
            raise ValueError("Shifted frequency must be positive and below Nyquist")

@dataclass(frozen=True)
class Scenario:
    measured: Waveforms
    truth: tuple[Disturbance, ...]

def simulate_scenario(cfg: SystemConfig, event: Disturbance | None = None) -> Scenario:
    """One optional disturbance per record; truth is separate from sampled signals.

    Voltage reduction changes the actual applied source, including RL response.
    Overcurrent is produced by a temporary reduction in branch resistance.
    Phase loss means collapsed source voltage, NOT a physically open conductor.
    """
    t, voltage = generate_voltages(cfg)
    initial = steady_state_currents(t[:1],cfg)[0]
    if event is None:
        return Scenario(Waveforms(t,voltage,integrate_rl(voltage,cfg,initial)), ())
    event.validate(cfg)
    start = int(np.searchsorted(t,event.start_s))
    end = int(np.searchsorted(t,event.end_s))
    if start >= end or start >= len(t):
        raise ValueError("Disturbance must occupy at least one sample")
    selection = np.ix_(np.arange(start,end),event.phases)
    kind, m = event.kind,event.magnitude
    if kind in ("sag","swell","imbalance","phase_loss","interruption"):
        voltage[selection] *= m
    elif kind == "frequency":
        # Integrated frequency deviation preserves continuous phase at both edges.
        elapsed = np.clip(t-event.start_s,0,event.end_s-event.start_s)
        angle = 2*np.pi*(cfg.frequency_hz*t+m*elapsed)
        voltage = np.sqrt(2)*np.asarray(cfg.phase_voltage_rms)*np.sin(angle[:,None]+PHASE_OFFSETS_RAD)
    elif kind == "harmonics":
        order = event.harmonic_order
        angle = 2*np.pi*cfg.frequency_hz*t[start:end,None]+PHASE_OFFSETS_RAD[list(event.phases)]
        voltage[selection] += np.sqrt(2)*np.asarray(cfg.phase_voltage_rms)[list(event.phases)]*m*np.sin(order*angle)
    if kind != "overcurrent":
        current = integrate_rl(voltage,cfg,initial)
    else:
        changed_r = tuple(r*m if p in event.phases else r for p,r in enumerate(cfg.resistance_ohm))
        changed_cfg = replace(cfg,resistance_ohm=changed_r)
        current = np.empty_like(voltage)
        # Integrate adjoining intervals, sharing the boundary sample/current.
        # A resistor switch changes di/dt but cannot jump current when L>0.
        current[:start+1] = integrate_rl(voltage[:start+1],cfg,initial)
        last = min(end,len(t)-1)
        current[start:last+1] = integrate_rl(voltage[start:last+1],changed_cfg,current[start])
        if end < len(t):
            current[end:] = integrate_rl(voltage[end:],cfg,current[end])
        # Pure R branches have no stored current and use the active R at each sample.
        for p, l in enumerate(cfg.inductance_h):
            if l == 0:
                current[:,p] = voltage[:,p]/cfg.resistance_ohm[p]
                current[start:end,p] = voltage[start:end,p]/changed_r[p]
    return Scenario(Waveforms(t,voltage,current),(event,))

def example_event(kind: str) -> Disturbance:
    """Repeatable demonstration scenario, not a calibrated test set."""
    if kind not in KINDS:
        raise ValueError("Unknown kind")
    phases, value = {
        "sag": ((0,),.65), "swell": ((1,),1.25),
        "interruption": ((0,1,2),0.), "overcurrent": ((2,),.3),
        "phase_loss": ((0,),0.), "imbalance": ((1,),.92),
        "harmonics": ((0,),.15), "frequency": ((0,1,2),1.5),
    }[kind]
    return Disturbance(kind,phases=phases,magnitude=value)
