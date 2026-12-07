# Contributing

Thank you for exploring TrailCraft. Because this is a public sample repository, please keep all sample data strictly synthetic and avoid committing credentials, internal URLs, or personal data.

## Local Workflow

1. Create a virtual environment and install dependencies:
   ```bash
   python3 -m venv .venv && source .venv/bin/activate
   make install
   ```
2. Copy `.env.example` to `.env` if testing live Gemini calls.
3. Run quality gates before opening a pull request:
   ```bash
   make lint
   make typecheck
   make security
   make test
   make eval
   ```
4. If updating files under `terraform/`, run `make tf-validate`.
