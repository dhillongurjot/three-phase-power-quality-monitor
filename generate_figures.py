"""Reproduce the README's figures from the simulator and frozen benchmark."""
from pathlib import Path
import json
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from src.config import SystemConfig
from src.disturbances import example_event
from src.adc import ADCConfig,SensorConfig
from src.pipeline import run_monitor

def main():
    out=Path("docs/assets");out.mkdir(parents=True,exist_ok=True)
    colors=["#C65349","#B98929","#3C7AB6"]
    plt.rcParams.update({"font.family":"DejaVu Sans","axes.spines.top":False,"axes.spines.right":False,
                         "axes.labelcolor":"#263746","text.color":"#263746","axes.titleweight":"bold",
                         "axes.grid":True,"grid.alpha":.17})
    cfg=SystemConfig(); event=example_event("sag")
    run=run_monitor(cfg,event,ADCConfig(),SensorConfig(300,.15),SensorConfig(35,.02),42)
    w=run.acquisition.measured; d=run.detection
    fig,axes=plt.subplots(2,1,figsize=(10,6),layout="constrained")
    mask=(w.time_s>=.20)&(w.time_s<=.33)
    for p,c in enumerate(colors):
        axes[0].plot(w.time_s[mask],w.voltage_v[mask,p],color=c,label=f"Phase {'ABC'[p]}",lw=1.5)
        axes[1].plot(d.rms_time_s,d.voltage_rms_v[:,p],color=c,label=f"Phase {'ABC'[p]}",lw=1.8)
    for ax in axes:
        for e in d.events: ax.axvline(e.detected_s,ls=":",color="#5F477B",lw=1.5,label="Detection")
        ax.axvspan(event.start_s,event.end_s,alpha=.12,color="#BD8B29",label="Injected interval")
    axes[0].set(title="Acquired voltage at sag onset",ylabel="Voltage (V)",xlabel="Time (s)",xlim=(.20,.33))
    axes[0].legend(ncol=3,fontsize=9,loc="lower left")
    axes[1].set(title="Trailing one-cycle RMS",ylabel="Voltage (V RMS)",xlabel="Time (s)",ylim=(0,132))
    axes[1].axhline(108,color="#9F7422",ls="--",lw=1,label="108 V sag threshold")
    axes[1].legend(ncol=3,fontsize=9,loc="lower right")
    fig.suptitle("Simulated phase A sag: 120 V → 78 V",fontsize=15,fontweight="bold")
    fig.savefig(out/"sag_detection.png",dpi=170);plt.close(fig)
    summary=json.loads(Path("verification/summary.json").read_text())
    r=summary["evaluation"]; classes=[c for c in r["per_kind"] if c["kind"]!="healthy"]
    labels=[c["kind"].replace("_"," ").title() for c in classes]
    fractions=[c["matched"]/c["n"]*100 for c in classes]
    fig,ax=plt.subplots(figsize=(10,5.5),layout="constrained")
    ypos=np.arange(len(classes));ax.barh(ypos,fractions,color=["#438A8A" if f>=80 else "#C48B39" for f in fractions],height=.62)
    ax.set(yticks=ypos,yticklabels=labels,xlim=(0,115),xlabel="Strict matches / injected cases (%)",
           title="Independent evaluation: strict event recall by category")
    ax.invert_yaxis()
    for y,(frac,c) in enumerate(zip(fractions,classes)):
        ax.text(frac+1.5,y,f"{c['matched']}/{c['n']}  ({frac:.1f}%)",va="center",fontsize=10)
    ax.axvline(100,color="#87949F",lw=.8);fig.savefig(out/"strict_recall.png",dpi=170);plt.close(fig)
    pairs=summary["paired_adc"]
    fig,ax=plt.subplots(figsize=(8,4),layout="constrained")
    bits=[p["bits"] for p in pairs];errs=[p["voltage_quantization_rmse_v"] for p in pairs]
    ax.plot(bits,errs,"o-",color="#336B87",lw=2)
    ax.set(yscale="log",xticks=bits,xlabel="ADC resolution (bits)",ylabel="Voltage quantization RMSE (V)",title="Paired acquisition study (32 scenarios per resolution)")
    for bit,err in zip(bits,errs):ax.annotate(f"{err:.4g}",(bit,err),xytext=(0,9),textcoords="offset points",ha="center")
    fig.savefig(out/"adc_resolution.png",dpi=170);plt.close(fig)
    print("Saved three reproducible figures in",out)

if __name__=="__main__":main()
