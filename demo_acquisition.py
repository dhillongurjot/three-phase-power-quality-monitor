"""Exercise one simulated sensor/ADC chain and its independent detection."""
import argparse
from src.config import SystemConfig
from src.disturbances import KINDS,example_event
from src.adc import ADCConfig,SensorConfig
from src.pipeline import run_monitor

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--event",choices=("healthy",)+KINDS,default="sag")
    p.add_argument("--bits",type=int,choices=(8,10,12,16),default=12)
    p.add_argument("--voltage-range",type=float,default=300.)
    p.add_argument("--current-range",type=float,default=35.)
    p.add_argument("--voltage-noise",type=float,default=.15)
    p.add_argument("--current-noise",type=float,default=.02)
    p.add_argument("--seed",type=int,default=42)
    a=p.parse_args()
    adc=ADCConfig(a.bits)
    run=run_monitor(SystemConfig(),None if a.event=="healthy" else example_event(a.event),
                   adc,SensorConfig(a.voltage_range,a.voltage_noise),SensorConfig(a.current_range,a.current_noise),a.seed)
    print(f"SIMULATED | {a.event} | {a.bits}-bit ADC, reference {adc.reference_v:g} V, codes 0–{adc.max_code}")
    for label,c,unit in (("Voltage",run.acquisition.voltage,"V"),("Current",run.acquisition.current,"A")):
        print(f"{label}: LSB={c.step_physical:.6f} {unit} | quantization RMSE={c.quantization_rmse:.6f} {unit} | total RMSE={c.total_rmse:.6f} {unit} | clipping={c.clipping_percent:.3f}%")
    print("RMS voltages:",run.measurements.phase_voltage_rms_v)
    for e in run.detection.events:
        print(f"{e.kind} {e.phase}: detected {e.detected_s:.4f}s, extreme {e.extreme_value:.3f} {e.unit}")
    if not run.detection.events: print("No alarms")

if __name__=="__main__":main()
