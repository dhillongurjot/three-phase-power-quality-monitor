"""Electrical system settings; all quantities use SI units."""
from dataclasses import dataclass
from math import isfinite, isclose

PHASES = ("A", "B", "C")

@dataclass(frozen=True)
class SystemConfig:
    frequency_hz: float = 60.0
    phase_voltage_rms: tuple[float, float, float] = (120., 120., 120.)
    resistance_ohm: tuple[float, float, float] = (10., 10., 10.)
    inductance_h: tuple[float, float, float] = (0.020, 0.020, 0.020)
    sample_rate_hz: int = 15360
    duration_s: float = 1.0

    def __post_init__(self):
        for name in ("frequency_hz", "duration_s"):
            value = getattr(self, name)
            if not isfinite(value) or value <= 0:
                raise ValueError(f"{name} must be finite and positive")
        if type(self.sample_rate_hz) is not int or self.sample_rate_hz <= 2*self.frequency_hz:
            raise ValueError("Sample rate must be an integer above Nyquist")
        for name in ("phase_voltage_rms", "resistance_ohm", "inductance_h"):
            values = getattr(self, name)
            if len(values) != 3 or any(not isfinite(v) or v < 0 for v in values):
                raise ValueError(f"{name}: supply three finite nonnegative values")
        if any(r <= 0 for r in self.resistance_ohm):
            raise ValueError("Resistance must be positive")
        n = self.duration_s*self.sample_rate_hz
        cycles = self.duration_s*self.frequency_hz
        if not isclose(n, round(n), rel_tol=0, abs_tol=1e-7) or n < 4:
            raise ValueError("Duration must contain an integer number of samples (at least four)")
        if cycles < 1 or not isclose(cycles, round(cycles), rel_tol=0, abs_tol=1e-7):
            raise ValueError("Record duration must contain a whole number of fundamental cycles")
