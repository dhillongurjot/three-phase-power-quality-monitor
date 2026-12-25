"""Acquisition, independent verification protocol, storage and dashboard checks."""
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import numpy as np
from src.adc import ADCConfig,SensorConfig,acquire_channel,acquire
from src.config import SystemConfig
from src.disturbances import simulate_scenario,example_event
from src.detection import DetectedEvent
from src.pipeline import run_monitor
from src.monte_carlo import make_cases,evaluate,match_event,summarize
from src.event_logger import EventLog

class ADCTests(unittest.TestCase):
    def test_quantization_bound_and_endpoints(self):
        x=np.linspace(-300,300,10001)
        a=acquire_channel(x,ADCConfig(12),SensorConfig(300),np.random.default_rng(1))
        self.assertEqual((a.codes.min(),a.codes.max()),(0,4095))
        self.assertEqual(a.clipping_percent,0)
        self.assertLessEqual(np.max(np.abs(a.reconstructed-x)),a.step_physical/2+1e-10)
        self.assertAlmostEqual(a.step_physical,600/4095)
    def test_saturation(self):
        a=acquire_channel([-400,0,400],ADCConfig(8),SensorConfig(300),np.random.default_rng(1))
        np.testing.assert_array_equal(a.clipped,[True,False,True])
        np.testing.assert_allclose(a.reconstructed[[0,2]],[-300,300])
        self.assertAlmostEqual(a.clipping_percent,200/3)
    def test_gain_and_bias(self):
        a=acquire_channel([100.],ADCConfig(24),SensorConfig(300,gain_error=.02,bias_error_v=.01),np.random.default_rng(1))
        self.assertAlmostEqual(a.reconstructed[0],102+.01/(3.3/600),places=4)
    def test_seed_reproducibility(self):
        w=simulate_scenario(SystemConfig()).measured
        a=acquire(w,seed=11);b=acquire(w,seed=11);c=acquire(w,seed=12)
        np.testing.assert_array_equal(a.voltage.codes,b.voltage.codes)
        self.assertFalse(np.array_equal(a.voltage.codes,c.voltage.codes))
    def test_resolution_and_quantization_error(self):
        x=np.linspace(-180,180,10001)
        errors=[acquire_channel(x,ADCConfig(b),SensorConfig(300),np.random.default_rng(1)).quantization_rmse for b in (8,10,12,16)]
        self.assertTrue(all(a>b for a,b in zip(errors,errors[1:])))
    def test_invalid_sensor_adc(self):
        with self.assertRaises(ValueError): ADCConfig(0)
        with self.assertRaises(ValueError): SensorConfig(0)
        with self.assertRaises(ValueError): SensorConfig(300,-1)
    def test_acquired_sag_detection(self):
        run=run_monitor(SystemConfig(),example_event("sag"),ADCConfig(),SensorConfig(300,.1),SensorConfig(35,.02),42)
        self.assertTrue(any(e.kind=="sag" and e.phase=="A" for e in run.detection.events))
        self.assertEqual(run.acquisition.voltage.clipping_percent,0)

class ProtocolTests(unittest.TestCase):
    def test_seeds(self):
        self.assertEqual(list(make_cases(5,123)),list(make_cases(5,123)))
        self.assertNotEqual(list(make_cases(5,123)),list(make_cases(5,124)))
    def test_matching_requires_type_phase_and_timing(self):
        truth=example_event("sag")
        hit=DetectedEvent("sag","A",.27,.25,.76,.51,78,120,"V",-35,"high","recovered")
        self.assertEqual(match_event(truth,[hit],1.),hit)
        for wrong in (replace(hit,phase="B"),replace(hit,kind="swell"),replace(hit,detected_s=.95),
                      replace(hit,detected_s=.10),replace(hit,estimated_start_s=.8,estimated_end_s=.9)):
            self.assertIsNone(match_event(truth,[wrong],1.))
    def test_experiment_smoke(self):
        rows=evaluate(list(make_cases(5,123)),workers=1)
        s=summarize(rows)
        self.assertEqual(s["n"],5)
        self.assertEqual(s["tp"]+s["tn"]+s["fp"]+s["fn"],5)
        self.assertEqual(sum(map(sum,s["confusion_matrix"])),5)
        self.assertEqual(s["matched_events"]+s["unmatched_alerts"],sum(r["alarm_count"] for r in rows))
        self.assertTrue(all(r["voltage_rms_mae_v"]>=0 for r in rows))

class StorageTests(unittest.TestCase):
    def test_record_filter_and_healthy_run(self):
        with TemporaryDirectory() as folder:
            db=EventLog(Path(folder)/"events.sqlite")
            event=DetectedEvent("sag","A",.27,.25,.76,.51,78,120,"V",-35,"high","recovered")
            run=db.save("sag",{"seed":1},(event,),0.,0.)
            db.save("healthy",{"seed":2},(),0.,0.)
            self.assertEqual(len(db.runs()),2)
            self.assertEqual(len(db.history(kind="sag",phase="A",run_id=run)),1)
            self.assertEqual(db.history(phase="B"),[])
            self.assertEqual(db.history()[0]["extreme_value"],78)

class DashboardTests(unittest.TestCase):
    def test_seven_pages_and_simulation_action(self):
        from streamlit.testing.v1 import AppTest
        with TemporaryDirectory() as folder, patch.dict("os.environ",{"PQ_EVENT_DB":str(Path(folder)/"test.sqlite")}):
            at=AppTest.from_file(str(Path(__file__).resolve().parents[1]/"app.py"),default_timeout=40).run()
            self.assertEqual(len(at.exception),0)
            for page in ("Configuration","Disturbance simulator","Power quality analysis","Event history","Verification","Engineering reports"):
                at.sidebar.radio[0].set_value(page).run()
                self.assertEqual(len(at.exception),0,page)
            at.sidebar.radio[0].set_value("Disturbance simulator").run()
            at.button[0].click().run()
            self.assertEqual(len(at.exception),0)
            self.assertIsNotNone(at.session_state["run_id"])
            self.assertTrue(any(e.kind=="sag" for e in at.session_state["run"].detection.events))

if __name__=="__main__": unittest.main()
