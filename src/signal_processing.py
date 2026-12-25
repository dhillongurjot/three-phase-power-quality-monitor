"""Frequency estimation, single-sided spectra and frequency-tracked harmonics."""
from dataclasses import dataclass
import numpy as np
from scipy.signal import get_window
from scipy.linalg import lstsq

def _samples(values):
    x = np.asarray(values,dtype=float)
    if x.ndim not in (1,2) or len(x)<4 or not np.all(np.isfinite(x)):
        raise ValueError("Expected finite samples (N,) or (N,channels), N>=4")
    return x

def _rate(fs):
    if not np.isfinite(fs) or fs <= 0:
        raise ValueError("Sample rate must be positive")

def sliding_rms(values, window: int, hop: int):
    """Return exclusive right-edge indices and RMS of complete trailing windows."""
    x = _samples(values)
    if type(window) is not int or type(hop) is not int or not 1 <= window <= len(x) or hop <= 0:
        raise ValueError("Invalid window or hop")
    energy = np.concatenate((np.zeros((1,)+x.shape[1:]),np.cumsum(x*x,axis=0)),axis=0)
    ends = np.arange(window,len(x)+1,hop)
    return ends,np.sqrt(np.maximum(0,(energy[ends]-energy[ends-window])/window))

def estimate_frequency(values, fs: float, nominal_hz: float = 60., min_rms: float = 5.) -> float:
    """Median positive-going zero-crossing period across usable channels.

    Interpolates crossing times. Rejects periods outside 0.5–1.5x nominal.
    Intended for reasonably sinusoidal waveforms; not a PLL or protection relay.
    """
    x = _samples(values)
    _rate(fs)
    if not np.isfinite(nominal_hz) or not 0 < nominal_hz < fs/2 or not np.isfinite(min_rms) or min_rms < 0:
        raise ValueError("Invalid frequency or RMS gate")
    if x.ndim == 1:
        x=x[:,None]
    estimates=[]
    for col in x.T:
        if np.sqrt(np.mean(col**2)) < min_rms:
            continue
        # Remove DC without introducing an artificial first-sample crossing.
        y = col-col.mean()
        k = np.flatnonzero((y[:-1]<=0)&(y[1:]>0))
        crossings = (k-y[k]/(y[k+1]-y[k]))/fs
        periods = np.diff(crossings)
        periods = periods[(periods>=1/(1.5*nominal_hz))&(periods<=1/(.5*nominal_hz))]
        if len(periods)>=2:
            estimates.append(1/np.median(periods))
    return float(np.median(estimates)) if estimates else float("nan")

@dataclass(frozen=True)
class Spectrum:
    frequencies_hz: np.ndarray
    rms_amplitude: np.ndarray
    bin_width_hz: float

def fft_spectrum(values, fs: float, window: str = "hann") -> Spectrum:
    """Coherent-tone RMS bin amplitude. Not a PSD or integrated band RMS."""
    x=_samples(values)
    _rate(fs)
    n=len(x)
    w=get_window(window,n,fftbins=True)
    if abs(w.sum())<1e-12:
        raise ValueError("Window coherent gain is zero")
    weight=w.reshape((n,)+(1,)*(x.ndim-1))
    mag=np.abs(np.fft.rfft(x*weight,axis=0))/abs(w.sum())
    scale=np.full(len(mag),np.sqrt(2.))
    scale[0]=1.
    if n%2==0:
        scale[-1]=1.
    mag*=scale.reshape((len(mag),)+(1,)*(x.ndim-1))
    return Spectrum(np.fft.rfftfreq(n,1/fs),mag,fs/n)

@dataclass(frozen=True)
class Harmonics:
    orders: np.ndarray
    phasors_rms: np.ndarray
    amplitudes_rms: np.ndarray
    thd_percent: np.ndarray

def harmonic_analysis(values, fs: float, fundamental_hz: float,
                      max_order: int = 15) -> Harmonics:
    """Joint least-squares DC + harmonic fit at a supplied fundamental estimate.

    Phasors use the sine reference of Day 1. Orders 1..max_order included.
    Estimates intended for quasi-stationary windows; no interharmonic attribution.
    """
    x=_samples(values)
    _rate(fs)
    if (not np.isfinite(fundamental_hz) or fundamental_hz<=0 or type(max_order) is not int
        or max_order<2 or max_order*fundamental_hz>=fs/2 or len(x)<2*max_order+1):
        raise ValueError("Invalid harmonic order, frequency or sample count")
    orders=np.arange(1,max_order+1)
    angles=2*np.pi*fundamental_hz*np.arange(len(x))[:,None]/fs*orders
    design=np.column_stack((np.ones(len(x)),np.sin(angles),np.cos(angles)))
    coeff,_,rank,_=lstsq(design,x,lapack_driver="gelsy")
    if rank < design.shape[1]:
        raise ValueError("Harmonic fit is rank deficient")
    ph=(coeff[1:max_order+1]+1j*coeff[max_order+1:])/np.sqrt(2.)
    amp=np.abs(ph)
    distortion=np.sqrt(np.sum(amp[1:]**2,axis=0))
    thd=np.divide(100*distortion,amp[0],out=np.full_like(amp[0],np.nan),where=amp[0]>1e-8)
    return Harmonics(orders,ph,amp,thd)
