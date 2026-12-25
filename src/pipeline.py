"""Shared simulation-to-instrument pipeline for evaluation and dashboard."""
from dataclasses import dataclass
import numpy as np
from .config import SystemConfig
from .disturbances import Disturbance, Scenario, simulate_scenario
from .adc import ADCConfig, SensorConfig, Acquisition, acquire
from .detection import MonitorConfig, DetectionResult, detect
from .measurements import Measurements, measure

def monitor_for(system: SystemConfig) -> MonitorConfig:
    """Known healthy operating ratings, not the perturbed resistance or event label."""
    nominal_i=np.asarray(system.phase_voltage_rms)/np.abs(np.asarray(system.resistance_ohm)+
                      1j*2*np.pi*system.frequency_hz*np.asarray(system.inductance_h))
    return MonitorConfig(sample_rate_hz=system.sample_rate_hz,nominal_frequency_hz=system.frequency_hz,
                         nominal_voltage_v=system.phase_voltage_rms,nominal_current_a=tuple(nominal_i))

@dataclass(frozen=True)
class Run:
    scenario: Scenario
    acquisition: Acquisition
    detection: DetectionResult
    measurements: Measurements

def run_monitor(system: SystemConfig, event: Disturbance|None,
                adc: ADCConfig, voltage_sensor: SensorConfig, current_sensor: SensorConfig,
                seed: int=0, monitor: MonitorConfig|None=None) -> Run:
    scenario=simulate_scenario(system,event)
    acquisition=acquire(scenario.measured,adc,voltage_sensor,current_sensor,seed)
    detector=monitor_for(system) if monitor is None else monitor
    result=detect(acquisition.measured,detector)
    # Aggregate record metrics; Q1/displacement PF use nominal fundamental fit.
    measurements=measure(acquisition.measured,system.frequency_hz)
    return Run(scenario,acquisition,result,measurements)
