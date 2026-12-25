# Three-Phase Power Quality Monitor

Day 1 foundation — simulation only, not a protective relay or certified instrument.

## Getting started

On macOS (Apple Silicon), check `uname -m`, `python3.12 --version`, and `git --version`.
Use your existing native Python 3.12 or install it with `brew install python@3.12`.

From the project root:

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pytest -q
python demo.py
python demo.py --analytical
python demo.py --plot
```

The plot is written to `data/day1_waveforms.png`. The source tree also includes
a GitHub Actions test workflow. It has not been run in GitHub yet.

## Architecture

```
SystemConfig
    |
generate_voltages() [N, 3]
    |
steady_state_currents() OR integrate_rl()
    |
Waveforms(time, voltage, current)
    |
measure() -> Measurements -> demo / plots
```

Columns are always A, B, C. Time is seconds, voltage volts and current amperes.
Only the electrical simulation uses R and L. The measurement code receives
sample arrays and a configured fundamental frequency, not circuit parameters.

## Day 1 theory

- Phase voltage: v = sqrt(2) Vrms sin(2*pi*f*t + phase).
- ABC rotation: phase offsets 0, -120, +120 degrees.
- RL impedance: Z = R + j*2*pi*f*L.
- Steady current: I = V / Z (RMS phasors).
- RL differential equation: di/dt = (v-R*i)/L.
- Exact discrete update under linear interpolation of input:
  a = exp(-x), x = R*dt/L, m = 1-a,
  b1 = (1-m/x)/R, b0 = m/R-b1;
  i[k] = a*i[k-1] + b0*v[k-1] + b1*v[k].
- RMS = sqrt(mean(x^2)); active power = mean(v*i).
- Fundamental reactive power = imag(V1*conj(I1)), with RMS phasors.
- Arithmetic apparent power = sum of phase Vrms*Irms;
  arithmetic total PF = total P / arithmetic apparent power.
- Displacement PF = cos of fundamental voltage-current angle.
- Neutral return magnitude = rms(iA+iB+iC) under the ideal wye model.
- Energy = sum(p[k])*dt/3.6e6 in kWh.

Fundamental phasors use a least-squares fit to sin, cos, and DC terms.
The known fundamental frequency is not a blind estimate.
Day 1 enforces whole-cycle windows and initializes the RL load in steady state.

## Verified baseline

Actual analytical versus time-domain simulation results, one second at 15,360 Hz.

| Quantity | Analytical | Time domain |
| --- | ---: | ---: |
| Phase voltage (V RMS) | 120.0000 | 120.0000 |
| Line voltage (V RMS) | 207.8461 | 207.8461 |
| Phase current (A RMS) | 9.5817 | 9.5812 |
| Active power (W) | 2754.243 | 2754.105 |
| Fundamental reactive power (var) | 2076.650 | 2076.546 |
| Arithmetic apparent power (VA) | 3449.395 | 3449.222 |
| Arithmetic power factor | 0.798471 | 0.798471 |

Eleven unittest tests passed in the development environment (Python 3.12,
NumPy 2.3.5, SciPy 1.17.0). Tests also run with pytest when installed.
macOS execution is not yet verified.

## Model boundaries

- Ideal source and neutral; no feeder/source impedance or network topology.
- Each phase has a separate fixed linear RL load. No nonlinear load modelling.
- First-order hold is exact for the assumed interpolation, not for the true
  continuous sinusoid; a small discretization error is expected.
- Sampled peaks are not guaranteed to catch continuous-time peaks.
- Aggregate VA is the arithmetic phase sum, not standardized effective apparent power.
- Energy is a signed net integral over the uniformly sampled interval.
- Frequency estimation, unbalance factors, disturbance generation, detection,
  FFT, ADC, Monte Carlo, dashboard and reporting are future phases.
- No standards compliance, real grid access, hardware validation or protection claims.

## File guide

- `src/config.py`: physical defaults and input validation.
- `src/power_system.py`: sampled AC voltage source and waveform data structure.
- `src/loads.py`: exact sinusoidal solution and discrete RL response.
- `src/measurements.py`: measured sample metrics independent of load values.
- `demo.py`: command-line example and optional plot.
- `tests/test_electrical.py`: analytical, numerical and edge-case verification.

Next: add controlled source disturbances and independent sliding-window detection.
