"""Auditable Excel snapshot of the simulated record and independent benchmark.

The simulator owns calculations. This workbook exports numeric results rather
than pretending that changing an Excel configuration re-runs circuit physics.
"""
from dataclasses import asdict, fields
from io import BytesIO
from pathlib import Path
import json
import math
import numpy as np
from openpyxl import Workbook
from openpyxl.chart import ScatterChart, BarChart, Reference, Series
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.formatting.rule import ColorScaleRule
from openpyxl.workbook.properties import CalcProperties
from .detection import DetectedEvent
from .measurements import fundamental_phasors, instantaneous_power
from .symmetrical_components import sequence_components

FONT="Helvetica Neue"
NAVY="233B50"; BLUE="336B87"; LIGHT="EAF1F5"
COLORS=("CD5349","BD891D","3778BA")
NUM="0.0000"; TIME="0.000000"

def clean(value):
    if value is None: return None
    if isinstance(value,np.generic): value=value.item()
    if isinstance(value,float) and not math.isfinite(value): return None
    if isinstance(value,(dict,list,tuple)): return json.dumps(value,allow_nan=False)
    return value

def row(ws,values):
    ws.append([clean(v) for v in values])

def format_table(ws,header_row=1,widths=None,raw=False):
    ws.sheet_view.showGridLines=False
    ws.freeze_panes=f"B{header_row+1}" if raw else f"C{header_row+1}"
    ws.auto_filter.ref=f"A{header_row}:{get_column_letter(ws.max_column)}{ws.max_row}" if raw else f"B{header_row}:{get_column_letter(ws.max_column)}{ws.max_row}"
    for cell in ws[header_row]:
        if cell.value is not None:
            cell.fill=PatternFill("solid",fgColor=LIGHT)
            cell.font=Font(name=FONT,size=10,bold=True,color=NAVY)
            cell.alignment=Alignment(horizontal="center",vertical="center",wrap_text=True)
    ws.row_dimensions[header_row].height=29
    for cells in ws.iter_rows(min_row=header_row+1):
        for cell in cells:
            if cell.value is None: continue
            cell.font=Font(name=FONT,size=10,color="263746")
            cell.alignment=Alignment(vertical="center",horizontal="right" if isinstance(cell.value,(int,float)) else "left")
            if isinstance(cell.value,float): cell.number_format=NUM
    if not raw: ws.column_dimensions["A"].width=2
    for i,w in enumerate(widths or [],1 if raw else 2):
        ws.column_dimensions[get_column_letter(i)].width=w
    ws.sheet_format.defaultRowHeight=14
    ws.sheet_properties.pageSetUpPr.fitToPage=True
    ws.page_setup.orientation="landscape";ws.page_setup.fitToWidth=1;ws.page_setup.fitToHeight=0

def working(wb,name,title,headers,rows,widths):
    ws=wb.create_sheet(name)
    ws["B2"]=title;ws["B3"]=name
    ws["B2"].font=Font(name=FONT,size=14,bold=True,color=NAVY)
    ws["B3"].font=Font(name=FONT,size=10,color=BLUE)
    for col in range(2,len(headers)+2):
        ws.cell(2,col).border=Border(bottom=Side(style="thin",color=BLUE))
    row(ws,[None,*headers])
    # Appending after B3 places the headers on row 4; leave row 4 empty.
    ws.insert_rows(4)
    for values in rows: row(ws,[None,*values])
    format_table(ws,5,widths)
    ws.print_title_rows="1:5"
    return ws

def raw_sheet(wb,name,headers,rows,widths):
    ws=wb.create_sheet(name)
    row(ws,headers)
    for values in rows: row(ws,values)
    format_table(ws,1,widths,raw=True)
    ws.print_area="A1:A1"  # raw record is intended for digital inspection, not printing
    return ws

def chart_rms(ws):
    # Source ranges include all trailing-window samples with an actual numeric time axis.
    for first,last,caption,yunit,anchor in ((2,4,"Phase voltage RMS","Voltage (V RMS)","I3"),
                                            (5,7,"Phase current RMS","Current (A RMS)","I21")):
        chart=ScatterChart()
        chart.title=caption;chart.x_axis.title="Time (s)";chart.y_axis.title=yunit
        chart.x_axis.majorGridlines=None
        chart.width=22;chart.height=9
        x=Reference(ws,min_col=1,min_row=2,max_row=ws.max_row)
        for col,color in zip(range(first,last+1),COLORS):
            y=Reference(ws,min_col=col,min_row=1,max_row=ws.max_row)
            ser=Series(y,x,title_from_data=True)
            ser.graphicalProperties.line.solidFill=color
            ser.graphicalProperties.line.width=18000
            chart.series.append(ser)
        chart.legend.position="t"
        ws.add_chart(chart,anchor)

