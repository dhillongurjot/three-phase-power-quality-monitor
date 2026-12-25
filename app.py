"""Local simulation-only power quality dashboard. Run: streamlit run app.py."""
from dataclasses import asdict, replace
from pathlib import Path
import json
import os
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from src.config import SystemConfig
from src.disturbances import Disturbance,KINDS,example_event
from src.adc import ADCConfig,SensorConfig
from src.pipeline import run_monitor, monitor_for
from src.event_logger import EventLog
from src.signal_processing import fft_spectrum,harmonic_analysis,estimate_frequency
from src.symmetrical_components import sequence_components
from src.detection import DetectedEvent
from src.measurements import instantaneous_power
from src.reporting import workbook_bytes, load_verification, phase_rows, PHASE_HEADERS

st.set_page_config(page_title="Three-phase power quality monitor",page_icon="⚡",layout="wide")
PHASES="ABC"; COLORS=("#f27970","#edbf61","#67a6fd")
NAMES={"healthy":"Healthy system","sag":"Voltage sag","swell":"Voltage swell",
       "interruption":"Three-phase interruption","overcurrent":"Overcurrent",
       "phase_loss":"Phase loss (voltage collapse)","imbalance":"Voltage imbalance",
       "harmonics":"Harmonic distortion","frequency":"Frequency deviation"}
DB=Path(os.environ.get("PQ_EVENT_DB","data/events.sqlite3"))
VERIFICATION=Path(os.environ.get("PQ_VERIFICATION_DIR","verification"))
st.markdown("""<style>
.block-container {padding-top:2rem; padding-bottom:2rem; max-width:1500px;}
[data-testid="stMetric"] {background:#182638;border:1px solid #2e4057;border-radius:9px;padding:13px 16px;}
[data-testid="stMetricLabel"] {color:#a7bad0;}
[data-testid="stSidebar"] {border-right:1px solid #2e4057;}
h1,h2,h3 {letter-spacing:-0.025em;}
</style>""",unsafe_allow_html=True)

def initialize():
    s=st.session_state
    if "system" not in s:
        s.system=SystemConfig(); s.adc=ADCConfig()
        s.voltage_sensor=SensorConfig(300.,.15);s.current_sensor=SensorConfig(35.,.02)
        s.seed=42;s.event=None;s.run_id=None;s.monitor_max_order=7
        s.run=run_monitor(s.system,s.event,s.adc,s.voltage_sensor,s.current_sensor,s.seed)

def configuration_dict():
    s=st.session_state
    return dict(system=asdict(s.system),adc=asdict(s.adc),voltage_sensor=asdict(s.voltage_sensor),
                current_sensor=asdict(s.current_sensor),seed=s.seed,event=asdict(s.event) if s.event else None,
                monitor=asdict(replace(monitor_for(s.system),max_harmonic=s.monitor_max_order)))

def execute(event,system=None,adc=None,vs=None,cs=None,seed=None,max_order=None):
    s=st.session_state
    system=system or s.system;adc=adc or s.adc;vs=vs or s.voltage_sensor;cs=cs or s.current_sensor
    seed=s.seed if seed is None else seed
    # Run first, then commit the new state, only if the computation succeeds.
    max_order=s.monitor_max_order if max_order is None else max_order
    result=run_monitor(system,event,adc,vs,cs,seed,replace(monitor_for(system),max_harmonic=max_order))
    s.system=system;s.adc=adc;s.voltage_sensor=vs;s.current_sensor=cs;s.seed=seed
    s.event=event;s.run=result;s.monitor_max_order=max_order
    s.pop('report_bytes',None)
    s.pop("overview_span",None)
    s.run_id=EventLog(DB).save(event.kind if event else "healthy",configuration_dict(),
            result.detection.events,result.acquisition.voltage.clipping_percent,result.acquisition.current.clipping_percent)

def fig_style(fig,y_title,x_title="Time (s)",height=330):
    fig.update_layout(template="plotly_dark",paper_bgcolor="#182638",plot_bgcolor="#182638",
        margin=dict(l=55,r=18,t=28,b=45),height=height,
        legend=dict(orientation="h",y=1.08,x=0),font=dict(color="#e8eff7",size=12))
    fig.update_xaxes(title_text=x_title,gridcolor="#2f4055",zerolinecolor="#415368")
    fig.update_yaxes(title_text=y_title,gridcolor="#2f4055",zerolinecolor="#415368")
    return fig

