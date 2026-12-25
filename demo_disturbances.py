"""Disturbance command-line demo, event CSV and optional plots."""
import argparse
import csv
from dataclasses import asdict, fields, replace
from pathlib import Path
import numpy as np
from src.config import SystemConfig
from src.disturbances import KINDS, example_event, simulate_scenario
from src.detection import MonitorConfig, DetectedEvent, detect
from src.signal_processing import fft_spectrum, estimate_frequency, harmonic_analysis

COLORS=("#d95f50","#c68b17","#397bd1")
PHASES="ABC"

def run(kind,system,monitor,args):
    event=None if kind=="healthy" else example_event(kind)
    if event is not None and not args.all:
        changes={name:getattr(args,name) for name in ("start_s","end_s","magnitude","harmonic_order") if getattr(args,name) is not None}
        if args.phases is not None:
            changes["phases"]=tuple(PHASES.index(p) for p in args.phases)
        event=replace(event,**changes)
    scenario=simulate_scenario(system,event)
    result=detect(scenario.measured,monitor)
    print(f"\nSIMULATED | scenario: {kind}")
    if event:
        print(f"Ground truth (verification only): {event.start_s:.3f}–{event.end_s:.3f} s, phases {''.join(PHASES[p] for p in event.phases)}, magnitude {event.magnitude:g}")
    if not result.events:
        print("No detected events.")
    for e in result.events:
        ending=f"{e.estimated_end_s:.4f}" if e.estimated_end_s is not None else "open"
        print(f"{e.kind:14} {e.phase:3} detected={e.detected_s:.4f}s | estimated={e.estimated_start_s:.4f}–{ending}s | duration={e.duration_s:.4f}s | extreme={e.extreme_value:.3f} {e.unit} | {e.severity} | {e.recovery_status}")
    if args.csv:
        path=Path("data")/f"events_{kind}.csv"
        path.parent.mkdir(exist_ok=True)
        with path.open("w",newline="") as f:
            writer=csv.DictWriter(f,fieldnames=[x.name for x in fields(DetectedEvent)])
            writer.writeheader()
            writer.writerows(asdict(e) for e in result.events)
        print("Saved",path)
    if args.plot:
        plot(kind,event,scenario.measured,result,monitor)
    return result

