# Wekoya billing reconciliation

9 December 2026. Public documentation and saved project evidence reviewed locally. The hosted and Console figures are from the operator's verification. No authenticated billing requests or new inference were performed.

| Scope | Reported NGN | Recorded tokens | Attempts or requests |
| --- | ---: | ---: | ---: |
| Hosted application ledger | 7.83 | 6,739 | 6 |
| Administrator | 4.63 | 4,490 | 4, including one unpriced batch item |
| Reviewers | 3.20 | 2,249 | 2 |
| Wekoya Console, last 30 days | 27.73 | — | 12 |

The Console showed NGN 1,972.27 available credit. The NGN 19.90 difference compares different reporting scopes and has no request-level attribution yet. The batch item contributes tokens and one attempt to the hosted ledger while its final charge remains unavailable.

## Historical evidence

- Three verified synthetic direct calls reported NGN 1.74, 1.45 and 1.67, or NGN 4.86 across three unique request IDs. The NGN 1.74 receipt is present in two local snapshots and represents one call. Overlap with hosted and Console figures requires matching IDs and wallet scope. [Historical verification](STAGE_8D_EXPENDITURE_RECONCILIATION.md)
- The verified local batch item used 1,159 tokens. Its NGN 0.87 catalogue estimate is separate from the actual charge, which neither saved batch response supplied. Wekoya documents a hold followed by settlement on actual usage, half-price batch rates and item-level request IDs in results. Existing results have a documented 30-day retention window. [Local batch evidence](NATIVE_BATCH_VERIFICATION.md) · [Wekoya batch contract](https://bridge.wekoya.tech/docs/batches)
- The rotated hosted key's recorded model discovery was non-inference. Older keys and local experiments may cover different traffic. Wekoya keeps key attribution with usage records and documents per-key and per-app usage. The Playground uses a separate temporary key and bills live rates. The record reviewed does not establish a Playground or evaluation contribution to the difference. [Release preparation](STAGE_9A_RELEASE_PREPARATION.md) · [Wekoya changelog](https://bridge.wekoya.tech/changelog) · [Wekoya usage metadata](https://bridge.wekoya.tech/privacy) · [Wekoya Playground FAQ](https://bridge.wekoya.tech/docs/faq)

## Supported read-only paths

Wekoya documents company-key access with the `usage` scope to `GET /v1/wallet` and the `GET /v1/usage` family, including summary, sessions and requests. Company owner/admin keys can see company-wide activity and transactions. Other company keys can see their own requests. `GET /v1/apps/{app_id}/usage` provides grouped totals by UTC day, model or end user for tagged traffic. The budget MCP tool reports balance and spending context. This wallet's scope and entitlement, pagination, older or revoked-key visibility, and exact request-ID and charge fields still need a read-only contract check. No supported request-level CSV export was found in the reviewed public docs. Ask Wekoya for an authorized export or clarification if API coverage is insufficient. [Companies and apps](https://bridge.wekoya.tech/docs/companies) · [Wekoya MCP](https://bridge.wekoya.tech/docs/mcp)

## Proposed reconciliation

1. Use a separately approved server-side read-only credential for the correct wallet. Verify scope, charge units, IDs, pagination, retention and time boundaries on a bounded historical window. Align provider UTC reporting with application reporting in Africa/Lagos. Record the window and coverage.
2. Join direct attempts by verified provider request ID. The client prefers the `x-request-id` header and falls back to the completion ID. Verify the provider usage namespace. For batches, retain both batch and item correlation while confirming how the item request ID maps to settlement. Exclude holds and avoid counting batch totals alongside the same item charges.
3. Keep deduplicated reconciliation evidence keyed by wallet and provider charge/request identity. Keep application-reported, estimated and provider-settled amounts separate. Classify matched hosted, confirmed external, provider-only unattributed, application-only and charge mismatch. Key, timestamp, model and tokens can guide investigation. Entries without a verified match stay unresolved.
4. Keep account-level reconciliation administrator-only. Keep credentials and raw evidence in the private job. Use app labels prospectively if approved. Keep the process read-only and independent of inference and admission.

The presentation change requires no billing integration, schema migration, environment import or current Coolify action. An approved future rollout would rebuild and deploy the application image.