def series(t,values,ytitle,events=(),height=330):
    fig=go.Figure()
    if np.ndim(values)==1:
        fig.add_scatter(x=t,y=values,mode="lines",name=ytitle,line=dict(color="#55c3b4"))
    else:
        for p,col in enumerate(COLORS):
            fig.add_scatter(x=t,y=values[:,p],mode="lines",name=f"Phase {PHASES[p]}",line=dict(color=col,width=1.8))
    for e in events:
        fig.add_vline(x=e.detected_s,line_dash="dot",line_color="#f1bd66",opacity=.6)
    return fig_style(fig,ytitle,height=height)

def chart(fig,key):
    st.plotly_chart(fig,width="stretch",key=key,config={"displaylogo":False})

def event_df(events):
    return pd.DataFrame([asdict(e) for e in events],columns=list(DetectedEvent.__dataclass_fields__))

def show_events(events):
    st.dataframe(event_df(events),hide_index=True,width="stretch")

def display(value,unit="",digits=2):
    return f"{value:,.{digits}f} {unit}".strip() if np.isfinite(value) else "Unavailable"

def header():
    st.title("Power quality monitor")
    s=st.session_state; r=s.run
    mode=NAMES[s.event.kind if s.event else "healthy"]
    st.caption(f"SIMULATED • {s.system.frequency_hz:g} Hz nominal • {s.system.sample_rate_hz:,} samples/s • {s.adc.bits}-bit ADC • {mode}")
    if r.acquisition.voltage.clipping_percent or r.acquisition.current.clipping_percent:
        st.error(f"ADC clipping: voltage {r.acquisition.voltage.clipping_percent:.2f}% / current {r.acquisition.current.clipping_percent:.2f}%. Measurements may be unreliable.")
    if any(e.recovery_status=="active_at_end" for e in r.detection.events):
        st.error("Disturbance remained active at record end.")
    elif r.detection.events:
        st.warning(f"{len(r.detection.events)} detected event(s) in this record.")
    elif not (r.acquisition.voltage.clipping_percent or r.acquisition.current.clipping_percent):
        st.success("No alarms recorded in this simulated record.")

def overview():
    s=st.session_state;r=s.run;m=r.measurements;d=r.detection;w=r.acquisition.measured
    st.subheader("Record summary")
    c=st.columns(4)
    c[0].metric("Mean phase voltage RMS",display(np.mean(m.phase_voltage_rms_v),"V"))
    c[1].metric("Mean phase current RMS",display(np.mean(m.current_rms_a),"A",3))
    c[2].metric("Total active power",display(m.total_active_w/1000,"kW",3))
    c[3].metric("Arithmetic power factor",display(m.arithmetic_total_pf,"",4))
    c=st.columns(4)
    c[0].metric("Fundamental Q (nominal fit)",display(m.total_fundamental_reactive_var/1000,"kvar",3))
    c[1].metric("Arithmetic apparent power",display(m.total_arithmetic_apparent_va/1000,"kVA",3))
    c[2].metric("Last quality frequency",display(d.frequency_hz[-1],"Hz",3))
    c[3].metric("Neutral current RMS",display(m.neutral_current_rms_a,"A",3))
    st.caption("Power and RMS cards describe the whole record, not a live grid. Reactive power uses the nominal-frequency fit; interpret cautiously during frequency deviation.")
    st.subheader("Waveforms and RMS monitoring")
    duration=s.system.duration_s
    # Default zoom: three nominal cycles; a disturbance defaults to its onset.
    start=0. if s.event is None else max(0.,min(s.event.start_s,duration-3/s.system.frequency_hz))
    stop=min(duration,start+3/s.system.frequency_hz)
    span=st.slider("Raw waveform interval (s)",0.,float(duration),(float(start),float(stop)),
                   step=min(.005,duration/100),key="overview_span")
    mask=(w.time_s>=span[0])&(w.time_s<=span[1])
    selected_events=tuple(e for e in d.events if span[0]<=e.detected_s<=span[1])
    detail=st.toggle("Magnify RMS variation",value=False,help="Auto-scale RMS charts to inspect small measurement noise. Otherwise use engineering-scale axes.")
    nominal=monitor_for(s.system)
    def rms_plot(t,values,label,nom):
        fig=series(t,values,label,d.events)
        if not detail:
            fig.update_yaxes(range=[0,1.12*max(float(np.max(values)),max(nom))])
        if not detail and label.startswith("Voltage"):
            fig.add_hline(y=.9*nom[0],line_dash="dash",line_color="#edbf61",opacity=.5)
            fig.add_hline(y=1.1*nom[0],line_dash="dash",line_color="#edbf61",opacity=.5)
        return fig
    left,right=st.columns(2)
    with left:
        st.markdown("**Instantaneous voltage**")
        chart(series(w.time_s[mask],w.voltage_v[mask],"Voltage (V)",selected_events),"raw_v")
        st.markdown("**Voltage RMS — full record**")
        chart(rms_plot(d.rms_time_s,d.voltage_rms_v,"Voltage RMS (V)",nominal.nominal_voltage_v),"rms_v")
    with right:
        st.markdown("**Instantaneous current**")
        chart(series(w.time_s[mask],w.current_a[mask],"Current (A)",selected_events),"raw_i")
        st.markdown("**Current RMS — full record**")
        chart(rms_plot(d.rms_time_s,d.current_rms_a,"Current RMS (A)",nominal.nominal_current_a),"rms_i")
    st.caption("Dotted vertical lines mark detection times; dashed amber lines mark voltage sag/swell entry thresholds on engineering-scale plots. RMS axes start at zero unless magnification is enabled.")
    st.markdown("**Total instantaneous power — selected waveform interval**")
    chart(series(w.time_s[mask],instantaneous_power(w)[mask].sum(axis=1),"Total power (W)",selected_events,height=280),"instant_power")
    with st.expander("Detailed phase measurements and energy"):
        st.dataframe(pd.DataFrame(phase_rows(r),columns=PHASE_HEADERS),hide_index=True,width="stretch")
        cols=st.columns(4)
        for col,lab,val in zip(cols,["Line AB","Line BC","Line CA"],m.line_voltage_rms_v): col.metric(lab,display(val,"V"))
        cols[3].metric("Net energy",display(m.energy_kwh,"kWh",8))
    st.subheader("Detected events")
    show_events(d.events)

