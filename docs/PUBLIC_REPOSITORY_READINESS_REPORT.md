# Public repository readiness

> **Historical Stage 3 record (December 2026):** Initial commits through `bbbc3bc60047ec74fb36dd3a155cf4a8bbc67733` were published under the MIT License ([`LICENSES/LICENSE-MIT-HISTORICAL.txt`](../LICENSES/LICENSE-MIT-HISTORICAL.txt)). Subsequent revisions are source-available under the [`Bridge Invoice Intelligence — Source-Available Evaluation Licence v1.0`](../LICENSE).

At Stage 3 readiness, the repository included an MIT license, a root README, public technical documentation under `docs/`, and synthetic practice fixtures. Dependency code and third-party assets are not bundled. The fictional invoices are marked as synthetic.

The seven held-out documents, source data, expected answers and per-case metadata are local and excluded by Git. The public manifest exposes case IDs, formats, split and scenario descriptions. The generator has no held-out supplier names or line-item amounts and requires the private source input to regenerate those cases. Preserve these exclusions until the final evaluation is recorded.

Local environment files, credential files, runtime receipts and databases, interview preparation, master context, and verification archives remain excluded. The Stage 2 archive is private even though it contains a copy of earlier project source. Please review a redacted dashboard export before adding any account-specific evidence to public docs.

Stage 3 adds Bridge and Drive adapters verified with mocks. The local suite passed 51 tests. Git warned that it might treat some original PDFs as text, so binary attributes were added and the staged practice PDFs and JPEGs were checked against all 13 recorded SHA-256 hashes. The staged review also checks common secret patterns and private paths. Live inference, Drive access, and publishing remain gated. The [implementation tracker](IMPLEMENTATION_TRACKER.md) records the open checks.
