"""Generate a reproducible Excel engineering report for an example scenario."""
import argparse
from dataclasses import asdict
from pathlib import Path
from src.config import SystemConfig
from src.disturbances import KINDS,example_event
from src.adc import ADCConfig,SensorConfig
from src.pipeline import run_monitor
from src.reporting import workbook_bytes,load_verification

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--event",choices=("healthy",)+KINDS,default="sag")
    p.add_argument("--bits",type=int,choices=(8,10,12,16),default=12)
    p.add_argument("--output",type=Path,default=Path("reports/engineering_report.xlsx"))
    args=p.parse_args()
    config=SystemConfig();event=None if args.event=="healthy" else example_event(args.event)
    adc=ADCConfig(args.bits);vs=SensorConfig(300,.15);cs=SensorConfig(35,.02);seed=42
    run=run_monitor(config,event,adc,vs,cs,seed)
    settings=dict(system=asdict(config),event=asdict(event) if event else None,adc=asdict(adc),
                  voltage_sensor=asdict(vs),current_sensor=asdict(cs),seed=seed)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_bytes(workbook_bytes(run,settings,load_verification()))
    print(f"SIMULATED | {args.event} | {len(run.detection.events)} detected events")
    print(f"Saved {args.output} ({args.output.stat().st_size:,} bytes)")

if __name__=="__main__":main()
