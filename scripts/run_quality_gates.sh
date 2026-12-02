#!/usr/bin/env bash
# Runs the CI quality gates locally in pipeline order (stage 7 needs a running Docker daemon).
set -euo pipefail
cd "$(dirname "$0")/.."
export PASSWORD_HASH_ITERATIONS=1000

step() { printf '\n\033[1m== %s ==\033[0m\n' "$1"; }

step "1 Lint";               ruff check .
step "2 Unit";               python -m pytest -q services/*/tests/unit tests/unit
step "3 Integration";        python -m pytest -q services/*/tests/integration tests/integration
step "4 API contract";       python -m pytest -q tests/api-contract
step "5 Harness evaluation"; python -m pytest -q tests/ai-evals tests/performance && python scripts/run_evals.py
step "6 Security scan"
if command -v bandit >/dev/null; then bandit -q -r shared services -x "*/tests/*" -ll; else echo "bandit not installed (pip install bandit)"; fi
if command -v pip-audit >/dev/null; then for r in services/*/requirements.txt; do pip-audit -r "$r"; done; else echo "pip-audit not installed"; fi
step "7 Docker build"
if docker info >/dev/null 2>&1; then
  for svc in customer policy claim document fraud notification; do
    docker build -q -f "services/$svc-service/Dockerfile" -t "insurance/$svc-service:local" .
  done
else
  echo "Docker daemon not running — skipped"
fi
