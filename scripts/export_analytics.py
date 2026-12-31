"""Export frozen evaluation analytics. Run from the repository root."""
from pathlib import Path
import argparse
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from src.analytics import export

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,default=Path("verification"))
    parser.add_argument("--output",type=Path,default=Path("analytics/datasets"))
    args=parser.parse_args()
    manifest,metrics=export(args.source,args.output)
    print("SIMULATED | analytics export verified")
    for k in ("scenario_rows","event_rows","measurement_rows"): print(k,manifest[k])
    for k in ("tp","tn","fp","fn","matched_events","unmatched_alerts","f1","strict_recall","latency_mean_ms","latency_max_ms","latency_p95_ms"):
        print(k,metrics[k])
    print("Saved",args.output)
if __name__=="__main__":main()
