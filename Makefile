.PHONY: test demo plot disturbances adc verify app report figures
test:
	python -m pytest -q
demo:
	python demo.py
plot:
	python demo.py --plot
disturbances:
	python demo_disturbances.py --all
adc:
	python demo_acquisition.py --event sag --bits 12
verify:
	python -m src.monte_carlo --workers 4
app:
	python -m streamlit run app.py
report:
	python export_report.py --event sag
figures:
	python generate_figures.py
