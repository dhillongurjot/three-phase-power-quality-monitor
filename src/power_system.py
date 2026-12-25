"""Ideal independent phase-to-neutral voltage sources, ABC phase sequence."""
from dataclasses import dataclass
import numpy as np
from numpy.typing import NDArray
from .config import SystemConfig

FloatArray = NDArray[np.float64]
PHASE_OFFSETS_RAD = np.array([0., -2*np.pi/3, 2*np.pi/3])

@dataclass(frozen=True)
class Waveforms:
    time_s: FloatArray
    voltage_v: FloatArray
    current_a: FloatArray

def generate_voltages(config: SystemConfig) -> tuple[FloatArray, FloatArray]:
    """Return time (N,) and voltages (N,3), ordered A B C."""
    n = round(config.sample_rate_hz*config.duration_s)
    t = np.arange(n, dtype=float)/config.sample_rate_hz
    theta = 2*np.pi*config.frequency_hz*t[:, None] + PHASE_OFFSETS_RAD
    voltage = np.sqrt(2)*np.asarray(config.phase_voltage_rms)*np.sin(theta)
    return t, voltage
