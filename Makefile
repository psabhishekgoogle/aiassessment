PYTHON ?= python3
IMAGE_NAME ?= trailcraft-agent
IMAGE_TAG ?= local
PORT ?= 8080

.PHONY: help install lint format typecheck security test eval eval-live demo api web mcp docker-build docker-run tf-validate clean

help: ## Show available commands
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

install: ## Install package with dev, MCP, and OTLP extras in editable mode
	$(PYTHON) -m pip install --upgrade pip
	$(PYTHON) -m pip install -e ".[dev,mcp,otlp]"

lint: ## Run Ruff linter and format check
	ruff check trailcraft tests evals
	ruff format --check trailcraft tests evals

format: ## Auto-format code with Ruff
	ruff check --fix trailcraft tests evals
	ruff format trailcraft tests evals

typecheck: ## Run static typing checks with Mypy
	mypy trailcraft evals

security: ## Run Bandit static security scan
	bandit -r trailcraft -q -ll

test: ## Run unit and integration test suite
	pytest --cov=trailcraft --cov-report=term-missing

eval: ## Run deterministic offline agent evaluation suite
	$(PYTHON) -m evals.run_eval

eval-live: ## Run evaluation suite against live Gemini backend (requires GOOGLE_API_KEY)
	$(PYTHON) -m evals.run_eval --live

demo: ## Run offline synthetic multi-stage trip concierge walkthrough (no API key needed)
	$(PYTHON) -m trailcraft demo --origin "Portland" --budget 650 --nights 2 --interests "hiking,coffee,kayaking" --trace

api: ## Start FastAPI HTTP/SSE + A2A server
	uvicorn trailcraft.api:app --host 0.0.0.0 --port $(PORT) --reload

web: ## Launch Google ADK interactive developer UI from repo root
	adk web . --port 8000

mcp: ## Start standalone synthetic Eco Standards MCP server over stdio
	$(PYTHON) -m trailcraft.mcp_server

docker-build: ## Build production multi-stage container image
	docker build -t $(IMAGE_NAME):$(IMAGE_TAG) .

docker-run: ## Run container locally with .env config
	docker run --rm -p $(PORT):8080 --env-file .env $(IMAGE_NAME):$(IMAGE_TAG)

tf-validate: ## Format-check and validate Terraform deployment configuration
	terraform -chdir=terraform fmt -check -recursive
	terraform -chdir=terraform init -backend=false -input=false
	terraform -chdir=terraform validate

clean: ## Remove generated caches and local scratch output
	rm -rf .pytest_cache .mypy_cache .ruff_cache .coverage htmlcov dist build *.egg-info .runtime
