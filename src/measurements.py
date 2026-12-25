"""Sample-based measurements; no generator labels or disturbance metadata."""
from dataclasses import dataclass
import numpy as np
from .power_system import FloatArray, Waveforms

@dataclass(frozen=True)
class Measurements:
    phase_voltage_rms_v: FloatArray
    line_voltage_rms_v: FloatArray  # AB BC CA
    current_rms_a: FloatArray
    active_power_w: FloatArray
    fundamental_reactive_var: FloatArray
    apparent_power_va: FloatArray
    true_power_factor: FloatArray
    displacement_power_factor: FloatArray
    voltage_phase_deg: FloatArray
    current_phase_deg: FloatArray
    voltage_peak_v: FloatArray
    current_peak_a: FloatArray
    neutral_current_rms_a: float
    total_active_w: float
    total_fundamental_reactive_var: float
    total_arithmetic_apparent_va: float
    arithmetic_total_pf: float
    energy_kwh: float

def rms(samples: FloatArray, axis: int = 0) -> FloatArray:
    return np.sqrt(np.mean(np.square(samples), axis=axis))

def fundamental_phasors(time_s: FloatArray, samples: FloatArray,
                        frequency_hz: float) -> np.ndarray:
    """RMS phasors using a sine reference; fit sin, cos and DC."""
    theta = 2*np.pi*frequency_hz*time_s
    design = np.column_stack((np.sin(theta), np.cos(theta), np.ones_like(theta)))
    coeff, _, rank, _ = np.linalg.lstsq(design, samples, rcond=None)
    if rank < 3:
        raise ValueError("Insufficient independent samples for fundamental fit")
    return (coeff[0]+1j*coeff[1])/np.sqrt(2)

def safe_ratio(num, den):
    return np.divide(num, den, out=np.full_like(np.asarray(num, dtype=float), np.nan),
                     where=np.asarray(den)>1e-12)

def instantaneous_power(waves: Waveforms) -> FloatArray:
    return waves.voltage_v*waves.current_a

def measure(waves: Waveforms, fundamental_hz: float) -> Measurements:
    """Full-record snapshot; use a known fundamental frequency for the fit.

    Reactive power refers to the fundamental only. Total apparent power is
    the arithmetic sum of per-phase VA, not a standardized effective VA.
    """
    t, v, i = waves.time_s, waves.voltage_v, waves.current_a
    if (t.ndim != 1 or len(t)<4 or v.shape != (len(t),3) or i.shape != v.shape
        or not all(np.all(np.isfinite(a)) for a in (t,v,i))):
        raise ValueError("Expected finite time (N,) and voltage/current (N,3)")
    dt = t[1]-t[0]
    if (dt <= 0 or not np.allclose(np.diff(t), dt, rtol=1e-7, atol=1e-12)
        or not np.isfinite(fundamental_hz) or not 0<fundamental_hz<1/(2*dt)):
        raise ValueError("Expected increasing uniformly sampled time and valid fundamental")
    vr, ir = rms(v), rms(i)
    line = rms(v-np.roll(v,-1,axis=1))
    p = instantaneous_power(waves).mean(axis=0)
    vp, ip = fundamental_phasors(t,v,fundamental_hz), fundamental_phasors(t,i,fundamental_hz)
    fundamental_s = vp*np.conj(ip)
    s = vr*ir
    total_p, total_s = float(p.sum()), float(s.sum())
    def angles(phasors):
        return np.where(np.abs(phasors)>1e-12, np.angle(phasors, deg=True), np.nan)
    return Measurements(
        vr, line, ir, p, fundamental_s.imag, s,
        safe_ratio(p,s), safe_ratio(fundamental_s.real,np.abs(fundamental_s)),
        angles(vp), angles(ip), np.max(np.abs(v),axis=0), np.max(np.abs(i),axis=0),
        float(rms(i.sum(axis=1))), total_p, float(fundamental_s.imag.sum()), total_s,
        float(safe_ratio(total_p,total_s)), total_p*len(t)*dt/3.6e6)
