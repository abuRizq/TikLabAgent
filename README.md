# TikLabAgent

RouterOS operations agent for guided diagnosis and approved execution.

## Requirements

- Python 3.13+
- RouterOS device reachable over SSH

## Installation

```bash
pip install -e ".[dev]"
```

## Usage

```bash
tiklab-agent serve   # Start the review UI
tiklab-agent diagnose  # Run diagnosis (see quickstart)
```

## Development

See `specs/001-tiklab-agent-beta/` for design documents and `docs/OPERATING_MODEL.md` for runtime behavior.
