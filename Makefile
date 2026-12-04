.PHONY: install run test lint scan demo

install:  ## Install with dev tools
	pip install -e ".[dev]"

run:      ## API and web app on http://127.0.0.1:8000 (demo stores are created on first start)
	uvicorn lastbite.api:app --reload

test:     ## Run the tests
	pytest -q

lint:     ## Check code style
	ruff check src tests

scan:     ## Run the alert scan once (for cron)
	python -m lastbite scan

demo:     ## Build the static demo snapshot, then open web/index.html?demo with any static server
	python -m lastbite export-demo web/demo/snapshot.json
