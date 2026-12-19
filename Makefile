.PHONY: lint fmt test check eval eval-full

lint:
	ruff check .
	ruff format --check .

fmt:
	ruff check --fix .
	ruff format .

test:
	pytest --cov

check: lint test

eval:
	python evals/offers_extraction.py
	python evals/offers_end_to_end.py
	python evals/agent_runs.py
	python evals/size_normalisation_check.py
	python evals/trace_demo.py

eval-full: eval
	python evals/offers_ablation.py
