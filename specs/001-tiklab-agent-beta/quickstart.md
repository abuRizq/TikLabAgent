# Quickstart: TikLabAgent Beta

**Branch**: `001-tiklab-agent-beta` | **Date**: 2026-03-15

## Prerequisites

- Python 3.13+
- A RouterOS device reachable over SSH (lab CHR or hardware)
- An LLM API key (OpenAI or compatible provider for PydanticAI)
- SSH credentials for the RouterOS device

## Setup

```bash
# Clone and enter the project
cd TikLabAgent

# Create virtual environment
python -m venv .venv

# Activate (Linux/macOS)
source .venv/bin/activate

# Activate (Windows PowerShell)
.venv\Scripts\Activate.ps1

# Install dependencies
pip install -e ".[dev]"
```

## Configuration

Create a `.env` file in the project root:

```env
TIKLAB_ROUTER__HOST=192.168.88.1
TIKLAB_ROUTER__PORT=22
TIKLAB_ROUTER__USERNAME=admin
TIKLAB_ROUTER__PASSWORD=yourpassword
TIKLAB_LLM_API_KEY=sk-...
TIKLAB_LLM_MODEL=openai:gpt-4o
TIKLAB_DB_PATH=tiklab_agent.db
TIKLAB_ARTIFACTS_DIR=artifacts
TIKLAB_HOST=127.0.0.1
TIKLAB_PORT=8400
```

## First Run

```bash
# Start the agent server
python -m tiklab_agent.cli.main serve

# The review UI is available at http://127.0.0.1:8400
```

## Start a Diagnosis Session

```bash
# Via CLI
python -m tiklab_agent.cli.main diagnose "internet is unstable on WAN2"

# Or via the review UI at http://127.0.0.1:8400
# Enter the problem description and click "Start Session"
```

## What Happens

1. The system connects to your RouterOS device over SSH.
2. It captures the router identity (for fingerprinting).
3. **ExploreMode**: Collects evidence — config export, interface telemetry, route table, mangle rules, NAT rules, ping probes, logs.
4. **ConvergeMode**: Generates competing hypotheses, ranks them by confidence, and determines if the issue matches a supported playbook.
5. If a playbook matches with sufficient confidence → an **ActionPlan** is compiled and presented for review.
6. If no playbook matches or confidence is low → an **Advisory** is presented with probable causes and manual steps.
7. Review the plan in the UI. Approve to execute, or reject.
8. On approval → **preflight drift check** → **stepwise execution** → **post-checks** → results.

## Running Tests

```bash
# All tests
pytest

# Unit tests only
pytest tests/unit/

# Integration tests (requires mock gateway or lab router)
pytest tests/integration/

# Contract tests
pytest tests/contract/

# With coverage
pytest --cov=tiklab_agent --cov-report=term-missing
```

## Project Layout

```text
src/tiklab_agent/
├── app.py              # FastAPI application
├── config.py           # Settings (Pydantic BaseSettings)
├── domain/             # All Pydantic models and enums
├── flow/               # DynamicFlowEngine state machine
├── reasoning/          # PydanticAI agents (intent, hypothesis, advisory)
├── routeros/           # RouterGateway protocol + Scrapli implementation
├── evidence/           # Evidence collection (telemetry, probes)
├── playbooks/          # Playbook registry + domain playbooks
├── actions/            # Action Capsule definitions
├── planning/           # Plan compiler, constraint field, review builder
├── approval/           # Approval controller
├── execution/          # Safe executor, preflight checker
├── health/             # Post-execution health checks
├── rollback/           # Rollback orchestrator, reconnect controller
├── review/             # FastAPI review routes + Jinja2 templates
├── store/              # SQLite + filesystem artifact storage
├── audit/              # Audit ledger
└── cli/                # CLI entry point
```

## Key Commands Reference

| Command | Purpose |
|---------|---------|
| `python -m tiklab_agent.cli.main serve` | Start the agent server with review UI |
| `python -m tiklab_agent.cli.main diagnose "<problem>"` | Start a diagnosis session from CLI |
| `pytest` | Run all tests |
| `pytest tests/unit/` | Run unit tests only |
