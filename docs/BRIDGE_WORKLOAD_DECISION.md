# Stage 7C workload decision and release preparation

## Native Bridge capability check

| Capability | Evidence |
| --- | --- |
| Replace, delete or exclude a practice case | Unresolved. The privacy policy describes case deletion but supplies no supported operation or fixed-run exclusion selector. Preserve the existing task. |
| Create a separate versioned workload | Documented workload creation. Prepare a unique name and the existing verified schema, plus the 13-case practice-only payload from Stage 7A. Creation, import and grading setup remain pending confirmation of import effects and the fixed runner. |
| Fixed baseline, exactly one request per case, zero provider retries | Unresolved. The published runnable example uses adaptation. |
| Disable repair and fallback, cap output | Verified through Stage 7B configuration read-back, with a 1,500-token model parameter. Enforcement by a baseline-only runner is unresolved. |
| Deterministic graders | Exact, normalized, number, set and presence modes documented. Local deterministic scoring verified. Native call accounting and edge-case behavior are unresolved. |
| Estimate | The estimate route is documented for adaptation. Baseline-only body, temporary holds and estimated request count are unresolved. |
| Per-case results | Run report retrieval and failure results documented for adaptation. A full programmatic per-case baseline contract is unresolved. |
| Live Name | Documented deployment from a saved configuration and cfg: addressing. No publication approved. |

Sources [Workload guide](https://bridge.wekoya.tech/docs/workloads), [API and grading reference](https://bridge.wekoya.tech/docs/model-status), [Bridge privacy policy](https://bridge.wekoya.tech/privacy). The authenticated workload reads and configuration read-back are in the Stage 7B report. Stage 7C made no remote modifications.

## Three evaluation routes

| Route | Controls and costs | Decision |
| --- | --- | --- |
| Existing native workload | Requires a supported pilot replacement or exclusion. Target 13 requests, zero grader calls, retries, repair and fallback, 1,500 output tokens per case. Pricing, holds and per-case export require confirmation. | Preferred if Bridge verifies all controls. Demonstrates the full native task lifecycle. |
| Clean versioned native workload | Use a separate workload with exactly the 13 hash-verified practice cases and a capped configuration. Exclude the legacy pilot and keep all seven holdouts local. Same unresolved execution and cost controls. | Preserves the pilot while allowing a clean native comparison if the fixed runner exists. |
| Application-controlled Bridge inference | Use the existing direct client and frozen prompt, with one planned request per practice case, 1,500 output tokens per request and deterministic offline grading. Stop on ambiguous submission instead of retrying. Provider internal retry or hold behavior remains unverified. | Fallback for an explicitly approved later run. Demonstrates reproducible scoring around live Bridge inference. Native evaluation remains unverified. |

At direct catalog rates, the local reference is NGN 22.50 with 10,621 input and 4,446 output tokens, or NGN 81.70 with the same input and 19,500 output tokens. Neither is a remote quote or spending ceiling. Historical direct expenditure is NGN 4.86 Bridge-reported. NGN 0.87 is the separate batch estimate. The actual batch charge remains unavailable.

## Draft support inquiry

Hi Bridge team,

I’ve verified direct PDF inference and native batch processing in an invoice application. I’m preparing a reproducible fixed baseline before comparing configurations. Could you share the supported API or console workflow for replacing or excluding an existing case and running exactly one inference per practice case on a fixed configuration, with retries, repair, fallback and adaptation disabled?

Can the run use deterministic graders only, obtain a non-billable estimate with any temporary hold disclosed, and export per-case outputs, grades, usage and latency programmatically? I would also appreciate guidance on whether to preserve the original workload and use a separate versioned workload for this baseline.

Thanks,
Faloye Samuel

## Release separation

Develop and test the authenticated portal on loopback using saved synthetic receipts. For hosted release, retain the credential-free public site, the authenticated portal configuration and the separate private worker. Keep the worker and portal on the same persistent job storage where deployed together. Verify schema migrations against a backup before starting the worker, and keep readiness, session secrets and OAuth mounts distinct from build-time values. Require separate approval for push, deployment, credential provisioning and any billable hosted acceptance. Hosted heartbeat, restart, retention and scheduler behavior require verification after deployment.
