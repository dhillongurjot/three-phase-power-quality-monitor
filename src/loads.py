"""Grounded-wye RL branches; ideal neutral, no source or feeder impedance."""
import numpy as np
from scipy.signal import lfilter
from .config import SystemConfig
from .power_system import FloatArray, Waveforms, PHASE_OFFSETS_RAD, generate_voltages

def steady_state_currents(t: FloatArray, config: SystemConfig) -> FloatArray:
    """Analytical sinusoidal steady state; this is not a transient model."""
    w = 2*np.pi*config.frequency_hz
    z = np.asarray(config.resistance_ohm) + 1j*w*np.asarray(config.inductance_h)
    i_rms = np.asarray(config.phase_voltage_rms)/np.abs(z)
    return np.sqrt(2)*i_rms*np.sin(w*t[:, None]+PHASE_OFFSETS_RAD-np.angle(z))

def integrate_rl(voltage: FloatArray, config: SystemConfig,
                 initial_current_a: FloatArray) -> FloatArray:
    """Exact RL update for linearly interpolated voltage between samples.

    Initial current is the current at sample zero. For L=0 use Ohm's law.
    Supports time-varying voltage, but fixed R and L in each branch.
    """
    voltage = np.asarray(voltage, dtype=float)
    initial_current_a = np.asarray(initial_current_a, dtype=float)
    if (voltage.ndim != 2 or voltage.shape[0] == 0 or voltage.shape[1] != 3
        or initial_current_a.shape != (3,) or not np.all(np.isfinite(voltage))
        or not np.all(np.isfinite(initial_current_a))):
        raise ValueError("Expected finite voltage (N,3) and initial current (3,)")
    dt = 1/config.sample_rate_hz
    current = np.empty_like(voltage)
    for p, (r, inductance) in enumerate(zip(config.resistance_ohm, config.inductance_h)):
        v = voltage[:, p]
        if inductance == 0:
            current[:, p] = v/r
            continue
        x = dt*r/inductance
        a = np.exp(-x)
        m = -np.expm1(-x)
        # Stable evaluation of 1-(1-exp(-x))/x near zero.
        b1 = (x/2-x*x/6+x**3/24 if x < 1e-4 else 1-m/x)/r
        b0 = m/r-b1
        current[:, p], _ = lfilter([b1, b0], [1., -a], v,
                                   zi=[initial_current_a[p]-b1*v[0]])
    return current

def simulate(config: SystemConfig, *, transient: bool = True) -> Waveforms:
    """Healthy simulation initialized in the analytical periodic steady state."""
    t, v = generate_voltages(config)
    steady = steady_state_currents(t, config)
    i = integrate_rl(v, config, steady[0]) if transient else steady
    return Waveforms(t, v, i)
