# Setup, test, and demo commands

```bash
python3 -m pip install -U pip
python3 -m pip install -e ".[dev]"
# Or: make setup  (uses venv when available, otherwise --user)

make generate-synthetic-data SEED=20261204
make test
make demo-offline SCENARIO=grounded_oee_question
make demo-offline SCENARIO=governed_analysis
make demo-offline SCENARIO=unsafe_sql_rejected
make demo-offline SCENARIO=incident_freshness_breach
make demo-offline SCENARIO=malicious_runbook_injection
make demo-offline SCENARIO=offline_provider_fallback
make eval-offline
make report-latest
make demo-offline SCENARIO=adapter_fail_closed
```

No AWS credentials, Docker, paid models, or large local models are required. `adapter_fail_closed` prints `aws_call` false for the optional adapters. Live cloud behavior stays unavailable. See `docs/OPTIONAL_CLOUD_CHECKLIST.md`.
