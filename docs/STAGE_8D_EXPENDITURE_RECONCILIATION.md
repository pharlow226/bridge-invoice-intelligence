# Stage 8D expenditure reconciliation

8 December 2026. Local, read-only examination of the saved synthetic verification evidence. Amounts below are NGN.

| Execution | Direct reported | Persisted record coverage |
| --- | ---: | --- |
| Arovia `AC/26/041` | 1.74 | Pinned smoke receipt, imported canonical administrator job, administrator canary ledger and reviewer canary ledger. The same provider request ID matches both ledger snapshots. |
| Rivermark `DEMO-2026-005` | 1.45 | Administrator shared Drive canonical job and administrator canary ledger. The matching Gmail-origin direct request is absent from the reviewer capture ledger. |
| Zaveli `ZWS-26-81` | 1.67 | Isolated reviewer jobs database and reviewer canary ledger. This workspace is outside the administrator unique-job query, and the matching request is absent from the administrator canary ledger. |
| Revalo `REH/26/500` | Unavailable | Administrator job, native batch registry and unpriced batch ledger item. The separately derived 0.87 uses observed tokens and documented pricing. The copied ledger has no recorded reported or estimated charge on this item. |

The canonical administrator workspace source has four jobs. Arovia and Rivermark have reported costs and add to **3.19**. Revalo and the queued job supply no reported charge. The administrator canary ledger also totals **3.19** reported, with its additional unpriced native batch item. The screenshot harness paired the administrator jobs database with a copy of the reviewer canary ledger, whose default all-role filter reported **3.41** from Arovia and Zaveli. That ledger contains no Rivermark entry. These are actual dataset coverage differences. Neither total depends on invoice pagination.

The three independently verified direct receipts sum to **4.86** after counting the Arovia request once. The exact local database paths, workspace references, original fixture references and provider request IDs are documented in the ignored private record map. Matching was performed on existing provider request IDs, with no service calls or data changes.

## Hosted state

The intended hosted source of expenditure is the approved, persistent `/data/portal/usage.sqlite` on the shared Coolify volume. Administrator jobs use `/data/drive-state.sqlite` when the shared Drive queue is enabled, otherwise their scoped workspace database under `/data/portal`. Reviewer jobs remain workspace scoped under `/data/portal`. Scan evidence uses `/data/portal/operator.sqlite`. The release image does not package the local receipt or any canary databases. No historical verification workspace or ledger is preapproved for import. The hosted volume, billing contents and migrations must be verified separately after release approval. Synthetic evidence and hosted balances are separate datasets.

## Channel breakdown in the visual acceptance dataset

The copied reviewer ledger supplies one Drive direct row for Arovia and one Manual Upload direct row for Zaveli. It supplies no Gmail usage rows. The administrator canary ledger supplies one Gmail direct row for Rivermark and one unpriced Gmail native batch row for Revalo. The Gmail dashboard's unavailable usage in the visual dataset reflects missing rows in that ledger copy, while the canonical invoice totals come from the administrator job database. Display now distinguishes missing usage coverage from confirmed zero in a ledger with evidence. No attribution query or billing calculation changed.
