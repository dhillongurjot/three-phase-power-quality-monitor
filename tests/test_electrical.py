import unittest
from dataclasses import replace
import numpy as np
from src.config import SystemConfig
from src.power_system import generate_voltages, Waveforms
from src.loads import simulate, integrate_rl
from src.measurements import measure, instantaneous_power, rms

class ElectricalTests(unittest.TestCase):
    def setUp(self):
        self.cfg = SystemConfig()
        self.waves = simulate(self.cfg, transient=False)
        self.m = measure(self.waves,60.)

    def test_balanced_voltage(self):
        self.assertEqual(len(self.waves.time_s),15360)
        np.testing.assert_allclose(self.waves.voltage_v.sum(axis=1),0,atol=1e-10)
        np.testing.assert_allclose(self.m.phase_voltage_rms_v,120,atol=1e-10)
        np.testing.assert_allclose(self.m.line_voltage_rms_v,120*np.sqrt(3),atol=1e-10)

    def test_phase_angles(self):
        np.testing.assert_allclose(self.m.voltage_phase_deg,[0,-120,120],atol=1e-10)
        lag = np.degrees(np.arctan(2*np.pi*60*.02/10))
        np.testing.assert_allclose(self.m.current_phase_deg,[0-lag,-120-lag,120-lag],atol=1e-10)

    def test_analytical_power(self):
        r,x = 10,2*np.pi*60*.02
        i = 120/np.sqrt(r*r+x*x)
        np.testing.assert_allclose(self.m.current_rms_a,i,atol=1e-10)
        self.assertAlmostEqual(self.m.total_active_w,3*i*i*r,places=8)
        self.assertAlmostEqual(self.m.total_fundamental_reactive_var,3*i*i*x,places=8)
        self.assertAlmostEqual(self.m.total_arithmetic_apparent_va,3*120*i,places=8)
        self.assertAlmostEqual(self.m.arithmetic_total_pf,r/np.hypot(r,x),places=10)
        np.testing.assert_allclose(self.m.displacement_power_factor,r/np.hypot(r,x),atol=1e-10)
        self.assertAlmostEqual(self.m.energy_kwh,3*i*i*r/3.6e6,places=12)

    def test_constant_total_power_and_neutral(self):
        np.testing.assert_allclose(instantaneous_power(self.waves).sum(axis=1),
                                   self.m.total_active_w,atol=1e-8)
        self.assertLess(self.m.neutral_current_rms_a,1e-10)

    def test_transient_accuracy(self):
        numerical = simulate(self.cfg)
        np.testing.assert_allclose(numerical.current_a,self.waves.current_a,atol=.001)
        m = measure(numerical,60)
        np.testing.assert_allclose(m.current_rms_a,self.m.current_rms_a,rtol=1e-4)

    def test_step_response(self):
        t,v = generate_voltages(self.cfg)
        # DC voltage step at t=0, physically continuous inductor current.
        actual = integrate_rl(np.full_like(v,100.),self.cfg,np.zeros(3))
        expected = 100/10*(1-np.exp(-10*t/.02))
        np.testing.assert_allclose(actual[:,0],expected,atol=1e-11)

    def test_pure_resistive(self):
        c = replace(self.cfg,inductance_h=(0.,0.,0.))
        w = simulate(c)
        np.testing.assert_allclose(w.current_a,w.voltage_v/10)
        self.assertAlmostEqual(measure(w,60).arithmetic_total_pf,1.)

    def test_unbalanced(self):
        c = replace(self.cfg,resistance_ohm=(10.,20.,30.))
        w = simulate(c,transient=False)
        m = measure(w,60.)
        expected = 120/np.abs(np.array([10,20,30])+1j*2*np.pi*60*.02)
        np.testing.assert_allclose(m.current_rms_a,expected)
        self.assertGreater(m.neutral_current_rms_a,1.)

    def test_distorted_true_power_factor(self):
        t = self.waves.time_s
        voltage = self.waves.voltage_v
        current = voltage/10 + np.sqrt(2)*3*np.sin(2*np.pi*180*t[:,None])
        m = measure(Waveforms(t,voltage,current),60.)
        np.testing.assert_allclose(m.displacement_power_factor,1.,atol=1e-10)
        np.testing.assert_allclose(m.true_power_factor,12/np.hypot(12,3),atol=1e-10)

    def test_invalid_configuration(self):
        for kwargs in ({"resistance_ohm":(0.,10.,10.)},{"sample_rate_hz":100},
                       {"duration_s":.0123},{"frequency_hz":float("nan")}):
            with self.assertRaises(ValueError):
                replace(self.cfg,**kwargs)
        with self.assertRaises(ValueError):
            measure(Waveforms(np.arange(4.),np.zeros((4,2)),np.zeros((4,2))),60)
    
    def test_zero_signal(self):
        w = Waveforms(self.waves.time_s,np.zeros_like(self.waves.voltage_v),
                      np.zeros_like(self.waves.current_a))
        m = measure(w,60.)
        self.assertEqual(m.total_active_w,0)
        self.assertTrue(np.isnan(m.arithmetic_total_pf))
        self.assertTrue(np.isnan(m.voltage_phase_deg).all())

if __name__ == "__main__":
    unittest.main()
