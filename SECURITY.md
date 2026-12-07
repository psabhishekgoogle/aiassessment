# Security Policy

## Synthetic Example Guarantee

TrailCraft is a strictly synthetic sample agent created for educational and public demonstration purposes:

- All destinations, fares, carbon emission factors, lodging listings, activities, and weather forecasts in `trailcraft/data/catalog.py` are fictitious.
- No production systems, proprietary datasets, internal URLs, customer data, or credentials are bundled in this repository.
- Never commit `.env` files, API keys, service account JSON files, or Terraform state.

## Built-In Runtime Safeguards

- **PII Redaction**: Emails, phone numbers, credit card numbers, and secret-token patterns are masked before model invocations and before log emission.
- **Prompt Injection Screening**: Incoming requests matching common override/exfiltration patterns are intercepted before reaching the LLM.
- **Invocation Budget Guard**: A hard ceiling (`TRAILCRAFT_MAX_LLM_CALLS_PER_TURN`) caps model calls per request to prevent runaway loops or denial-of-wallet behavior.
- **Human-in-the-Loop Confirmation Gates**: Mutating persistence operations (`save_trip_record` and `delete_saved_trip`) require an explicit `confirmed=True` parameter enforced both inside the tool and centrally in `ObservabilityAndGuardrailPlugin`.
- **Container Hardening**: The `Dockerfile` uses a multi-stage build and executes under an unprivileged non-root UID.
- **Cloud Deployment**: Terraform provisions a dedicated least-privilege service account, stores API secrets via Secret Manager references only, disables unauthenticated Cloud Run access by default, and CI/CD uses Workload Identity Federation (OIDC) rather than static JSON keys.

## Reporting a Vulnerability

Please open a private security advisory on GitHub rather than posting exploit details in a public issue.