def config_page():
    s=st.session_state;x=s.system
    st.subheader("Electrical system configuration")
    with st.form("system_settings"):
        a,b,c=st.columns(3)
        vn=a.number_input("Nominal phase voltage (V RMS)",50.,240.,float(x.phase_voltage_rms[0]),5.)
        f=b.selectbox("Nominal frequency (Hz)",[50,60],index=0 if x.frequency_hz==50 else 1)
        spc=c.selectbox("Samples per cycle",[128,256,512],index=[128,256,512].index(round(x.sample_rate_hz/x.frequency_hz)))
        duration=st.selectbox("Record duration (s)",[.5,1.,2.],index=[.5,1.,2.].index(x.duration_s))
        st.markdown("**Load parameters per phase**")
        cols=st.columns(3);rs=[];ls=[]
        for p in range(3):
            rs.append(cols[p].number_input(f"R{PHASES[p]} (Ω)",2.,50.,float(x.resistance_ohm[p]),.5))
            ls.append(cols[p].number_input(f"L{PHASES[p]} (mH)",0.,100.,float(x.inductance_h[p]*1000),1.)/1000)
        st.markdown("**Measurement acquisition**")
        a,b,c=st.columns(3)
        bits=a.selectbox("ADC resolution (bits)",[8,10,12,16],index=[8,10,12,16].index(s.adc.bits))
        ref=b.number_input("ADC reference (V)",2.5,5.,s.adc.reference_v,.1)
        seed=c.number_input("Noise seed",0,2**32-1,int(s.seed),1)
        a,b=st.columns(2)
        vscale=a.number_input("Voltage sensor ± peak range (V)",50.,800.,s.voltage_sensor.full_scale_peak,10.)
        iscale=b.number_input("Current sensor ± peak range (A)",5.,100.,s.current_sensor.full_scale_peak,1.)
        vnoise=a.number_input("Voltage noise RMS (V)",0.,5.,s.voltage_sensor.noise_std,.05)
        inoise=b.number_input("Current noise RMS (A)",0.,1.,s.current_sensor.noise_std,.01)
        vgain=a.number_input("Voltage gain error (%)",-5.,5.,s.voltage_sensor.gain_error*100,.1)/100
        igain=b.number_input("Current gain error (%)",-5.,5.,s.current_sensor.gain_error*100,.1)/100
        vbias=a.number_input("Voltage channel bias error (mV)",-100.,100.,s.voltage_sensor.bias_error_v*1000,1.)/1000
        ibias=b.number_input("Current channel bias error (mV)",-100.,100.,s.current_sensor.bias_error_v*1000,1.)/1000
        max_order=st.selectbox("Maximum harmonic order for alarm analysis",[7,11,15],index=[7,11,15].index(s.monitor_max_order))
        submitted=st.form_submit_button("Apply configuration and run healthy baseline",type="primary")
    if submitted:
        try:
            execute(None,SystemConfig(float(f),(vn,)*3,tuple(rs),tuple(ls),int(f*spc),duration),
                    ADCConfig(bits,ref),SensorConfig(vscale,vnoise,vgain,vbias),SensorConfig(iscale,inoise,igain,ibias),int(seed),max_order)
            st.rerun()
        except ValueError as e: st.error(str(e))

