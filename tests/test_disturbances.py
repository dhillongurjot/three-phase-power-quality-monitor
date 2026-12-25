"""Independent analytical and end-to-end checks for disturbance detection."""
import unittest
from dataclasses import replace
import numpy as np
from src.config import SystemConfig
from src.power_system import Waveforms
from src.disturbances import Disturbance, KINDS, example_event, simulate_scenario
from src.signal_processing import sliding_rms, fft_spectrum, harmonic_analysis, estimate_frequency
from src.symmetrical_components import sequence_components
from src.detection import MonitorConfig, detect

class SignalTests(unittest.TestCase):
    fs=15360
    def test_sliding_rms_alignment(self):
        ends,values=sliding_rms(np.arange(1.,9.),4,2)
        np.testing.assert_array_equal(ends,[4,6,8])
        np.testing.assert_allclose(values,[np.sqrt(np.mean(np.arange(k,k+4)**2)) for k in (1,3,5)])
    def test_fft_and_thd_known_signal(self):
        t=np.arange(self.fs)/self.fs
        x=np.sqrt(2)*(120*np.sin(2*np.pi*60*t)+12*np.sin(2*np.pi*180*t)+6*np.sin(2*np.pi*300*t))
        spec=fft_spectrum(x,self.fs)
        self.assertEqual(spec.bin_width_hz,1)
        np.testing.assert_allclose(spec.rms_amplitude[[60,180,300]],[120,12,6],atol=1e-10)
        h=harmonic_analysis(x,self.fs,60)
        np.testing.assert_allclose(h.amplitudes_rms[[0,2,4]],[120,12,6],atol=1e-10)
        self.assertAlmostEqual(float(h.thd_percent),100*np.hypot(12,6)/120,places=10)
    def test_fft_dc_nyquist_and_odd_length(self):
        x=5+2*(-1.)**np.arange(256)
        spec=fft_spectrum(x,256,"boxcar")
        self.assertAlmostEqual(spec.rms_amplitude[0],5)
        self.assertAlmostEqual(spec.rms_amplitude[-1],2)
        n=255;t=np.arange(n)/255
        spec=fft_spectrum(np.sqrt(2)*4*np.sin(2*np.pi*127*t),255,"boxcar")
        self.assertAlmostEqual(spec.rms_amplitude[-1],4,places=10)
    def test_frequency_and_off_nominal_fit(self):
        t=np.arange(1536)/self.fs
        f=61.5
        x=np.sqrt(2)*(120*np.sin(2*np.pi*f*t)+12*np.sin(2*np.pi*3*f*t))
        freq=estimate_frequency(x,self.fs)
        self.assertLess(abs(freq-f),.03)
        fit=harmonic_analysis(x,self.fs,freq)
        self.assertLess(abs(float(fit.amplitudes_rms[0])-120),.1)
        self.assertLess(abs(float(fit.thd_percent)-10),.1)
    def test_zero_signal_is_undefined(self):
        x=np.zeros(1536)
        self.assertTrue(np.isnan(estimate_frequency(x,self.fs)))
        self.assertTrue(np.isnan(harmonic_analysis(x,self.fs,60).thd_percent))
    def test_sequences(self):
        a=np.exp(2j*np.pi/3)
        pos=np.array([1,a*a,a]); neg=np.array([1,a,a*a])
        s=sequence_components(120*pos+6*neg+3*np.ones(3))
        self.assertAlmostEqual(abs(s.positive),120,places=10)
        self.assertAlmostEqual(abs(s.negative),6,places=10)
        self.assertAlmostEqual(abs(s.zero),3,places=10)
        self.assertAlmostEqual(s.unbalance_percent,5,places=10)
        self.assertLess(sequence_components(120*pos).unbalance_percent,1e-10)
        self.assertTrue(np.isnan(sequence_components(np.zeros(3)).unbalance_percent))
    def test_window_leakage_and_frequency_tracking(self):
        t=np.arange(self.fs)/self.fs
        x=np.sqrt(2)*120*np.sin(2*np.pi*60.4*t)
        box=fft_spectrum(x,self.fs,"boxcar")
        hann=fft_spectrum(x,self.fs,"hann")
        far=(box.frequencies_hz>80)&(box.frequencies_hz<500)
        self.assertLess(np.max(hann.rms_amplitude[far]),np.max(box.rms_amplitude[far]))
        h=harmonic_analysis(x,self.fs,60.4)
        self.assertAlmostEqual(float(h.amplitudes_rms[0]),120,places=8)
        self.assertLess(float(h.thd_percent),1e-8)
    def test_aliasing(self):
        fs=1000
        t=np.arange(fs)/fs
        # A 700 Hz sinusoid sampled at 1 kHz is indistinguishable from -300 Hz.
        np.testing.assert_allclose(np.sin(2*np.pi*700*t),-np.sin(2*np.pi*300*t),atol=1e-11)
        spec=fft_spectrum(np.sin(2*np.pi*700*t),fs)
        self.assertEqual(spec.frequencies_hz[np.argmax(spec.rms_amplitude)],300)
    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            fft_spectrum([1,2,3,4],0)
        with self.assertRaises(ValueError):
            harmonic_analysis(np.ones(100),1000,60,15)
        with self.assertRaises(ValueError):
            sequence_components([1,2])
        with self.assertRaises(ValueError):
            sliding_rms(np.ones(10),20,1)

