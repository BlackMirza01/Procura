.PHONY: install lint test security frontend check

PYTHON ?= python3

install:
	$(PYTHON) -m pip install -r requirements-dev.txt
	cd frontend && npm ci

lint:
	ruff check .

test:
	cd backend && PYTHONPATH=. python -m pytest -q

security:
	bandit -q -r backend -c pyproject.toml -ll
	pip-audit -r backend/requirements.txt

frontend:
	cd frontend && npm run build

# Everything CI runs, in the same order.
check: lint test security frontend