def disturbance_page():
    s=st.session_state; st.subheader("Disturbance simulator")
    kind=st.selectbox("Disturbance",["healthy",*KINDS],format_func=lambda x:NAMES[x],
                      index=["healthy",*KINDS].index(s.event.kind if s.event else "sag"),key="dist_kind")
    duration=s.system.duration_s
    with st.form("disturbance_settings"):
        if kind!="healthy":
            default=example_event(kind)
            phases=st.multiselect("Affected phases",list(PHASES),
                default=[PHASES[p] for p in default.phases],disabled=kind in ("frequency","interruption"),key=f"phases_{kind}")
            a,b=st.columns(2)
            start=a.number_input("Start time (s)",.001,float(duration-.001),min(.25,duration*.25),.01,format="%.3f",key=f"start_{duration}")
            end=b.number_input("End time (s)",.002,float(duration),min(.75,duration*.75),.01,format="%.3f",key=f"end_{duration}")
            bounds={"sag":(.01,.99,"Retained voltage (pu)"),"swell":(1.01,2.,"Voltage multiplier (pu)"),
              "overcurrent":(.01,.99,"Retained resistance (pu)"),"imbalance":(.5,.999,"Retained voltage (pu)"),
              "harmonics":(.01,.8,"Harmonic RMS / fundamental RMS"),"frequency":(-10.,10.,"Frequency offset (Hz)")}
            if kind in bounds:
                lo,hi,label=bounds[kind]
                magnitude=st.number_input(label,lo,hi,float(default.magnitude),.01,key=f"mag_{kind}")
            else: magnitude=0.
            order=st.selectbox("Harmonic order",[2,3,5,7,11,13,15],index=1) if kind=="harmonics" else 3
            if kind=="harmonics" and order>s.monitor_max_order:
                st.warning(f"Alarm analysis ends at order {s.monitor_max_order}; increase it in Configuration to detect this harmonic.")
        run=st.form_submit_button("Run simulation and record events",type="primary")
    if run:
        try:
            event=None if kind=="healthy" else Disturbance(kind,start,end,tuple(PHASES.index(p) for p in phases),magnitude,order)
            execute(event)
            st.rerun()
        except ValueError as e: st.error(str(e))
    if st.button("Reset to healthy",key="reset_healthy"):
        execute(None);st.rerun()
    r=s.run;w=r.acquisition.measured
    st.subheader("Acquired versus ideal waveform")
    selected=st.selectbox("Compare phase",list(PHASES)); p=PHASES.index(selected)
    from src.loads import simulate
    baseline=simulate(s.system)
    fig=go.Figure()
    fig.add_scatter(x=w.time_s,y=baseline.voltage_v[:,p],name="Healthy reference",line=dict(color="#8195ad",dash="dot"))
    fig.add_scatter(x=w.time_s,y=w.voltage_v[:,p],name="Acquired voltage",line=dict(color=COLORS[p]))
    for e in r.detection.events: fig.add_vline(x=e.detected_s,line_color="#edbf61",line_dash="dot")
    chart(fig_style(fig,"Voltage (V)",height=360),"compare")
    show_events(r.detection.events)

