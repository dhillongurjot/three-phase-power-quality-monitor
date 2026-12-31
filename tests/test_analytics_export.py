"""Checks for the independent analytics pipeline and frozen benchmark."""
import json
import csv
from pathlib import Path
import math
import unittest
from src.analytics import read_cases, expand_case
from src.monte_carlo import make_cases

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/"verification"
DATA=ROOT/"analytics"/"datasets"

def table(name):
    with (DATA/name).open(newline="") as f: return list(csv.DictReader(f))

def replay_checks():
    raw=read_cases(SOURCE/"evaluation_cases.csv")
    seed=json.loads((SOURCE/"summary.json").read_text())["evaluation_seed"]
    cases=list(make_cases(len(raw),seed))
    for row in (raw[0],next(r for r in raw if r["truth"]=="imbalance"),next(r for r in raw if r["truth"]=="healthy")):
        s,e,m=expand_case(cases[row["case_id"]],row,"test")
        assert len(m)==3 and sum(int(x["strict_match"]) for x in e)==row["matched"]
        assert s["tp"]+s["tn"]+s["fp"]+s["fn"]==1
        assert math.isclose(sum(x["active_power_w"] for x in m),s["active_power_w"],rel_tol=1e-10)
        if row["truth"]=="imbalance":
            assert s["injected_phase"] in "ABC" and len(s["injected_phase"])==1
            assert s["truth_phase"]=="ABC"

def table_checks():
    scenarios=table("scenarios.csv"); events=table("events.csv"); measurements=table("measurements.csv")
    ids={s["scenario_id"] for s in scenarios}
    assert len(ids)==len(scenarios)==1000
    assert len({e["event_id"] for e in events})==len(events)==1063
    assert len({m["measurement_id"] for m in measurements})==len(measurements)==3000
    assert {e["scenario_id"] for e in events}<=ids
    assert {m["scenario_id"] for m in measurements}==ids
    for key,expected in {"tp":663,"tn":211,"fp":0,"fn":126,"matched":632,"strict_miss":157,"unmatched_alerts":431}.items():
        assert sum(int(s[key]) for s in scenarios)==expected
    assert sum(int(e["strict_match"]) for e in events)==632
    assert sum(s["latency_ms"]!="" for s in scenarios)==632
    assert math.isclose(sum(float(s["voltage_rms_mae_v"]) for s in scenarios)/1000,.116038115644957,rel_tol=1e-10)
    paired=table("adc_paired.csv")
    assert len(paired)==len({p["paired_row_id"] for p in paired})==128
    assert len({p["paired_case_id"] for p in paired})==32

class AnalyticsExportTests(unittest.TestCase):
    def test_replay_and_event_matching(self):
        replay_checks()
    def test_exported_tables_reconcile(self):
        table_checks()
