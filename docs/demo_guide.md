# Demonstration guide

## Example demonstration

1. Start the dashboard with `python -m streamlit run app.py`.
2. System overview: show the healthy 120 V RMS, 9.58 A RMS, 2.75 kW and
   ~0.798 power factor. Show the three-cycle waveforms and explained phase lag.
3. Disturbance simulator: phase A sag, magnitude 0.65, interval 0.25–0.75 s.
   Run the scenario; show detection near 0.2667 s.
4. Power quality analysis: run a third-harmonic injection at 0.15 pu, use the
   selected spectral window inside the event, show 180 Hz and 15% voltage THD.
5. Verification: show the actual 1,000-case confusion matrix, strict recall,
   mean latency, weak imbalance cases and ADC comparison.
6. Event history: show persistent event rows. Engineering reports: prepare
   and download the workbook, show the Summary and the RMS charts.
7. End with the model limits and how a fresh validation set would be used.

## Dashboard screenshots

Use browser full-screen or a cropped screenshot of the application content only.
Do not capture browser tabs, account information, private local paths or desktop
notifications. Suggested screenshots: healthy overview, sag RMS view, harmonics
spectrum, verification matrix. Save your own captures under docs/assets/ with
descriptive names and add Markdown image links to README as desired. Existing
README plots are actual generated numerical data, not application screenshots.

## Local checks

```sh
python -m pip install -r requirements.txt
python -m pytest -v
python export_report.py --event sag
open reports/engineering_report.xlsx
python -m streamlit run app.py
```

The report includes the full waveform samples. It is a generated snapshot,
not a spreadsheet circuit simulator. Do not commit local generated reports,
SQLite databases or virtual environments; they are already gitignored.
The frozen verification CSV/JSON files and documentation figures should
remain tracked for reproducibility.