class DisturbanceTests(unittest.TestCase):
    cfg=SystemConfig()
    def test_healthy_no_false_events(self):
        self.assertEqual(detect(simulate_scenario(self.cfg).measured).events,())
    def test_all_default_disturbances(self):
        expected={"sag":"A","swell":"B","interruption":"ABC","overcurrent":"C",
                  "phase_loss":"A","imbalance":"ABC","harmonics":"A","frequency":"ABC"}
        for kind in KINDS:
            with self.subTest(kind=kind):
                event=example_event(kind)
                scenario=simulate_scenario(self.cfg,event)
                result=detect(scenario.measured)
                hits=[e for e in result.events if e.kind==kind and e.phase==expected[kind]]
                self.assertEqual(len(hits),1)
                e=hits[0]
                self.assertEqual(e.recovery_status,"recovered")
                self.assertGreaterEqual(e.detected_s,event.start_s)
                self.assertLess(e.detected_s-event.start_s,.13)
                self.assertLess(abs(e.estimated_start_s-event.start_s),.07)
                self.assertLess(abs(e.estimated_end_s-event.end_s),.07)
                self.assertLess(abs(e.duration_s-.5),.08)
                allowed={(kind,expected[kind])}
                if kind=="swell":
                    allowed.add(("overcurrent","B"))
                self.assertEqual({(e.kind,e.phase) for e in result.events},allowed)
    def test_sag_physical_current_and_voltage(self):
        s=simulate_scenario(self.cfg,example_event("sag")).measured
        # Exactly 12 nominal cycles, well inside the event.
        mask=(s.time_s>=.4)&(s.time_s<.6)
        np.testing.assert_allclose(np.sqrt(np.mean(s.voltage_v[mask]**2,axis=0)),[78,120,120],atol=.01)
        self.assertAlmostEqual(float(np.sqrt(np.mean(s.current_a[mask,0]**2))),.65*9.5817,places=3)
    def test_load_switch_inductor_continuity(self):
        healthy=simulate_scenario(self.cfg).measured
        s=simulate_scenario(self.cfg,example_event("overcurrent")).measured
        n=round(.25*self.cfg.sample_rate_hz)
        np.testing.assert_allclose(s.current_a[:n+1],healthy.current_a[:n+1],atol=1e-10)
        np.testing.assert_allclose(s.voltage_v,healthy.voltage_v)
        mask=(s.time_s>=.4)&(s.time_s<.6)
        expected=120/np.hypot(3,2*np.pi*60*.02)
        self.assertAlmostEqual(float(np.sqrt(np.mean(s.current_a[mask,2]**2))),expected,places=2)
    def test_frequency_phase_continuity(self):
        e=example_event("frequency")
        s=simulate_scenario(self.cfg,e).measured
        n=round(e.start_s*self.cfg.sample_rate_hz)
        np.testing.assert_allclose(s.voltage_v[n],simulate_scenario(self.cfg).measured.voltage_v[n],atol=1e-10)
        mask=(s.time_s>=.4)&(s.time_s<.6)
        self.assertLess(abs(estimate_frequency(s.voltage_v[mask],self.cfg.sample_rate_hz)-61.5),.03)
    def test_higher_harmonic_with_configured_monitor(self):
        e=replace(example_event("harmonics"),harmonic_order=11,magnitude=.12)
        result=detect(simulate_scenario(self.cfg,e).measured,MonitorConfig(max_harmonic=15))
        hit=next(e for e in result.events if e.kind=="harmonics" and e.phase=="A")
        self.assertAlmostEqual(hit.extreme_value,12,delta=.1)
    def test_active_at_end(self):
        e=replace(example_event("sag"),end_s=1.)
        r=detect(simulate_scenario(self.cfg,e).measured)
        hit=next(event for event in r.events if event.kind=="sag")
        self.assertIsNone(hit.estimated_end_s)
        self.assertEqual(hit.recovery_status,"active_at_end")
    def test_short_pulse_rejected_with_persistence(self):
        e=Disturbance("sag",start_s=.25,end_s=.251,phases=(0,),magnitude=.5)
        r=detect(simulate_scenario(self.cfg,e).measured)
        self.assertEqual(r.events,())
    def test_invalid_disturbance_and_monitor(self):
        with self.assertRaises(ValueError):
            simulate_scenario(self.cfg,Disturbance("frequency",phases=(0,)))
        with self.assertRaises(ValueError):
            simulate_scenario(self.cfg,Disturbance("swell",magnitude=.8))
        with self.assertRaises(ValueError):
            MonitorConfig(sag_enter=.95,sag_exit=.92)
        with self.assertRaises(ValueError):
            detect(simulate_scenario(self.cfg).measured,MonitorConfig(sample_rate_hz=8000))
    def test_moderate_noise_healthy(self):
        w=simulate_scenario(self.cfg).measured
        rng=np.random.default_rng(42)
        measured=Waveforms(w.time_s,w.voltage_v+rng.normal(0,.15,w.voltage_v.shape),
                           w.current_a+rng.normal(0,.02,w.current_a.shape))
        self.assertEqual(detect(measured).events,())

if __name__=="__main__":
    unittest.main()
