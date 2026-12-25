"""Simulated sensor conditioning and ideal uniform ADC (not hardware design)."""
from dataclasses import dataclass
import numpy as np
from .power_system import Waveforms

@dataclass(frozen=True)
class ADCConfig:
    bits: int = 12
    reference_v: float = 3.3

    def __post_init__(self):
        if type(self.bits) is not int or not 2<=self.bits<=24 or not np.isfinite(self.reference_v) or self.reference_v<=0:
            raise ValueError("ADC requires 2–24 bits and positive reference")

    @property
    def max_code(self): return (1<<self.bits)-1
    @property
    def step_v(self): return self.reference_v/self.max_code

@dataclass(frozen=True)
class SensorConfig:
    full_scale_peak: float
    noise_std: float = 0.
    gain_error: float = 0.
    bias_error_v: float = 0.

    def __post_init__(self):
        if (not all(np.isfinite(x) for x in (self.full_scale_peak,self.noise_std,self.gain_error,self.bias_error_v))
            or self.full_scale_peak<=0 or self.noise_std<0 or self.gain_error<=-1):
            raise ValueError("Invalid sensor scaling/noise/gain/bias")

@dataclass(frozen=True)
class ChannelAcquisition:
    reconstructed: np.ndarray
    codes: np.ndarray
    clipped: np.ndarray
    quantization_rmse: float
    total_rmse: float
    step_physical: float

    @property
    def clipping_percent(self):
        return float(100*np.mean(self.clipped))

@dataclass(frozen=True)
class Acquisition:
    measured: Waveforms
    voltage: ChannelAcquisition
    current: ChannelAcquisition

def acquire_channel(samples, adc: ADCConfig, sensor: SensorConfig,
                    rng: np.random.Generator) -> ChannelAcquisition:
    """Attenuation, midpoint bias, noise, gain/offset error, clip, quantize, reconstruct.

    Endpoint convention: 2**bits codes span [0,Vref], so LSB=Vref/(2**bits-1).
    Noise is input-referred in physical units; gain and offset errors are not
    magically calibrated out. Quantization RMSE excludes clipping by comparing
    the code reconstruction with the already clipped analog voltage.
    """
    x=np.asarray(samples,dtype=float)
    if x.size==0 or not np.all(np.isfinite(x)):
        raise ValueError("Expected nonempty finite physical samples")
    gain=adc.reference_v/(2*sensor.full_scale_peak)
    bias=adc.reference_v/2
    noisy=x+rng.normal(0,sensor.noise_std,x.shape)
    analog=bias+sensor.bias_error_v+gain*(1+sensor.gain_error)*noisy
    clipped=(analog<0)|(analog>adc.reference_v)
    bounded=np.clip(analog,0,adc.reference_v)
    codes=np.rint(bounded/adc.step_v).astype(np.int64)
    digitized=codes*adc.step_v
    reconstructed=(digitized-bias)/gain
    return ChannelAcquisition(reconstructed,codes,clipped,
        float(np.sqrt(np.mean(((digitized-bounded)/gain)**2))),
        float(np.sqrt(np.mean((reconstructed-x)**2))),adc.step_v/gain)

def acquire(waves: Waveforms, adc: ADCConfig=ADCConfig(),
            voltage_sensor: SensorConfig=SensorConfig(300.,.15),
            current_sensor: SensorConfig=SensorConfig(35.,.02),
            seed: int=0) -> Acquisition:
    """Independent random streams; a repeated seed gives the same noise realization."""
    seeds=np.random.SeedSequence(seed).spawn(2)
    v=acquire_channel(waves.voltage_v,adc,voltage_sensor,np.random.default_rng(seeds[0]))
    i=acquire_channel(waves.current_a,adc,current_sensor,np.random.default_rng(seeds[1]))
    return Acquisition(Waveforms(waves.time_s,v.reconstructed,i.reconstructed),v,i)
