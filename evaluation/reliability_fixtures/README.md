# Synthetic Financial Reliability Development Fixtures

These sanitized synthetic development fixtures verify deterministic monetary normalization, currency consistency, independent `Decimal` validation, pre-tax and post-tax discount handling, explicit `NOT_PAYABLE_MARKING` detection, and clean `03_Processed` vs `04_Human_Review` routing.

**Benchmark isolation:** These fixtures are strictly separate from the frozen 20-case evaluation benchmark (`evaluation/manifest.csv`: 13 practice cases in `evaluation/practice/` and 7 private held-out cases in `evaluation/held_out/`). No held-out case is duplicated or modified here. Formal extraction accuracy scoring remains a separate future Bridge evaluation milestone ([docs/FUTURE_BRIDGE_LIFECYCLE_ROADMAP.md](../../docs/FUTURE_BRIDGE_LIFECYCLE_ROADMAP.md)).

| Fixture | Scenario | Expected Arithmetic | Expected Routing |
| --- | --- | --- | --- |
| `orvellan-wrong-total` | Comma-formatted invoice with genuine `+₦2,000.00` grand-total error | `lines`, `subtotal`, `tax` Pass · `total` Fail (`+₦2,000.00`) | `04_Human_Review` (`ARITHMETIC_MISMATCH`) |
| `cendrix-multi-item` | Valid 3-line formatted invoice with complete TIN & dates | All checks Pass | `03_Processed` |
| `velmora-standard` | Valid standard `₦`-prefixed invoice with complete TIN & dates | All checks Pass | `03_Processed` |
| `percentage-discount-pretax` | 10% pre-tax trade discount (`₦100,000 − ₦10,000 = ₦90,000`, `7.5% = ₦6,750`, `Total = ₦96,750`) | All 6 checks Pass | `03_Processed` |
| `post-tax-discount` | Post-tax loyalty discount (`₦40,000 + ₦3,000 − ₦2,000 = ₦41,000`) | All applicable checks Pass | `03_Processed` |
| `not-payable-synthetic` | Valid arithmetic + `"Synthetic test document \| Not payable"` on PDF (empty model `review_reasons`) | All arithmetic checks Pass | `04_Human_Review` (`NOT_PAYABLE_MARKING`, `high` priority) |
