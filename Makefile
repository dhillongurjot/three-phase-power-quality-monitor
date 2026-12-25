.PHONY: test demo plot disturbances adc verify app report figures
test:
	python -m pytest -q
demo:
	python demo.py
plot:
	python demo.py --plot
disturbances:
	python demo_day2.py --all
adc:
	python demo_day3.py --event sag --bits 12
verify:
	python -m src.monte_carlo --workers 4
app:
	python -m streamlit run app.py
report:
	python demo_day4.py --event sag
figures:
	python generate_figures.py
