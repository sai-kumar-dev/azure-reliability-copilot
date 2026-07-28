.PHONY: install install-dev run test coverage lint format format-check typecheck verify docker-build docker-run demo-traffic
install:
	python -m pip install -r requirements.txt
install-dev:
	python -m pip install -r requirements-dev.txt
run:
	python -m uvicorn app.main:app --reload
test:
	python -m pytest
coverage:
	python -m pytest --cov=app --cov-report=term-missing --cov-report=xml --cov-fail-under=85
lint:
	python -m ruff check .
format:
	python -m ruff format .
format-check:
	python -m ruff format --check .
typecheck:
	python -m mypy app
verify: format-check lint typecheck coverage
docker-build:
	docker build -t azure-reliability-copilot .
docker-run:
	docker run --rm -p 8000:8000 --env-file .env azure-reliability-copilot
demo-traffic:
	python scripts/generate_demo_traffic.py --base-url http://localhost:8000
