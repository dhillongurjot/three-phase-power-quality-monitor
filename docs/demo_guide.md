# Demonstration and repository handoff

## Three-minute interview demonstration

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

## Screenshots for the GitHub README

Use browser full-screen or a cropped screenshot of the application content only.
Do not capture browser tabs, account information, private local paths or desktop
notifications. Suggested screenshots: healthy overview, sag RMS view, harmonics
spectrum, verification matrix. Save your own captures under docs/assets/ with
descriptive names and add Markdown image links to README as desired. Existing
README plots are actual generated numerical data, not application screenshots.

## Final local checks

```sh
python -m pip install -r requirements.txt
python -m pytest -v
python demo_day4.py --event sag
open reports/engineering_report.xlsx
python -m streamlit run app.py
```

The report includes the full waveform samples. It is a generated snapshot,
not a spreadsheet circuit simulator. Do not commit local generated reports,
SQLite databases or virtual environments; they are already gitignored.
The frozen verification CSV/JSON files and documentation figures should
remain tracked for reproducibility.

## Optional public deployment

The app binds to 127.0.0.1 by default. For a deployment environment that
provides secure web access, override the binding and use its supplied port:

```sh
python -m streamlit run app.py --server.address 0.0.0.0 --server.port 8501
```

Deploy only the simulation application. Do not attach real electrical
equipment or expose private files. A public system needs appropriate
authentication/HTTPS, session isolation, persistent storage and resource limits;
local SQLite storage can be ephemeral or shared on hosted platforms.
The project is not deployed by this update.

## GitHub release

Check existing Git status and remote first:

```sh
git status
git remote -v
git add .
git commit -m "Complete power quality monitor with engineering reports"
```

If no GitHub repository exists, create an empty public repository named
three-phase-power-quality-monitor through your signed-in GitHub account.
Use the actual repository URL from GitHub in the next command; don't
initialize a second README on the remote if the local history already exists.

```sh
git remote add origin <actual-repository-URL>
git push -u origin main
```

If an origin already exists, inspect it and push to the intended repository
rather than adding or replacing the remote blindly. Review the Actions tab.
CI is configured but the remote run must be confirmed after upload.

After verifying the final version, optionally tag it:

```sh
git tag -a v1.0.0 -m "Simulation monitor release"
git push origin v1.0.0
```

Choose a repository license separately if you want others to be able to
reuse the project under specified terms.