def plot(kind,event,w,r,monitor):
    import matplotlib.pyplot as plt
    fig,axes=plt.subplots(6,1,figsize=(12,14),sharex=True,layout="constrained")
    for p,ph in enumerate(PHASES):
        axes[0].plot(w.time_s,w.voltage_v[:,p],color=COLORS[p],lw=.7,label=ph)
        axes[1].plot(r.rms_time_s,r.voltage_rms_v[:,p],color=COLORS[p],label=ph)
        axes[2].plot(r.rms_time_s,r.current_rms_a[:,p],color=COLORS[p],label=ph)
    axes[3].plot(r.quality_time_s,r.frequency_hz,color="#167c6e",label="Frequency")
    axes[3].axhline(monitor.nominal_frequency_hz,color="gray",ls="--",lw=.8)
    # Force a meaningful Hz scale even for an exactly 60 Hz healthy record.
    valid=r.frequency_hz[np.isfinite(r.frequency_hz)]
    limits=np.append(valid,monitor.nominal_frequency_hz)
    axes[3].set_ylim(min(limits.min()-.25,monitor.nominal_frequency_hz-.75),
                     max(limits.max()+.25,monitor.nominal_frequency_hz+.75))
    axes[3].ticklabel_format(axis="y",style="plain",useOffset=False)
    for p,ph in enumerate(PHASES):
        axes[4].plot(r.quality_time_s,r.voltage_thd_percent[:,p],color=COLORS[p],label=f"V{ph}")
        axes[4].plot(r.quality_time_s,r.current_thd_percent[:,p],color=COLORS[p],ls="--",label=f"I{ph}")
    axes[4].axhline(monitor.thd_enter_percent,color="gray",ls=":",lw=.8)
    axes[4].legend(ncol=6,loc="upper right")
    axes[4].set_ylim(bottom=0)
    axes[5].plot(r.quality_time_s,r.voltage_unbalance_percent,color="#167c6e")
    axes[5].axhline(monitor.unbalance_enter_percent,color="gray",ls=":",lw=.8)
    axes[5].set_ylim(bottom=0)
    for ax,label in zip(axes,["Voltage (V)","Voltage RMS (V)","Current RMS (A)","Frequency (Hz)","THD (%)","Voltage VUF (%)"]):
        ax.set_ylabel(label)
        ax.grid(alpha=.2)
        if event:
            ax.axvspan(event.start_s,event.end_s,color="#e5a62f",alpha=.12,label="Ground truth (visualization only)")
        for e in r.events:
            ax.axvline(e.detected_s,color="#8e3aa1",lw=1,ls=":",alpha=.75)
    axes[0].legend(ncol=4,loc="upper right")
    axes[5].set_xlabel("Time (s); dotted purple = detection time; quality gaps = gated data")
    fig.suptitle(f"Simulated power quality monitor — {kind.replace('_',' ')}")
    folder=Path("data"); folder.mkdir(exist_ok=True)
    path=folder/f"disturbance_{kind}.png"
    fig.savefig(path,dpi=150)
    plt.close(fig)
    print("Saved",path)
    # Spectral illustration: take central 6 nominal cycles of the requested interval.
    # This uses truth only for visualization and is NOT the detector's analysis window.
    center=(event.start_s+event.end_s)/2 if event else w.time_s[len(w.time_s)//2]
    n=round(monitor.sample_rate_hz*monitor.quality_cycles/monitor.nominal_frequency_hz)
    if event and event.end_s-event.start_s<n/monitor.sample_rate_hz:
        print("Spectral illustration skipped: event shorter than analysis window.")
        return
    start=round(center*monitor.sample_rate_hz)-n//2
    if start<0 or start+n>len(w.time_s):
        print("Spectral illustration skipped: analysis window outside record.")
        return
    voltage=w.voltage_v[start:start+n]
    f=estimate_frequency(voltage,monitor.sample_rate_hz,monitor.nominal_frequency_hz)
    s=fft_spectrum(voltage,monitor.sample_rate_hz)
    fig,axes=plt.subplots(2,1,figsize=(10,6),layout="constrained")
    mask=s.frequencies_hz<=monitor.nominal_frequency_hz*(monitor.max_harmonic+1)
    for p,ph in enumerate(PHASES):
        axes[0].plot(s.frequencies_hz[mask],s.rms_amplitude[mask,p],color=COLORS[p],label=ph)
    axes[0].set(xlabel="Frequency (Hz)",ylabel="FFT bin amplitude (V RMS)",title="Hann-window spectrum")
    axes[0].legend()
    if np.isfinite(f):
        h=harmonic_analysis(voltage,monitor.sample_rate_hz,f,monitor.max_harmonic)
        for p,ph in enumerate(PHASES):
            axes[1].bar(h.orders+(p-1)*.25,h.amplitudes_rms[:,p],width=.25,color=COLORS[p],label=f"{ph}: THD {h.thd_percent[p]:.2f}%")
        axes[1].set(xlabel="Harmonic order",ylabel="Fitted amplitude (V RMS)",title=f"Frequency-tracked harmonic fit ({f:.3f} Hz)")
        axes[1].set_xticks(h.orders)
        axes[1].legend()
    else:
        axes[1].text(.5,.5,"Frequency unavailable: insufficient voltage",ha="center",va="center",transform=axes[1].transAxes)
        axes[1].set_axis_off()
    fig.suptitle("Simulated spectral illustration — central scenario window")
    path=folder/f"disturbance_{kind}_spectrum.png"
    fig.savefig(path,dpi=150)
    plt.close(fig)
    print("Saved",path)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--event",choices=("healthy",)+KINDS,default="sag")
    p.add_argument("--all",action="store_true",help="Run healthy and all eight fixed scenarios")
    p.add_argument("--plot",action="store_true")
    p.add_argument("--csv",action="store_true")
    p.add_argument("--start-s",type=float); p.add_argument("--end-s",type=float)
    p.add_argument("--phases",choices=("A","B","C","AB","AC","BC","ABC"))
    p.add_argument("--magnitude",type=float,help="Retained multiplier, harmonic fraction, or frequency offset in Hz")
    p.add_argument("--harmonic-order",type=int)
    p.add_argument("--max-harmonic",type=int,default=7,help="Highest harmonic measured by the monitor")
    args=p.parse_args()
    if args.all and any(getattr(args,name) is not None for name in ("start_s","end_s","phases","magnitude","harmonic_order")):
        p.error("--all uses fixed scenarios; custom parameters require --event")
    system=SystemConfig()
    nominal_i=tuple(np.asarray(system.phase_voltage_rms)/np.abs(np.asarray(system.resistance_ohm)+1j*2*np.pi*system.frequency_hz*np.asarray(system.inductance_h)))
    monitor=MonitorConfig(sample_rate_hz=system.sample_rate_hz,nominal_frequency_hz=system.frequency_hz,
                          nominal_voltage_v=system.phase_voltage_rms,nominal_current_a=nominal_i,max_harmonic=args.max_harmonic)
    for kind in (("healthy",)+KINDS if args.all else (args.event,)):
        run(kind,system,monitor,args)

if __name__=="__main__":
    main()
