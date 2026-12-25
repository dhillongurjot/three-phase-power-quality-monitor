.PHONY: test demo plot
test:
	python -m pytest -q
demo:
	python demo.py
plot:
	python demo.py --plot
