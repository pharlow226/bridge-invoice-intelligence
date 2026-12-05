# Coding agent instructions — Bridge Invoice Intelligence
Read `docs/PROJECT_SPEC.md`, `docs/BRIDGE_INTEGRATION_FINDINGS.md` and `docs/IMPLEMENTATION_TRACKER.md` before coding. Keep private preparation, review archives, and held-out evidence out of version control until the final evaluation permits release of held-out material.

Build a small invoice-processing demonstration. Bridge is the sole AI inference provider. Use native Bridge evaluation and optimisation. Python owns deterministic financial validation and orchestration. No automatic payments, frontend, RAG, external OCR, Redis or additional database service. Report only observed benchmarks and verified capabilities.

Work one stage at a time; inspect existing files before changes. Write tests before marking a stage complete. Record commands, actual outputs, failures and changed files. Never expose API keys, invoice personal data, base64 documents or Google credentials in logs or Git. Use synthetic fixtures by default. Do not run paid evaluations, deploy, or push without approval. Verify current Bridge contracts before implementing uncertain endpoints. Preserve printed values separately from normalized values. Never silently correct financial discrepancies.

Treat idempotency, concurrency and restart recovery as activation gates. Follow the [processing contract](docs/IDEMPOTENCY_AND_CONCURRENCY_CONTRACT.md). Keep automation disabled until its mocked concurrency and failure-injection tests pass. Quarantine uncertain billable submissions and reconcile them before considering a retry.

Treat Drive as the shared intake boundary. The optional Gmail module has separate credentials, checkpoints and failure handling. Direct Drive processing must work without Gmail credentials. Preserve email and Drive provenance, deduplicate unchanged bytes across channels, and use one downstream job, extraction, validation, routing and audit pipeline. Verify and release the Drive workflow first.

## Documentation and GitHub synchronization

For every significant feature, architectural change, security improvement, integration, bug fix, or verification milestone:

1. Update the public README, the dated changelog, the implementation tracker, and the relevant technical evidence.
2. Run the relevant tests. Record actual results and distinguish local, mocked, and live verification.
3. Commit the implementation and its documentation together. Push only changes approved for public release. An approved publication milestone remains open until the approved changes are synchronized with GitHub.

Keep the README current on the business problem, architecture, workflow, stack, Bridge and Drive integration, SQLite safeguards, duplicate prevention, failure recovery, financial validation, credential security, verified tests, measured evaluation and inference metrics, demonstration URL, setup and deployment. Identify pending functionality and limitations. Never publish credentials, OAuth tokens, private interview materials, or held-out answers.
