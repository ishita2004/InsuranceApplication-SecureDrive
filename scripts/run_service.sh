#!/usr/bin/env bash
# Run one service locally without Docker:  scripts/run_service.sh claim
# Note: with EVENT_BUS=memory each process has its own bus, so cross-service events need RabbitMQ
# (docker compose up rabbitmq, then EVENT_BUS=rabbitmq scripts/run_service.sh claim).
set -euo pipefail
cd "$(dirname "$0")/.."
name="${1:?usage: run_service.sh <customer|policy|claim|document|fraud|notification>}"
declare -A ports=([customer]=8001 [policy]=8002 [claim]=8003 [document]=8004 [fraud]=8005 [notification]=8006)
export PYTHONPATH="shared:services/${name}-service"
exec uvicorn --factory "${name}_service.main:create_app" --port "${ports[$name]}" --reload
