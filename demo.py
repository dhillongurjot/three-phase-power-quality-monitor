"""Run: python demo.py [--plot] [--analytical]."""
import argparse
from pathlib import Path
import numpy as np
from src.config import SystemConfig
from src.loads import simulate
from src.measurements import measure, instantaneous_power

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--plot", action="store_true")
    parser.add_argument("--analytical", action="store_true")
    args = parser.parse_args()
    cfg = SystemConfig()
    waves = simulate(cfg, transient=not args.analytical)
    m = measure(waves,cfg.frequency_hz)
    np.set_printoptions(precision=4,suppress=True)
    print("SIMULATED |", "analytical" if args.analytical else "time-domain RL")
    print(f"Sample rate: {cfg.sample_rate_hz} Hz | Samples: {len(waves.time_s)}")
    print("Phase voltage (V RMS):",m.phase_voltage_rms_v)
    print("Line voltage (V RMS): ",m.line_voltage_rms_v)
    print("Phase current (A RMS):",m.current_rms_a)
    print("Voltage phase (deg):  ",m.voltage_phase_deg)
    print("Current phase (deg):  ",m.current_phase_deg)
    print(f"P: {m.total_active_w:.3f} W | Q1: {m.total_fundamental_reactive_var:.3f} var")
    print(f"S arithmetic: {m.total_arithmetic_apparent_va:.3f} VA | PF: {m.arithmetic_total_pf:.6f}")
    print(f"Neutral: {m.neutral_current_rms_a:.6f} A RMS | Energy: {m.energy_kwh:.9f} kWh")
    if args.plot:
        import matplotlib.pyplot as plt
        n = round(3*cfg.sample_rate_hz/cfg.frequency_hz)
        t = waves.time_s[:n]*1000
        fig, axes = plt.subplots(3,1,figsize=(10,8),sharex=True,layout="constrained")
        for phase,color,p in zip("ABC",["#df624e","#e5a62f","#4384c8"],range(3)):
            axes[0].plot(t,waves.voltage_v[:n,p],label=phase,color=color)
            axes[1].plot(t,waves.current_a[:n,p],label=phase,color=color)
        axes[2].plot(t,instantaneous_power(waves)[:n].sum(axis=1),color="#167c6e")
        for ax, label in zip(axes, ["Voltage (V)","Current (A)","Total power (W)"]):
            ax.set_ylabel(label)
            ax.grid(alpha=.25)
        axes[0].legend(ncol=3)
        axes[2].set_xlabel("Time (ms)")
        axes[2].set_ylim(0, m.total_active_w*1.25)
        fig.suptitle("Simulated three-phase grounded-wye RL system")
        path = Path("data/healthy_waveforms.png")
        path.parent.mkdir(exist_ok=True)
        fig.savefig(path,dpi=160)
        print("Saved",path)

if __name__ == "__main__":
    main()