def phase_rows(run):
    m=run.measurements
    return [[phase,m.phase_voltage_rms_v[p],m.current_rms_a[p],m.voltage_peak_v[p],
        m.current_peak_a[p],m.active_power_w[p],m.fundamental_reactive_var[p],
        m.apparent_power_va[p],m.true_power_factor[p],m.displacement_power_factor[p],
        m.voltage_phase_deg[p],m.current_phase_deg[p]] for p,phase in enumerate("ABC")]

PHASE_HEADERS=["Phase","Voltage RMS (V)","Current RMS (A)","Voltage peak (V)","Current peak (A)",
               "Active power (W)","Nominal Q1 (var)","Apparent power (VA)","True PF",
               "Displacement PF","Voltage angle (deg)","Current angle (deg)"]

def workbook_bytes(run, configuration, verification=None):
    """Return a complete XLSX file for the current simulation (bytes)."""
    wb=Workbook();wb.remove(wb.active)
    wb.calculation=CalcProperties(calcMode="autoNoTable",iterate=True,iterateCount=100,iterateDelta=.001)
    m=run.measurements; d=run.detection;w=run.acquisition.measured
    f=configuration["system"]["frequency_hz"]
    vs=sequence_components(fundamental_phasors(w.time_s,w.voltage_v,f))
    cs=sequence_components(fundamental_phasors(w.time_s,w.current_a,f))
    scenario=configuration.get("event")
    summary=[
      ("Scope","SIMULATED; educational monitoring only",""),
      ("Injected scenario",scenario["kind"] if scenario else "healthy",""),
      ("Record duration",configuration["system"]["duration_s"],"s"),
      ("Sample rate",configuration["system"]["sample_rate_hz"],"Hz"),
      ("ADC resolution",configuration["adc"]["bits"],"bits"),
      ("Total active power",m.total_active_w,"W"),
      ("Total fundamental reactive power (nominal fit)",m.total_fundamental_reactive_var,"var"),
      ("Arithmetic apparent power",m.total_arithmetic_apparent_va,"VA"),
      ("Arithmetic total power factor",m.arithmetic_total_pf,""),
      ("Net energy",m.energy_kwh,"kWh"),
      ("Neutral current RMS",m.neutral_current_rms_a,"A"),
      ("AB line voltage RMS",m.line_voltage_rms_v[0],"V"),
      ("BC line voltage RMS",m.line_voltage_rms_v[1],"V"),
      ("CA line voltage RMS",m.line_voltage_rms_v[2],"V"),
      ("Voltage VUF (whole-record nominal fit)",vs.unbalance_percent,"%"),
      ("Current negative/positive sequence (nominal fit)",cs.unbalance_percent,"%"),
      ("Last quality-window frequency",d.frequency_hz[-1],"Hz"),
      ("Detected event count",len(d.events),""),
      ("Voltage clipping",run.acquisition.voltage.clipping_percent,"% samples"),
      ("Current clipping",run.acquisition.current.clipping_percent,"% samples"),
      ("Voltage reconstruction RMSE",run.acquisition.voltage.total_rmse,"V"),
      ("Current reconstruction RMSE",run.acquisition.current.total_rmse,"A"),
    ]
    ws=working(wb,"Summary","Simulated power quality report",["Metric","Value","Unit"],summary,[58,50,18])
    ws.freeze_panes=None;ws.auto_filter.ref=None
    for r in range(6,ws.max_row+1):
        if ws.cell(r,2).value=="Net energy": ws.cell(r,3).number_format="0.000000000"
    ws.print_area=f"B2:D{ws.max_row}"
    working(wb,"Phase measurements","Whole-record phase measurements",PHASE_HEADERS,phase_rows(run),[12]+[19]*11)
    config=[]
    for group,values in configuration.items():
        if isinstance(values,dict):
            for key,value in values.items(): config.append((group,key,clean(value)))
        else: config.append((group,"value",clean(values)))
    working(wb,"Configuration","Recorded simulation and sensor settings",["Group","Parameter","Recorded value"],config,[24,36,60])
    event_fields=[x.name for x in fields(DetectedEvent)]
    events=raw_sheet(wb,"Events",event_fields,[[getattr(e,k) for k in event_fields] for e in d.events],
                     [20,12,16,20,20,17,18,18,18,20,14,23])
    events.print_area=f"A1:L{max(2,events.max_row)}"
    rms_rows=np.column_stack((d.rms_time_s,d.voltage_rms_v,d.current_rms_a))
    trend=raw_sheet(wb,"RMS trends",["Time (s)","VA (V)","VB (V)","VC (V)","IA (A)","IB (A)","IC (A)"],rms_rows,[16]+[18]*6)
    chart_rms(trend)
    quality=np.column_stack((d.quality_time_s,d.frequency_hz,d.voltage_thd_percent,d.current_thd_percent,d.voltage_unbalance_percent))
    raw_sheet(wb,"Quality trends",["Time (s)","Frequency (Hz)","VA THD (%)","VB THD (%)","VC THD (%)",
                                   "IA THD (%)","IB THD (%)","IC THD (%)","VUF (%)"],quality,[17]*9)
    p=instantaneous_power(w)
    samples=np.column_stack((w.time_s,w.voltage_v,w.current_a,p,p.sum(axis=1)))
    raw=raw_sheet(wb,"Acquired samples",["Time (s)","VA (V)","VB (V)","VC (V)","IA (A)","IB (A)","IC (A)",
                                         "PA (W)","PB (W)","PC (W)","Total P (W)"],samples,[16]*11)
    for r in range(2,raw.max_row+1): raw.cell(r,1).number_format=TIME
    if verification:
        ev=verification["evaluation"]
        scalar=[(k,v) for k,v in ev.items() if not isinstance(v,(list,dict))]
        scalar.insert(0,("evaluation_seed",verification["evaluation_seed"]))
        ver=working(wb,"Verification","Frozen-threshold independent evaluation",
                    ["Metric","Recorded result"],scalar,[46,23])
        for r in range(6,ver.max_row+1):
            if ver.cell(r,2).value in {"precision","recall","f1","accuracy","strict_recall","strict_alert_precision","first_label_accuracy","false_alarm_rate","missed_detection_rate"}:
                ver.cell(r,3).number_format="0.00%"
        matrix=raw_sheet(wb,"Confusion matrix",["Injected / first detected",*ev["labels"]],
                   [[label,*values] for label,values in zip(ev["labels"],ev["confusion_matrix"])],[31]+[17]*len(ev["labels"]))
        matrix.conditional_formatting.add(f"B2:{get_column_letter(matrix.max_column)}{matrix.max_row}",
                     ColorScaleRule(start_type="min",start_color="F4F7FA",end_type="max",end_color="74A9AD"))
        keys=("bits","n","voltage_quantization_rmse_v","current_quantization_rmse_a","voltage_rms_mae_v","frequency_abs_error_hz","thd_abs_error_pp","strict_recall")
        adc=raw_sheet(wb,"ADC comparison",["Bits","Paired cases","Voltage quant. RMSE (V)","Current quant. RMSE (A)","Voltage RMS MAE (V)","Frequency MAE (Hz)","THD MAE (pp)","Strict recall"],
                 [[c[k] for k in keys] for c in verification["paired_adc"]],[12,15,24,24,23,23,18,17])
        for r in range(2,adc.max_row+1): adc.cell(r,8).number_format="0.00%"
        by=raw_sheet(wb,"Class results",["Injected class","Cases","Strict matches","First-label correct"],
                    [[c["kind"],c["n"],c["matched"],c["first_label_correct"]] for c in ev["per_kind"]],[23,15,20,22])
        chart=BarChart();chart.title="Strict matches vs injected cases";chart.y_axis.title="Cases";chart.x_axis.title="Injected class"
        # Healthy is not a positive event and is omitted from this comparison.
        chart.add_data(Reference(by,min_col=2,max_col=3,min_row=3,max_row=by.max_row),titles_from_data=False)
        # Explicit titles avoid using a numeric first row as a series title.
        from openpyxl.chart.series import SeriesLabel
        chart.series[0].title=SeriesLabel(v="Injected cases");chart.series[1].title=SeriesLabel(v="Strict matches")
        chart.set_categories(Reference(by,min_col=1,min_row=3,max_row=by.max_row))
        for ser,color in zip(chart.series,[BLUE,"55A99F"]): ser.graphicalProperties.solidFill=color
        chart.width=23;chart.height=10;by.add_chart(chart,"F2")
    notes=working(wb,"Notes","Interpretation and provenance",["Topic","Details"],[
        ("Report type","Snapshot of Python simulation; change settings in dashboard and regenerate workbook."),
        ("Power units","Arithmetic apparent power and PF; Q1 and phase angles use nominal-frequency fits."),
        ("Quality windows","Unavailable or gated estimates are blank, not zero."),
        ("ADC","Reconstruction includes noise, gain error, quantization and possible clipping."),
        ("Benchmark","Independent synthetic evaluation; not a field-performance estimate."),
        ("Confusion matrix","First detected category; separate from strict type/phase/timing matching."),
        ("Strict precision","Unmatched alerts can include valid secondary effects or transition labels."),
        ("Safety","Not validated for protective relaying, compliance, or live electrical systems."),
    ],[28,100])
    for r in range(6,notes.max_row+1):
        notes.cell(r,3).alignment=Alignment(wrap_text=True,vertical="center")
        notes.row_dimensions[r].height=30
    buffer=BytesIO();wb.save(buffer);return buffer.getvalue()

def load_verification(path=Path("verification/summary.json")):
    return json.loads(path.read_text()) if path.exists() else None
