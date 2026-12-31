"""Build a new Excel snapshot; never overwrite an analyst's working workbook."""
import argparse
from pathlib import Path
import pandas as pd
import xlsxwriter

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "analytics/excel/Power_Quality_Engineering_Analytics.xlsx"

def build(source, output):
    source, output = Path(source), Path(output)
    if output.exists():
        raise FileExistsError(f"{output} already exists. Choose another --output path.")
    frames = {k: pd.read_csv(source / f"{k}.csv") for k in
              ("scenarios", "events", "measurements", "disturbance_types", "verification_summary", "adc_paired")}
    s,e,m,t,ref,a = frames.values()
    refs = dict(zip(ref.metric, ref.value))
    counts = {k: int(s[k].sum()) for k in ("tp","tn","fp","fn","disturbance","matched","strict_miss","alarm_count","unmatched_alerts")}
    tp,tn,fp,fn = (counts[k] for k in ("tp","tn","fp","fn"))
    div = lambda n,d: n/d if d else float("nan")
    actual = dict(n=len(s), disturbances=counts["disturbance"], tp=tp, tn=tn, fp=fp, fn=fn,
                  precision=div(tp,tp+fp), recall=div(tp,tp+fn), f1=div(2*tp,2*tp+fp+fn),
                  false_alarm_rate=div(fp,tn+fp), missed_detection_rate=div(fn,tp+fn),
                  matched_events=counts["matched"], strict_misses=counts["strict_miss"],
                  alerts=counts["alarm_count"], unmatched_alerts=counts["unmatched_alerts"],
                  strict_recall=div(counts["matched"],counts["disturbance"]),
                  strict_alert_precision=div(counts["matched"],counts["alarm_count"]),
                  latency_mean_ms=s.latency_ms.mean(), latency_std_ms=s.latency_ms.std(ddof=1),
                  latency_max_ms=s.latency_ms.max(), latency_p95_ms=s.latency_ms.quantile(.95),
                  accuracy=div(tp+tn,len(s)), first_label_accuracy=s.first_label_correct.mean())
    for k in refs:
        if k not in actual: actual[k]=s[k].mean()
    for k,v in refs.items():
        if pd.isna(actual[k]) or abs(actual[k]-v)>1e-8:
            raise ValueError(f"Reference mismatch: {k}: {actual[k]} vs {v}")
    output.parent.mkdir(parents=True, exist_ok=True)
    w = xlsxwriter.Workbook(output, {"use_future_functions": True, "strings_to_formulas": False})
    w.set_calc_mode("auto")
    navy, blue, teal, pale = "#20364D", "#547DA2", "#26766F", "#EAF0F5"
    def fmt(**kw):
        return w.add_format(dict(font_name="Helvetica Neue", font_size=10, valign="vcenter", **kw))
    body=fmt(); num=fmt(num_format="0.0000"); integer=fmt(num_format="#,##0")
    pct=fmt(num_format="0.0%"); ms=fmt(num_format="0.00"); small=fmt(num_format="0.000000")
    title=w.add_format({"font_name":"Helvetica Neue","font_size":14,"bold":True,"font_color":navy,"bottom":1,"bottom_color":blue,"valign":"vcenter"})
    head=fmt(bg_color=pale,font_color=navy,bold=True,text_wrap=True)
    note=fmt(font_color="#526477",text_wrap=True)
    driver=fmt(font_color="#2455A4",bg_color="#EDF5FF",num_format="0.00")
    good=fmt(bg_color="#E1F2E7",font_color="#17683B")
    bad=fmt(bg_color="#FCE4E0",font_color="#A92E25")
    warn=fmt(bg_color="#FFF0D2",font_color="#8E5C00")
    klabel=fmt(bg_color=navy,font_color="white",bold=True,text_wrap=True)
    kfmt={f:fmt(bg_color=pale,font_color=navy,bold=True,num_format=n) for f,n in
          [("count","#,##0"),("percent","0.0%"),("ms","0.00"),("error","0.0000")]}
    names=["Executive Dashboard","Electrical Performance Analysis","Detection Performance","PivotTable Analysis","Raw Scenario Data","Event and Disturbance Log","Phase Measurements","Paired ADC","Configuration","Reference Metrics","Data Validation","START.HERE"]
    sheets={n:w.add_worksheet(n) for n in names}
    def setup(name, desc, last=9):
        q=sheets[name]; q.hide_gridlines(2); q.set_default_row(15); q.set_column("A:A",2)
        q.set_column(1,last,16,body); q.set_row(1,25)
        q.write(1,1,name,title)
        for c in range(2,last+1): q.write_blank(1,c,None,title)
        q.write(2,1,name,note); q.merge_range(3,1,3,last,desc,note); q.set_row(3,30)
        q.set_landscape(); q.fit_to_pages(1,0)
        return q
    def header(q,row,labels,start=1):
        q.set_row(row,32)
        for j,label in enumerate(labels,start): q.write(row,j,label,head)
    def f(q,row,col,formula,value,style=num):
        if pd.isna(value): value=""
        q.write_formula(row,col,formula,style,value)
    def raw(name,key,table):
        d=frames[key]; q=setup(name, f"Source: analytics/datasets/{key}.csv • simulated • blanks = not applicable",min(8,max(7,len(d.columns))))
        q.set_tab_color(blue)
        records=[[None if pd.isna(x) else x for x in row] for row in d.itertuples(index=False,name=None)]
        cols=[]
        for j,c in enumerate(d.columns,1):
            isid=c.endswith("_id") or c in ("run_id","scenario_id","event_id","measurement_id")
            width= min(56 if isid else 30,max(14, len(c)*0.85+3, min(52,max((len(str(x)) for x in d[c].dropna().head(100)),default=0)+2) if not pd.api.types.is_numeric_dtype(d[c]) else 0))
            style=integer if pd.api.types.is_integer_dtype(d[c]) else small if pd.api.types.is_numeric_dtype(d[c]) else body
            q.set_column(j,j,width,style)
            cols.append({"header":c,"header_format":head})
        q.add_table(5,1,5+len(d),len(d.columns),{"name":table,"data":records,"columns":cols,"style":"Table Style Medium 2"})
        q.set_row(5,34); q.freeze_panes(6,3)
        q.set_landscape()
        return q
    for name,key,tab in [("Raw Scenario Data","scenarios","tblScenarios"),("Event and Disturbance Log","events","tblEvents"),("Phase Measurements","measurements","tblMeasurements"),("Paired ADC","adc_paired","tblPairedADC"),("Reference Metrics","verification_summary","tblReference")]:
        q=raw(name,key,tab); d=frames[key]
        for field,values in [("binary_outcome",["FN","FP"]),("alert_outcome",["unmatched"]),("severity",["high"]),("strict_miss",[1])]:
            if field in d:
                j=d.columns.get_loc(field)+1
                for val in values:
                    q.conditional_format(6,j,5+len(d),j,{"type":"cell","criteria":"equal to","value":f'"{val}"' if isinstance(val,str) else val,"format":warn if val=="unmatched" else bad})
    cfg=raw("Configuration","disturbance_types","tblDisturbanceTypes")
    cfg.set_column("B:B",24); cfg.set_column("D:D",55); cfg.set_column("F:F",35); cfg.set_column("G:G",16); cfg.set_column("H:H",60)
    header(cfg,5,["Reporting parameter","Value","Meaning"],5)
    settings=[("Voltage deviation limit (%)",10,"Absolute whole-record phase RMS deviation; illustrative only"),("Current deviation limit (%)",20,"Absolute whole-record phase RMS deviation; illustrative only"),("Nominal frequency (Hz)",60,"Simulation reference"),("Frequency deviation (Hz)",0.2,"Illustrative clean-window reporting threshold")]
    for i,(label,v,desc) in enumerate(settings,6):
        cfg.write(i,5,label,body); cfg.write(i,6,v,driver); cfg.write(i,7,desc,note); cfg.set_row(i,30)
    cfg.data_validation("G7:G8",{"validate":"decimal","criteria":"between","minimum":0,"maximum":100})
    cfg.data_validation("G9",{"validate":"decimal","criteria":"between","minimum":1,"maximum":1000})
    cfg.data_validation("G10",{"validate":"decimal","criteria":">=","value":0})
    for label,cell in [("VoltageLimit","G7"),("CurrentLimit","G8"),("NominalHz","G9"),("FrequencyLimit","G10")]: w.define_name(label,f"=Configuration!${cell[0]}${cell[1:]}")
    settings_notes=["TP: disturbed case generated any alert; TN: healthy case generated none.","FP: healthy case generated any alert; FN: disturbed case generated none.","Strict match: one qualifying class/phase event per disturbed scenario.","Unmatched alert may be a secondary effect, not necessarily a physical false alarm.","Source sample rate 15,360 Hz; 256 samples/cycle at 60 Hz; ADC bits vary.","Reference voltage 120 V phase-to-neutral; randomized source amplitude.","See docs/analytics/data_model.md for complete field dictionary and units."]
    for i,line in enumerate(settings_notes,12): cfg.merge_range(i,5,i,7,line,note); cfg.set_row(i,30)
    # Detection build: all summary values recomputed from table fields.
    d=setup("Detection Performance","Binary outcomes count scenarios; strict matching counts alerts, not just any alarm.",9)
    d.set_column("B:B",31); d.set_column("C:C",19); d.set_column("D:I",17)
    header(d,5,["Metric","Value","Definition"])
    rows={}
    specs=[
      ("n","Scenarios","=COUNTA(tblScenarios[scenario_id])","count","One row per simulation"),
      ("disturbances","Disturbed scenarios","=SUM(tblScenarios[disturbance])","count","Ground truth"),
      ("tp","True positives","=SUM(tblScenarios[tp])","count","Any alarm on disturbance"),
      ("tn","True negatives","=SUM(tblScenarios[tn])","count","Healthy with no alarm"),
      ("fp","False positives","=SUM(tblScenarios[fp])","count","Healthy with alarm"),
      ("fn","False negatives","=SUM(tblScenarios[fn])","count","Disturbed with no alarm"),
      ("precision","Binary precision","=IF(C9+C11=0,\"\",C9/(C9+C11))","percent","TP / (TP + FP)"),
      ("recall","Binary recall","=IF(C9+C12=0,\"\",C9/(C9+C12))","percent","TP / (TP + FN)"),
      ("f1","Binary F1","=IF(2*C9+C11+C12=0,\"\",2*C9/(2*C9+C11+C12))","percent","2TP / (2TP + FP + FN)"),
      ("false_alarm_rate","False alarm rate","=IF(C10+C11=0,\"\",C11/(C10+C11))","percent","FP / (TN + FP)"),
      ("missed_detection_rate","Miss rate","=IF(C9+C12=0,\"\",C12/(C9+C12))","percent","FN / (TP + FN)"),
      ("matched_events","Strict matched alerts","=SUM(tblScenarios[matched])","count","One qualifying class/phase alert"),
      ("strict_misses","Strict misses","=SUM(tblScenarios[strict_miss])","count","Disturbance minus strict match"),
      ("alerts","Total alerts","=SUM(tblScenarios[alarm_count])","count","All detector alerts"),
      ("unmatched_alerts","Unmatched alerts","=SUM(tblScenarios[unmatched_alerts])","count","Not necessarily false alarms"),
      ("strict_recall","Strict recall","=IF(C8=0,\"\",C18/C8)","percent","Strict matches / disturbances"),
      ("strict_alert_precision","Strict alert precision","=IF(C20=0,\"\",C18/C20)","percent","Strict matches / actual alerts"),
      ("latency_mean_ms","Mean latency (ms)","=IF(COUNT(tblScenarios[latency_ms])=0,\"\",AVERAGE(tblScenarios[latency_ms]))","ms","Matched alerts only"),
      ("latency_std_ms","Latency std dev (ms)","=IF(COUNT(tblScenarios[latency_ms])=0,\"\",STDEV.S(tblScenarios[latency_ms]))","ms","Sample, benchmark convention"),
      ("latency_max_ms","Maximum latency (ms)","=IF(COUNT(tblScenarios[latency_ms])=0,\"\",MAX(tblScenarios[latency_ms]))","ms","Matched alerts only"),
      ("latency_p95_ms","P95 latency (ms)","=IF(COUNT(tblScenarios[latency_ms])=0,\"\",PERCENTILE.INC(tblScenarios[latency_ms],0.95))","ms","Matched alerts only"),
      ("accuracy","Binary accuracy","=IF(C7=0,\"\",(C9+C10)/C7)","percent","(TP + TN) / scenarios"),
      ("first_label_accuracy","First label accuracy","=AVERAGE(tblScenarios[first_label_correct])","percent","First label equals truth")]
    styles={"count":integer,"percent":pct,"ms":ms}
    for i,(key,label,formula,typ,desc) in enumerate(specs,6):
        rows[key]=i+1; d.write(i,1,label,body); f(d,i,2,formula,actual[key],styles[typ]); d.merge_range(i,3,i,8,desc,note)
    def breakdown(start,field,groups):
        header(d,start,[field,"Scenarios","Disturbed","Binary TP","Strict hit","Strict recall","Mean latency (ms)","Strict miss"])
        for i,g in enumerate(groups,start+1):
            r=i+1; sub=s[s[field]==g]; d.write(i,1,g,body)
            f(d,i,2,f'=COUNTIF(tblScenarios[{field}],B{r})',len(sub),integer)
            for j,col in [(3,"disturbance"),(4,"tp"),(5,"matched"),(8,"strict_miss")]:
                f(d,i,j,f'=SUMIF(tblScenarios[{field}],B{r},tblScenarios[{col}])',sub[col].sum(),integer)
            f(d,i,6,f'=IF(D{r}=0,"",F{r}/D{r})',sub.matched.sum()/sub.disturbance.sum() if sub.disturbance.sum() else "",pct)
            f(d,i,7,f'=IF(COUNTIFS(tblScenarios[{field}],B{r},tblScenarios[matched],1)=0,"",AVERAGEIFS(tblScenarios[latency_ms],tblScenarios[{field}],B{r},tblScenarios[matched],1))',sub.latency_ms.mean(),ms)
        return start+1,start+len(groups)
    cat=breakdown(31,"truth",list(t.disturbance_type))
    noise=breakdown(43,"noise_band_v",["0–<0.2","0.2–<0.4","0.4+"])
    bits=breakdown(49,"bits",[8,10,12,16])
    header(d,56,["Ground truth","Predicted alarm","Predicted no alarm"])
    d.write(57,1,"Disturbed",body); d.write(58,1,"Healthy",body)
    for i,j,key in [(57,2,"tp"),(57,3,"fn"),(58,2,"fp"),(58,3,"tn")]: f(d,i,j,f"=C{rows[key]}",actual[key],integer)
    header(d,61,["Alert severity","Alerts","Strict matches","Unmatched"])
    for i,g in enumerate(["warning","high"],62):
        sub=e[e.severity==g]; d.write(i,1,g,body); r=i+1
        f(d,i,2,f'=COUNTIF(tblEvents[severity],B{r})',len(sub),integer)
        f(d,i,3,f'=SUMIF(tblEvents[severity],B{r},tblEvents[strict_match])',sub.strict_match.sum(),integer)
        f(d,i,4,f'=C{r}-D{r}',len(sub)-sub.strict_match.sum(),integer)
    d.merge_range("B66:I67","Severity belongs to detected alerts only. Missed cases have no alert severity; do not calculate severity-specific scenario recall.",note)
    # Electrical build
    el=setup("Electrical Performance Analysis","Whole-record RMS/power; clean-window frequency and THD. Independent trials, not chronological time-series.",8)
    el.set_column("B:B",39); el.set_column("C:C",19); el.set_column("D:H",18)
    header(el,5,["Metric","Value","Unit / interpretation"])
    electrical=[
      ("voltage_rms_mae_v","Voltage RMS MAE","V"),("current_rms_mae_a","Current RMS MAE","A"),
      ("frequency_abs_error_hz","Clean frequency absolute error","Hz"),("thd_abs_error_pp","Clean voltage THD error","percentage points"),
      ("active_power_w","Mean active power per scenario","W"),("fundamental_reactive_var","Mean fundamental reactive power","var"),
      ("arithmetic_apparent_va","Mean arithmetic apparent power","VA"),("arithmetic_power_factor","Mean arithmetic PF","ratio"),
      ("whole_record_voltage_vuf_pct","Mean whole-record voltage VUF","%"),("clean_mean_voltage_thd_pct","Mean clean voltage THD","%"),
      ("clean_frequency_hz","Mean clean frequency","Hz"),("voltage_total_rmse_v","Voltage reconstruction RMSE","V"),
      ("current_total_rmse_a","Current reconstruction RMSE","A")]
    erows={}
    for i,(key,label,unit) in enumerate(electrical,6):
        erows[key]=i+1; el.write(i,1,label,body); f(el,i,2,f'=AVERAGE(tblScenarios[{key}])',s[key].mean(),small); el.write(i,3,unit,body)
    header(el,20,["Phase","Mean voltage (V)","Mean current (A)","Voltage MAE (V)","Current MAE (A)","Voltage flags","Current flags"])
    for i,g in enumerate(["A","B","C"],21):
        sub=m[m.phase==g]; r=i+1; el.write(i,1,g,body)
        for j,key in enumerate(["measured_voltage_rms_v","measured_current_rms_a","voltage_abs_error_v","current_abs_error_a"],2):
            f(el,i,j,f'=AVERAGEIF(tblMeasurements[phase],B{r},tblMeasurements[{key}])',sub[key].mean(),num)
        for j,key,lim,nam in [(6,"voltage_deviation_pct",10,"VoltageLimit"),(7,"current_deviation_pct",20,"CurrentLimit")]:
            f(el,i,j,f'=COUNTIFS(tblMeasurements[phase],B{r},tblMeasurements[{key}],">"&{nam})+COUNTIFS(tblMeasurements[phase],B{r},tblMeasurements[{key}],"<"&-{nam})',(sub[key].abs()>lim).sum(),integer)
    el.write("B26","Clean frequency flags",body)
    f(el,25,2,'=COUNTIF(tblScenarios[clean_frequency_hz],">"&(NominalHz+FrequencyLimit))+COUNTIF(tblScenarios[clean_frequency_hz],"<"&(NominalHz-FrequencyLimit))',((s.clean_frequency_hz-60).abs()>0.2).sum(),integer)
    el.merge_range("B27:H28","Flags are educational reporting thresholds only. Whole-record deviation is not event-window severity.",note)
    header(el,29,["Voltage RMS MAE bin (V)","Scenarios","Lower bound","Upper bound"])
    bins=[0,0.05,0.1,0.2,0.4,0.8]
    for i,lo in enumerate(bins,30):
        hi=bins[i-29] if i-29<len(bins) else None; r=i+1
        el.write(i,1,f"{lo:g}–<{hi:g}" if hi is not None else f"{lo:g}+",body); el.write(i,3,lo,num)
        if hi is not None: el.write(i,4,hi,num)
        f(el,i,2,f'=COUNTIFS(tblScenarios[voltage_rms_mae_v],">="&D{r},tblScenarios[voltage_rms_mae_v],"<"&E{r})' if hi is not None else f'=COUNTIF(tblScenarios[voltage_rms_mae_v],">="&D{r})',((s.voltage_rms_mae_v>=lo)&((s.voltage_rms_mae_v<hi) if hi is not None else True)).sum(),integer)
    header(el,38,["ADC bits (paired)","Cases","Voltage quant RMSE (V)","Current quant RMSE (A)","Voltage total RMSE (V)","Current total RMSE (A)"])
    for i,b in enumerate([8,10,12,16],39):
        sub=a[a.bits==b]; r=i+1; el.write(i,1,b,integer); f(el,i,2,f'=COUNTIF(tblPairedADC[bits],B{r})',len(sub),integer)
        for j,k in enumerate(["voltage_quantization_rmse_v","current_quantization_rmse_a","voltage_total_rmse_v","current_total_rmse_a"],3):
            f(el,i,j,f'=AVERAGEIF(tblPairedADC[bits],B{r},tblPairedADC[{k}])',sub[k].mean(),num)
    header(el,45,["Statistical exercise","Value"])
    for i,(label,formula,val) in enumerate([
       ("Median matched latency (ms)","=MEDIAN(tblScenarios[latency_ms])",s.latency_ms.median()),
       ("Minimum matched latency (ms)","=MIN(tblScenarios[latency_ms])",s.latency_ms.min()),
       ("Sample latency std dev (ms)","=STDEV.S(tblScenarios[latency_ms])",s.latency_ms.std()),
       ("Noise vs voltage RMS MAE correlation","=CORREL(tblScenarios[voltage_noise_std],tblScenarios[voltage_rms_mae_v])",s.voltage_noise_std.corr(s.voltage_rms_mae_v))],46):
        el.write(i,1,label,body); f(el,i,2,formula,val,num)
    # Audit build: compare source metrics and structural controls.
    au=setup("Data Validation","Reference checks use full precision, not displayed rounding. All should be PASS.",6)
    au.set_column("B:B",43); au.set_column("C:E",21); au.set_column("F:F",15); au.set_column("G:G",32)
    header(au,5,["Metric / check","Excel actual","Reference","Difference","Status","Basis"])
    checks=[]
    for k,r in rows.items():
        checks.append((k,f"='Detection Performance'!C{r}",refs[k],k))
    for k,r in erows.items():
        if k in refs: checks.append((k,f"='Electrical Performance Analysis'!C{r}",refs[k],k))
    for k in refs:
        if k not in {x[0] for x in checks}:
            checks.append((k,f'=AVERAGE(tblScenarios[{k}])',refs[k],k))
    structural=[
       ("Duplicate scenario IDs",'=SUMPRODUCT(--(COUNTIF(tblScenarios[scenario_id],tblScenarios[scenario_id])>1))',0),
       ("Duplicate event IDs",'=SUMPRODUCT(--(COUNTIF(tblEvents[event_id],tblEvents[event_id])>1))',0),
       ("Duplicate measurement IDs",'=SUMPRODUCT(--(COUNTIF(tblMeasurements[measurement_id],tblMeasurements[measurement_id])>1))',0),
       ("Missing scenario ID",'=COUNTBLANK(tblScenarios[scenario_id])',0),
       ("Missing expected class",'=COUNTBLANK(tblScenarios[truth])',0),
       ("Invalid expected class",'=SUMPRODUCT(--(COUNTIF(tblDisturbanceTypes[disturbance_type],tblScenarios[truth])=0))',0),
       ("Invalid predicted class",'=SUMPRODUCT(--(COUNTIF(tblDisturbanceTypes[disturbance_type],tblScenarios[predicted])=0))',0),
       ("Negative RMS voltage/current",'=COUNTIF(tblMeasurements[measured_voltage_rms_v],"<0")+COUNTIF(tblMeasurements[measured_current_rms_a],"<0")',0),
       ("Missing measured voltage/current",'=COUNTBLANK(tblMeasurements[measured_voltage_rms_v])+COUNTBLANK(tblMeasurements[measured_current_rms_a])',0),
       ("Negative event durations",'=COUNTIF(tblEvents[duration_s],"<0")',0),
       ("Orphan event scenario IDs",'=SUMPRODUCT(--(COUNTIF(tblScenarios[scenario_id],tblEvents[scenario_id])=0))',0),
       ("Orphan phase scenario IDs",'=SUMPRODUCT(--(COUNTIF(tblScenarios[scenario_id],tblMeasurements[scenario_id])=0))',0),
       ("Wrong phase rows per scenario",'=SUMPRODUCT(--(COUNTIF(tblMeasurements[scenario_id],tblScenarios[scenario_id])<>3))',0),
       ("Event count mismatch by scenario",'=SUMPRODUCT(--(COUNTIF(tblEvents[scenario_id],tblScenarios[scenario_id])<>tblScenarios[alarm_count]))',0),
       ("Missing matched latency",'=COUNTIFS(tblScenarios[matched],1,tblScenarios[latency_ms],"")',0),
       ("Binary flags mismatch",'=SUMPRODUCT(--((tblScenarios[tp]+tblScenarios[tn]+tblScenarios[fp]+tblScenarios[fn])<>1))',0),
       ("Unexpected event unit",'=COUNTA(tblEvents[event_id])-SUM(COUNTIF(tblEvents[unit],{"V","A","Hz","% voltage THD","% VUF","% nominal"}))',0),
       ("Reference record count",'=COUNTA(tblReference[metric])',len(ref)),
       ("Strict event count mismatch",'=SUM(tblEvents[strict_match])-SUM(tblScenarios[matched])',0),
       ("Scenario count vs phase records",'=COUNTA(tblMeasurements[measurement_id])-3*COUNTA(tblScenarios[scenario_id])',0)]
    allowed=set(t.disturbance_type)
    structural_actual=[
       s.scenario_id.duplicated(keep=False).sum(),e.event_id.duplicated(keep=False).sum(),m.measurement_id.duplicated(keep=False).sum(),
       s.scenario_id.isna().sum(),s.truth.isna().sum(),(~s.truth.isin(allowed)).sum(),(~s.predicted.isin(allowed)).sum(),
       (m.measured_voltage_rms_v<0).sum()+(m.measured_current_rms_a<0).sum(),
       m.measured_voltage_rms_v.isna().sum()+m.measured_current_rms_a.isna().sum(),(e.duration_s<0).sum(),
       (~e.scenario_id.isin(s.scenario_id)).sum(),(~m.scenario_id.isin(s.scenario_id)).sum(),
       (s.scenario_id.map(m.scenario_id.value_counts()).fillna(0)!=3).sum(),
       (s.scenario_id.map(e.scenario_id.value_counts()).fillna(0)!=s.alarm_count).sum(),
       ((s.matched==1)&s.latency_ms.isna()).sum(),
       (s[["tp","tn","fp","fn"]].sum(axis=1)!=1).sum(),
       (~e.unit.isin(["V","A","Hz","% voltage THD","% VUF","% nominal"])).sum(),
       len(ref),e.strict_match.sum()-s.matched.sum(),len(m)-3*len(s)]
    structural_values={}
    for (label,formula,expected), value in zip(structural,structural_actual):
        structural_values[label]=int(value)
        if value!=expected: raise ValueError(f"Structural check failed: {label}: {value}")
        checks.append((label,formula,expected,None))
    for i,(label,formula,expected,key) in enumerate(checks,6):
        r=i+1; au.write(i,1,label,body); f(au,i,2,formula,actual[key] if key else structural_values[label],small)
        if key: f(au,i,3,f'=INDEX(tblReference[value],MATCH(B{r},tblReference[metric],0))',expected,small)
        else: au.write(i,3,expected,integer)
        f(au,i,4,f'=C{r}-D{r}',(actual[key] if key else structural_values[label])-expected,small); f(au,i,5,f'=IF(ABS(E{r})<=1E-8,"PASS","FAIL")',"PASS",body)
        au.write(i,6,"Python verification" if key else "Structural invariant",note)
    au.conditional_format(6,5,5+len(checks),5,{"type":"text","criteria":"containing","value":"FAIL","format":bad})
    au.conditional_format(6,5,5+len(checks),5,{"type":"text","criteria":"containing","value":"PASS","format":good})
    au.write("B5","Overall validation",head); f(au,4,2,f'=IF(COUNTIF(F7:F{6+len(checks)},"PASS")=ROWS(F7:F{6+len(checks)}),"PASS","FAIL")',"PASS",good)
    # Dashboard links to builds; chart sources remain native cell references.
    db=setup("Executive Dashboard","SIMULATED • Held-out Monte Carlo evaluation • 1,000 independent trials, not live grid measurements.",13)
    db.set_column("B:M",12)
    dashboard=[
      ("Scenarios","n","count"),("Disturbances","disturbances","count"),("Strict detections","matched_events","count"),("Strict misses","strict_misses","count"),
      ("Binary false alarms","fp","count"),("Binary precision","precision","percent"),("Binary recall","recall","percent"),("Binary F1","f1","percent"),
      ("Matched mean (ms)","latency_mean_ms","ms"),("Matched max (ms)","latency_max_ms","ms"),("Matched P95 (ms)","latency_p95_ms","ms"),("Voltage RMS MAE (V)","voltage_rms_mae_v","error")]
    for idx,(label,key,typ) in enumerate(dashboard):
        rr=5+(idx//4)*3; cc=1+(idx%4)*3
        db.merge_range(rr,cc,rr,cc+2,label,klabel); db.set_row(rr,24)
        db.merge_range(rr+1,cc,rr+1,cc+2,"",kfmt[typ])
        sheet="Detection Performance" if key in rows else "Electrical Performance Analysis"
        f(db,rr+1,cc,f"='{sheet}'!C{rows.get(key,erows.get(key))}",actual[key],kfmt[typ])
        db.set_row(rr+1,25)
    def chart(anchor,caption,src,start,end,series,kind="column",percent=False):
        c=w.add_chart({"type":kind})
        for j,label,col in series:
            c.add_series({"name":label,"categories":[src,start,1,end,1],"values":[src,start,j,end,j],
                          "fill":{"color":col},"border":{"none":True}})
        c.set_title({"name":caption,"name_font":{"name":"Helvetica Neue","size":11,"color":navy}})
        c.set_legend({"position":"bottom","font":{"name":"Helvetica Neue","size":9}} if len(series)>1 else {"none":True})
        c.set_chartarea({"border":{"color":"#D3DEE8"},"fill":{"color":"#FFFFFF"}})
        c.set_plotarea({"border":{"none":True}})
        category_axis={"num_font":{"name":"Helvetica Neue","size":9}}
        value_axis={"min":0,"num_format":"0%" if percent else "0.##","major_gridlines":{"visible":True,"line":{"color":"#E1E8EF"}}}
        if percent: value_axis["max"]=1
        if kind=="bar":
            c.set_x_axis(value_axis); c.set_y_axis(category_axis)
        else:
            c.set_x_axis(category_axis); c.set_y_axis(value_axis)
        c.set_size({"width":505,"height":265}); db.insert_chart(anchor,c)
    # healthy has no recall and no latency: omit from the specific charts via disjoint ordering
    # source class summary uses healthy first, then the eight disturbance types.
    chart("B16","Strict recall by disturbance","Detection Performance",cat[0]+1,cat[1],[(6,"Strict recall",teal)],"bar",True)
    chart("H16","Mean matched latency (ms)","Detection Performance",cat[0]+1,cat[1],[(7,"Latency",blue)],"bar")
    # confusion matrix comparison chart helper on Detection sheet
    header(d,68,["Outcome","Scenarios"])
    for i,key in enumerate(["tp","fp","fn"],69):
        d.write(i,1,key.upper(),body); f(d,i,2,f"=C{rows[key]}",actual[key],integer)
    chart("B32","Binary classification outcomes","Detection Performance",69,71,[(2,"Scenarios",blue)])
    chart("H32","Strict recall by noise band (V)","Detection Performance",noise[0],noise[1],[(6,"Strict recall",teal)],percent=True)
    chart("B48","Scenario distribution","Detection Performance",cat[0],cat[1],[(2,"Scenarios",blue)],"bar")
    chart("H48","Voltage RMS MAE distribution (V)","Electrical Performance Analysis",30,35,[(2,"Scenarios",blue)])
    db.merge_range("B64:M65","Strict matches and binary detection are different metrics. Blank latency is not zero. All results are synthetic.",note)
    # Learning worksheet with practical examples and reserved PivotTable space.
    pv=setup("PivotTable Analysis","Build real native PivotTables here in your own saved copy; no static table is presented as a PivotTable.",7)
    pv.set_column("B:B",36); pv.set_column("C:H",20)
    header(pv,5,["Exercise","Source table","Rows","Values"])
    labs=[("Disturbance counts","tblScenarios","truth","Count of scenario_id"),("Latency","tblScenarios","truth","Average of latency_ms"),("Alert severity","tblEvents","severity","Sum of strict_match / count of event_id"),("False alarms by noise","tblScenarios","noise_band_v","Sum of fp"),("Resolution","tblScenarios","bits","Sum of matched and disturbance"),("Paired ADC error","tblPairedADC","bits","Average of voltage_quantization_rmse_v")]
    for i,(label,tab,r,v) in enumerate(labs,6):
        pv.write(i,1,label,body); pv.write(i,2,tab,body); pv.write(i,3,r,body); pv.merge_range(i,4,i,7,v,note)
    pv.merge_range("B15:H16","Start the first native PivotTable at B18; use separate worksheet tabs for additional pivots to prevent collisions.",note)
    st=setup("START.HERE","This workbook is a reproducible snapshot. Make a separate analyst copy before adding queries and pivots.",7)
    st.set_column("B:B",31); st.set_column("C:H",18)
    lines=[("1. View","Executive Dashboard, Detection Performance, Electrical Performance Analysis."),
      ("2. Reconcile","Data Validation: all checks should PASS; compare with Python's verification_summary.csv."),
      ("3. Learn","Follow docs/analytics/hands_on.md. Use existing Excel tables to create native PivotTables."),
      ("4. Refresh","Use Power Query to import CSV into a NEW sheet; Refresh All refreshes that query and its pivots, not snapshot tables."),
      ("5. Regenerate","Run scripts/build_analytics_workbook.py --output a-new-file.xlsx; use a new filename. Never regenerate over working copy."),
      ("6. Power BI","Follow analytics/powerbi/README.md and measures.dax. Power BI report is built separately."),
      ("Scope","Synthetic monitoring only, no live electrical hardware or utility compliance claim.")]
    for i,(label,desc) in enumerate(lines,5): st.write(i,1,label,head); st.merge_range(i,2,i,7,desc,note); st.set_row(i,33)
    db.activate()
    w.close()

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__); p.add_argument("--source",type=Path,default=ROOT/"analytics/datasets"); p.add_argument("--output",type=Path,default=DEFAULT)
    args=p.parse_args(); build(args.source,args.output); print(f"Saved {args.output}")
