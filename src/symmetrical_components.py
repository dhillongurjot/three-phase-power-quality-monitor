"""Fortescue transform for ABC phase order and RMS phasors."""
from dataclasses import dataclass
import numpy as np

@dataclass(frozen=True)
class Sequences:
    zero: complex
    positive: complex
    negative: complex
    unbalance_percent: float

def sequence_components(phasors) -> Sequences:
    v=np.asarray(phasors,dtype=complex)
    if v.shape!=(3,) or not np.all(np.isfinite(v)):
        raise ValueError("Expected three finite ABC phasors")
    a=np.exp(2j*np.pi/3)
    zero,pos,neg=np.array([[1,1,1],[1,a,a*a],[1,a*a,a]])@v/3
    vuf=100*abs(neg)/abs(pos) if abs(pos)>1e-8 else float("nan")
    return Sequences(zero,pos,neg,float(vuf))
