"""Report integrity, dashboard export, and source-to-report reconciliation."""
import unittest
from dataclasses import asdict, replace
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import numpy as np
from openpyxl import load_workbook
from src.adc import ADCConfig, SensorConfig
from src.config import SystemConfig
from src.disturbances import example_event
from src.pipeline import run_monitor
from src.reporting import workbook_bytes,load_verification

class ReportTests(unittest.TestCase):
    def fixture(self,disturbed=True):
        system=SystemConfig(duration_s=.2)
        event=replace(example_event("sag"),start_s=.05,end_s=.15) if disturbed else None
        adc=ADCConfig();v=SensorConfig(300,.15);i=SensorConfig(35,.02)
        run=run_monitor(system,event,adc,v,i,42)
        settings=dict(system=asdict(system),event=asdict(event) if event else None,
                      adc=asdict(adc),voltage_sensor=asdict(v),current_sensor=asdict(i),seed=42)
        return run,settings

    def test_report_roundtrip_and_source_values(self):
        run,settings=self.fixture()
        ver=load_verification(Path("verification/summary.json"))
        self.assertIsNotNone(ver)
        w=load_workbook(BytesIO(workbook_bytes(run,settings,ver)))
        self.assertEqual(len(w.sheetnames),12)
        m=run.measurements
        summary={r[1]:r[2] for r in w["Summary"].iter_rows(min_row=6,values_only=True)}
        self.assertAlmostEqual(summary["Total active power"],m.total_active_w,places=8)
        self.assertAlmostEqual(summary["Net energy"],m.energy_kwh,places=12)
        self.assertEqual(summary["Detected event count"],len(run.detection.events))
        self.assertEqual(w["Events"].max_row-1,len(run.detection.events))
        samples=w["Acquired samples"]
        self.assertEqual(samples.max_row-1,len(run.acquisition.measured.time_s))
        np.testing.assert_allclose([samples.cell(2,c).value for c in (2,3,4)],run.acquisition.measured.voltage_v[0])
        self.assertEqual(len(w["RMS trends"]._charts),2)
        self.assertEqual(len(w["Class results"]._charts),1)
        self.assertEqual(sum(sum(row[1:]) for row in w["Confusion matrix"].iter_rows(min_row=2,values_only=True)),1000)
        self.assertTrue(any(c.value is None for row in w["Quality trends"].iter_rows(min_row=2,max_row=20) for c in row))
        self.assertEqual(w["Notes"]["C6"].value,"Snapshot of Python simulation; change settings in dashboard and regenerate workbook.")

    def test_healthy_report_without_benchmark(self):
        run,settings=self.fixture(False)
        w=load_workbook(BytesIO(workbook_bytes(run,settings)))
        self.assertNotIn("Verification",w.sheetnames)
        self.assertEqual(w["Events"].max_row,1)  # Header only; no invented events.
        self.assertEqual(len(run.detection.events),0)

class FinalDashboardTests(unittest.TestCase):
    def test_excel_action_and_workbook_validity(self):
        from streamlit.testing.v1 import AppTest
        with TemporaryDirectory() as folder,patch.dict("os.environ",{"PQ_EVENT_DB":str(Path(folder)/"test.sqlite")}):
            at=AppTest.from_file(str(Path(__file__).resolve().parents[1]/"app.py"),default_timeout=60).run()
            self.assertFalse(at.exception)
            at.sidebar.radio[0].set_value("Engineering reports").run()
            self.assertFalse(at.exception)
            next(b for b in at.button if b.label=="Prepare Excel report").click().run()
            self.assertFalse(at.exception)
            w=load_workbook(BytesIO(at.session_state["report_bytes"]),read_only=True)
            self.assertIn("Acquired samples",w.sheetnames)
            w.close()

if __name__=="__main__": unittest.main()