def quality():
    s=st.session_state;r=s.run;d=r.detection;w=r.acquisition.measured
    st.subheader("Quality metrics over time")
    left,right=st.columns(2)
    with left:
        chart(series(d.quality_time_s,d.frequency_hz,"Frequency (Hz)",d.events),"freq")
        chart(series(d.quality_time_s,d.voltage_thd_percent,"Voltage THD (%)",d.events),"vthd")
    with right:
        chart(series(d.quality_time_s,d.voltage_unbalance_percent,"Voltage VUF (%)",d.events),"vuf")
        chart(series(d.quality_time_s,d.current_thd_percent,"Current THD (%)",d.events),"ithd")
    st.caption("Gaps indicate unavailable or gated quality measurements; they are not zero distortion.")
    st.subheader("Selected spectral window")
    fs=s.system.sample_rate_hz;n=round(6*fs/s.system.frequency_hz)
    lo=n/fs/2;hi=s.system.duration_s-lo
    center=st.slider("Window center (s)",float(lo),float(hi),float((lo+hi)/2),step=.001)
    start=min(len(w.time_s)-n,max(0,round(center*fs)-n//2))
    v=w.voltage_v[start:start+n];i=w.current_a[start:start+n]
    f=estimate_frequency(v,fs,s.system.frequency_hz)
    spec=fft_spectrum(v,fs)
    mask=spec.frequencies_hz<=min(1000,fs/2)
    chart(series(spec.frequencies_hz[mask],spec.rms_amplitude[mask],"FFT bin amplitude (V RMS)",height=370).update_xaxes(title_text="Frequency (Hz)"),"spectrum")
    if not np.isfinite(f): st.warning("Fundamental frequency unavailable for this window.");return
    order=min(15,int((fs/2-1)/f))
    vh=harmonic_analysis(v,fs,f,order);ih=harmonic_analysis(i,fs,f,order)
    seq=sequence_components(vh.phasors_rms[0])
    current_seq=sequence_components(ih.phasors_rms[0])
    c=st.columns(4)
    c[0].metric("Estimated frequency",display(f,"Hz",3))
    c[1].metric("Positive sequence",display(abs(seq.positive),"V"))
    c[2].metric("Negative sequence",display(abs(seq.negative),"V"))
    c[3].metric("Zero sequence",display(abs(seq.zero),"V"))
    c=st.columns(4)
    c[0].metric("Current positive sequence",display(abs(current_seq.positive),"A",3))
    c[1].metric("Current negative sequence",display(abs(current_seq.negative),"A",3))
    c[2].metric("Current zero sequence",display(abs(current_seq.zero),"A",3))
    c[3].metric("Current sequence unbalance",display(current_seq.unbalance_percent,"%",3))
    st.caption("Selected exploratory window; transitional waveforms may produce misleading spectral estimates. Phasor reference is the start of the window.")
    left,right=st.columns(2)
    with left:
        h=go.Figure()
        for p,col in enumerate(COLORS):
            h.add_bar(x=vh.orders,y=vh.amplitudes_rms[:,p],name=f"Phase {PHASES[p]}",marker_color=col)
        chart(fig_style(h,"Harmonic amplitude (V RMS)","Harmonic order"),"harmonic_bars")
    with right:
        ph=go.Figure()
        for p,col in enumerate(COLORS):
            z=vh.phasors_rms[0,p]
            ph.add_scatter(x=[0,z.real],y=[0,z.imag],mode="lines+markers",name=f"Phase {PHASES[p]}",line=dict(color=col,width=3))
        ph=fig_style(ph,"Imaginary (V RMS)","Real (V RMS)")
        ph.update_yaxes(scaleanchor="x",scaleratio=1)
        chart(ph,"phasors")
    st.dataframe(pd.DataFrame({"Phase":list(PHASES),"Voltage THD (%)":vh.thd_percent,"Current THD (%)":ih.thd_percent}),hide_index=True)

def history():
    st.subheader("SQLite event history")
    log=EventLog(DB)
    a,b=st.columns(2);kind=a.selectbox("Event type",["All",*KINDS]);phase=b.selectbox("Phase",["All","A","B","C","ABC"])
    rows=log.history(None if kind=="All" else kind,None if phase=="All" else phase)
    frame=pd.DataFrame(rows)
    st.dataframe(frame,width="stretch",hide_index=True)
    st.download_button("Download filtered events CSV",frame.to_csv(index=False),"event_history.csv","text/csv")
    st.subheader("Recorded simulations")
    st.dataframe(pd.DataFrame(log.runs()),hide_index=True,width="stretch")

def verification():
    st.subheader("Monte Carlo verification")
    path=VERIFICATION/"summary.json"
    if not path.exists():
        st.info("No experiment results found. Run python -m src.monte_carlo --workers 4 from Terminal.");return
    data=json.loads(path.read_text());r=data["evaluation"]
    c=st.columns(4)
    c[0].metric("Evaluation scenarios",r["n"])
    c[1].metric("Binary alarm F1",f"{r['f1']:.1%}" if r["f1"] is not None else "N/A")
    c[2].metric("Strict event recall",f"{r['strict_recall']:.1%}" if r["strict_recall"] is not None else "N/A")
    c[3].metric("False alarm rate (healthy)",f"{r['false_alarm_rate']:.1%}" if r["false_alarm_rate"] is not None else "N/A")
    st.caption(f"Frozen thresholds • evaluation seed {data['evaluation_seed']} • independent pilot seed {data['pilot_seed']}. First alarm label ≠ strict event match.")
    labels=r["labels"];matrix=r["confusion_matrix"]
    fig=go.Figure(go.Heatmap(z=matrix,x=labels,y=labels,text=matrix,texttemplate="%{text}",
                             colorscale="Teal",colorbar=dict(title="Cases")))
    fig_style(fig,"Injected label","First detected label",height=490);fig.update_yaxes(autorange="reversed")
    chart(fig,"confusion")
    st.dataframe(pd.DataFrame(r["per_kind"]),hide_index=True,width="stretch")
    f=VERIFICATION/"evaluation_cases.csv"
    if f.exists():
        rows=pd.read_csv(f);hit=rows[rows["matched"]==1]
        a,b=st.columns(2)
        with a:
            fig=go.Figure(go.Histogram(x=hit["latency_ms"],marker_color="#55c3b4",nbinsx=24))
            chart(fig_style(fig,"Matched events","Latency (ms)"),"latency")
        with b:
            fig=go.Figure(go.Histogram(x=rows["voltage_rms_mae_v"],marker_color="#67a6fd",nbinsx=24))
            chart(fig_style(fig,"Cases","Voltage RMS MAE (V)"),"errors")
        st.download_button("Download evaluation cases",f.read_bytes(),"evaluation_cases.csv","text/csv")
    st.subheader("Paired ADC resolution study")
    frame=pd.DataFrame([{k:c[k] for k in ("bits","n","voltage_quantization_rmse_v","current_quantization_rmse_a",
        "voltage_rms_mae_v","frequency_abs_error_hz","thd_abs_error_pp","strict_recall")} for c in data["paired_adc"]])
    st.dataframe(frame,hide_index=True,width="stretch")
    fig=go.Figure(go.Scatter(x=frame.bits,y=frame.voltage_quantization_rmse_v,mode="lines+markers",line=dict(color="#55c3b4")))
    chart(fig_style(fig,"Voltage quantization RMSE (V)","ADC resolution (bits)").update_yaxes(type="log"),"adc_comparison")

def reports():
    s=st.session_state;r=s.run;m=r.measurements
    st.subheader("Engineering data exports")
    st.caption("Export the current simulated record, measured results, events and frozen verification benchmark.")
    if st.button("Prepare Excel report",type="primary"):
        with st.spinner("Generating formatted workbook…"):
            st.session_state.report_bytes=workbook_bytes(r,configuration_dict(),load_verification(VERIFICATION/"summary.json"))
    if "report_bytes" in st.session_state:
        st.download_button("Download engineering report (.xlsx)",st.session_state.report_bytes,
                           "engineering_report.xlsx","application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    w=r.acquisition.measured
    frame=pd.DataFrame(np.column_stack((w.time_s,w.voltage_v,w.current_a)),columns=["time_s","va_v","vb_v","vc_v","ia_a","ib_a","ic_a"])
    st.download_button("Download acquired samples CSV",frame.to_csv(index=False),"samples.csv","text/csv")
    st.download_button("Download detected events CSV",event_df(r.detection.events).to_csv(index=False),"events.csv","text/csv")
    st.download_button("Download configuration JSON",json.dumps(configuration_dict(),indent=2),"configuration.json","application/json")
    metrics=pd.DataFrame(phase_rows(r),columns=PHASE_HEADERS)
    st.dataframe(metrics,hide_index=True,width="stretch")
    st.download_button("Download phase measurement CSV",metrics.to_csv(index=False),"measurements.csv","text/csv")

initialize()
st.sidebar.markdown("### Power quality")
st.sidebar.caption("Three-phase · simulation only")
page=st.sidebar.radio("Navigate",["System overview","Configuration","Disturbance simulator","Power quality analysis",
                                  "Event history","Verification","Engineering reports"],label_visibility="collapsed")
st.sidebar.divider()
st.sidebar.write(f"ADC: {st.session_state.adc.bits} bit")
st.sidebar.caption("No live electrical connection")
header()
{"System overview":overview,"Configuration":config_page,"Disturbance simulator":disturbance_page,
 "Power quality analysis":quality,"Event history":history,"Verification":verification,"Engineering reports":reports}[page]()
