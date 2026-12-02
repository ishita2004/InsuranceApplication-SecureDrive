"""AI eval fixtures. Rules mode by default; set AI_PROVIDER=anthropic (and credentials) to evaluate the Claude path."""

import logging
import os

import pytest

from insurance_shared.ai import DEFAULT_MODEL, build_llm_client


@pytest.fixture(scope="session")
def llm():
    provider = os.environ.get("AI_PROVIDER", "rules")
    return build_llm_client(provider, os.environ.get("AI_MODEL", DEFAULT_MODEL))


@pytest.fixture(autouse=True, scope="session")
def _quiet_agent_logs():
    logging.getLogger("claim_service").setLevel(logging.WARNING)
    logging.getLogger("fraud_service").setLevel(logging.WARNING)
    logging.getLogger("document_service").setLevel(logging.WARNING)
