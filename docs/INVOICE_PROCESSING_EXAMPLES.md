# Invoice Processing Reference Examples

## Stage 9B.5 local historical V3 supplement outcomes (11 December 2026)

**Correction note (12 December):** These original outcomes were written before the requirements traceability gate. A verified synthetic marking establishes classification, but the Administrator Rivermark record now routes to Human Review even when the process policy is `allow_demo`, because the Administrator context is not the designated demo reviewer. Model-only claims remain observations and cannot establish the classification. The previous `294/294` count is not current evidence for this correction.

These are isolated local candidate results, not hosted corrections. The targeted historical/financial tests passed `20/20`; the full suite passed `294/294` after making the already available optional `google_auth_oauthlib` package visible on `PYTHONPATH` (no installation or network). Historical evidence supplements are not new Bridge extractions and do not modify original extraction JSON.

| Invoice | Verified supplement evidence | V3 interpretation |
| --- | --- | --- |
| Rivermark | PDF text marks a synthetic demonstration document | Classification is `SYNTHETIC`; Administrator routing is Human Review, while only the explicitly configured demo reviewer context may satisfy `allow_demo`. |
| Ilavon | No tax line printed; subtotal equals total | Tax remains absent; tax/total checks remain uncheckable where required, rather than inferring zero tax. |
| Revalo | Existing verified `₦6,000` discount plus contextual date evidence | Discount and V3 date supplements remain separate, hash-bound evidence; historical extraction and V2 history stay intact. |
| Zaveli | Printed VAT `₦8,025` and levy `₦2,140` | Components sum to printed tax `₦10,165`; no genuine arithmetic discrepancy. |
| Meridale | Printed PO and payment reference | Optional references are surfaced; missing mandatory fields remain findings. |
| Tavren | Only printed VAT `₦7,500` on `₦80,000` subtotal | Genuine `₦1,500` VAT discrepancy remains; no balancing levy is fabricated. |
| Norvessa | Printed PO/payment reference and normalized missing TIN finding | References are surfaced with deterministic finding labels. |

No production records were changed. PROMPT_V2 remains active; hosted V3 compatibility, deployment and historical correction require separate authorization.

**Document status:** Locally verified reference dossier (**10 December 2026**)  
**Observed production baseline:** Commit `f0062fe` (`https://bridge.faloyesamuel.com`, `9` canonical hosted invoices, `₦13.39` settled expenditure)  
**Important distinction:** Every example below explicitly separates **(1) Historical Observed Behaviour on `f0062fe`**, **(2) Locally Verified Candidate Result (`248` passing pytest tests + isolated 9-invoice production snapshot dry-run/apply/replay at `₦0.00` + local Chromium 390/768/1440 px)**, and **(3) Hosted Production Verification (Pending controlled deployment and authorized OCI historical revalidation)**. All examples use synthetic, non-payable test fixtures.

---

## Summary Matrix

| Invoice | Workspace / Channel | Scenario | Observed Result (`f372530` V2 baseline) | Locally Verified Result (`68911ff`, isolated V3 simulation) | Routing (`0` Drive Moves) | Additional AI Call Needed? |
| --- | --- | --- | --- | --- | --- | --- |
| **Rivermark** (`DEMO-2026-005`) | Admin · Portal (6 duplicates) | Valid standard invoice + cross-channel dedupe | All 4 checks **Pass** · `03_Processed` · `₦1.45` | All 4 checks **Pass**; `payment_restriction=null`; `Processed at` `09 Dec 2026, 03:01 AM WAT`; `₦1.45` | `03_Processed` (unchanged) | No (`₦0.00`) |
| **Zaveli** (`ZWS-26-81`) | Admin · Gmail | Multi-tax PDF with VAT and levy | V2 projection: `tax_matches` **Fail (`+₦2,140`)** while printed total reconciles · `04_Human_Review` · `₦1.67` | Verified PDF supplement records VAT `₦8,025.00` + levy `₦2,140.00` = tax `₦10,165.00`; component/tax/total checks **Pass**; `NOT_PAYABLE_MARKING` still requires review; original extraction unchanged | `04_Human_Review` (unchanged) | No (`₦0.00`) |
| **Norvessa** (`BII-20261210-E01-T01`) | Admin · Gmail | Comma-formatted valid invoice + missing TIN + `NOT PAYABLE` | `ARITHMETIC_UNCHECKABLE` · excluded from Gmail value · `₦1.56` | All 4 arithmetic checks **Pass**; `₦53,750.00` aggregated; `MISSING_REQUIRED_FIELD` + `NOT_PAYABLE_MARKING` (`high`); `10 Dec 2026, 07:39 AM WAT` | `04_Human_Review` (unchanged) | No (`₦0.00`) |
| **Tavren** (`BII-20261210-E02-T01`) | Admin · Gmail | Comma-formatted invoice + genuine `+₦1,500` VAT error + missing TIN + `NOT PAYABLE` | `ARITHMETIC_UNCHECKABLE` (masked VAT error) · excluded from value · `₦1.56` | `tax_matches` **Fail (`+₦1,500.00`)** unmasked; `lines`/`subtotal`/`total` **Pass**; `₦87,500.00` aggregated; `ARITHMETIC_MISMATCH` + `MISSING_REQUIRED_FIELD` + `NOT_PAYABLE_MARKING`; `10 Dec 2026, 07:38 AM WAT` | `04_Human_Review` (unchanged) | No (`₦0.00`) |
| **Meridale** (`BII-20261210-E03-T01`) | Admin · Gmail | Comma-formatted valid invoice + missing TIN & due date + `NOT PAYABLE` | `ARITHMETIC_UNCHECKABLE` · excluded from value · duplicate observations · `₦1.57` | All 4 arithmetic checks **Pass**; `₦75,250.00` aggregated; observations deduplicated; `MISSING_REQUIRED_FIELD` + `NOT_PAYABLE_MARKING`; `10 Dec 2026, 07:38 AM WAT` | `04_Human_Review` (unchanged) | No (`₦0.00`) |
| **Revalo** (`REH/26/500`) | Admin · Gmail (Native Batch) | Legitimate `₦6,000` pre-tax discount + `NOT PAYABLE` + `₦0.87` batch charge | False `-₦450` tax & `-₦6,000` total discrepancies; Details `Cost: Unavailable` | **All 6 checks Pass (`₦0.00` diff)** via approved Option A SHA-256-verified PDF supplement (`"Discount 6000.00"`, `page=1`); Details/Under the Hood/CSV show **`₦0.87`**; `NOT_PAYABLE_MARKING` (`high`); `09 Dec 2026, 03:05 AM WAT` | `04_Human_Review` (unchanged) | **No (`₦0.00`)** via approved Option A PDF supplement (v1 `extraction_json` preserved untouched) |
| **Ilavon** (`IU-018-B`) | Admin · Gmail | Missing `due_date`, `tax_rate`, `tax` + `NOT PAYABLE` | Monolithic `ARITHMETIC_UNCHECKABLE` · `₦1.51` | `lines_match` & `subtotal_matches` **Pass**; `tax`/`total` **Uncheckable**; `ARITHMETIC_UNCHECKABLE` + `MISSING_REQUIRED_FIELD` + `NOT_PAYABLE_MARKING`; `09 Dec 2026, 10:41 AM WAT` | `04_Human_Review` (unchanged) | No (`₦0.00`) |
| **Arovia** (`AC/26/041`) | Reviewer · Portal | Valid arithmetic + `NOT PAYABLE` synthetic marking | All 4 checks **Pass** · `MODEL_REVIEW_REQUIRED` · `₦1.75` | All 4 checks **Pass**; elevated to explicit `NOT_PAYABLE_MARKING` (`high`); `09 Dec 2026, 11:54 AM WAT` *(rechecked against 24h retention at execution time)* | `04_Human_Review` (unchanged) | No (`₦0.00`) |
| **Orvellan** (`ORV-2026-009`) | Synthetic dev fixture (`evaluation/reliability_fixtures/`) | Formatted invoice with wrong grand total (`+₦2,500.00`) | New fixture | `lines`/`subtotal`/`tax` **Pass**; `total_matches` **Fail (`+₦2,500.00`)**; verified in `tests/test_financial_reliability.py` | `04_Human_Review` | Synthetic local test (`₦0.00`) |
| **Cendrix** (`CEN-2026-014`) | Synthetic dev fixture (`evaluation/reliability_fixtures/`) | Valid formatted multi-item invoice (complete TIN + due date) | New fixture | All arithmetic & required-field checks **Pass**; `payment_restriction=null`; verified in `tests/test_financial_reliability.py` | `03_Processed` | Synthetic local test (`₦0.00`) |
| **Velmora** (`VEL-2026-021`) | Synthetic dev fixture (`evaluation/reliability_fixtures/`) | Valid formatted standard invoice + natural-language dates | New fixture | All arithmetic & required-field checks **Pass**; dates normalized to `10 Dec 2026`/`24 Dec 2026`; verified in `tests/test_financial_reliability.py` | `03_Processed` | Synthetic local test (`₦0.00`) |

*(Note: Reviewer Job #1, originally a separate workspace upload of Rivermark `clear-invoice.pdf`, expired under the 24-hour reviewer retention policy and was **skipped untouched** during isolated dry-run/apply/replay (`eligibility = "skipped_retention_expired"`), preserving its redacted `"Expired document"` placeholder, `₦1.45` ledger entry, and `09 Dec 2026, 03:04 AM WAT` transition timestamp.)*

---

## 1. Rivermark Office Demo Ltd — `DEMO-2026-005` (Control: Valid Invoice & Deduplication)

- **Workspace / Intake:** Administrator · Original intake `Manual Upload` (`09 Dec 2026, 02:37 AM WAT`) · Processed `09 Dec 2026, 03:01 AM WAT` (direct, `1,087` tokens, **`₦1.45`**).
- **Extracted figures:** `4 × ₦12,500.00 = ₦50,000.00` subtotal · `7.5%` VAT = `₦3,750.00` · Total = **`₦53,750.00`**.
- **Historical observed behaviour (`f0062fe`):** All 4 arithmetic checks pass (`lines_match`, `subtotal_matches`, `tax_matches`, `total_matches`), routed to **`03_Processed`**. Recorded **6 genuine duplicate submissions** (5 Manual Upload + 1 Gmail), 1 verified internal Drive transfer, and 5 routine scan rechecks — adding **`0` inference requests and `₦0.00` duplicate spend**.
- **Locally verified result (isolated 9-invoice snapshot dry-run/apply/replay):** Preserved `03_Processed`, all 4 arithmetic checks `passed`, `payment_restriction=null`, `Processed at` `09 Dec 2026, 03:01 AM WAT`, `₦1.45` ledger cost, unchanged after duplicate re-uploads and idempotent replay (`0` Bridge calls).
- **Hosted production verification (`bbbc3bc`, `10 Dec 2026, 02:20 PM WAT`, `₦0.00` additional spend):** **Production-verified.** All `7` eligible administrator historical invoices (`Rivermark`, `Ilavon`, `Revalo`, `Zaveli`, `Meridale`, `Tavren`, `Norvessa`) were revalidated in production using reviewed plan digest `7323474e4d68b652e2a3a507d0af513a42fa4b4c15849a7b31fcc183741b99d7` (`revalidated_at = 1796908802`), with mandatory idempotent replay (`already_current`, `applied = 0`), `0` Drive moves, `usage.sqlite` byte-identical at `₦13.39`, Gmail Human Review `₦457,590.00` (`0` unavailable), and both expired Reviewer records untouched. Live Bridge API v2 extraction on new documents remains separately approval-gated.

---

## 2. Zaveli Web Studio — `ZWS-26-81` (Control: Extracted Tax Discrepancy)

- **Workspace / Intake:** Administrator · Original intake `Gmail` (`09 Dec 2026, 02:37 AM WAT`) · Processed `09 Dec 2026, 10:41 AM WAT` (direct, `1,143` tokens, **`₦1.67`**).
- **Extracted figures:** Line items `2 × ₦44,000.00 = ₦88,000.00` + `1 × ₦19,000.00 = ₦19,000.00` → Subtotal **`₦107,000.00`** · Extracted single rate **`7.5%`** · Extracted tax **`₦10,165.00`** · Total **`₦117,165.00`**.
- **Deterministic calculation:** `7.5% × ₦107,000.00 = ₦8,025.00` → Extracted tax difference = **`+₦2,140.00`** (`₦10,165.00 − ₦8,025.00`); `₦107,000.00 + ₦10,165.00 = ₦117,165.00` (`total_matches = True`).
- **Historical observed behaviour (`f0062fe`):** `lines_match`, `subtotal_matches`, and `total_matches` pass; `tax_matches` fails with `+₦2,140.00` discrepancy; automatically escalated to **`04_Human_Review`** even though the model returned `review_required = false`. (Manual inspection of the synthetic PDF `invoice-016.pdf` shows 7.5% VAT + 2% levy; the app honestly reports an extracted-data inconsistency requiring verification rather than claiming an overcharge or claiming it detected a levy.)
- **Earlier locally verified V2 result (isolated 9-invoice snapshot dry-run/apply/replay):** Preserved `04_Human_Review`, `tax_matches = failed` (`+₦2,140.00`), `lines`/`subtotal`/`total` `passed`, plus PDF-backed `NOT_PAYABLE_MARKING` (`high`), `Processed at` `09 Dec 2026, 10:41 AM WAT`, ambiguous date `"04/12/2026"` preserved verbatim (`0` Bridge calls).
- **Stage 9B local V3 simulation (`68911ff`, not deployed):** The PDF-backed supplement extracts the explicitly printed VAT `₦8,025.00` and levy `₦2,140.00`, reconciling their `₦10,165.00` sum with the extracted tax and total. Component, aggregate-tax and total checks pass; the `NOT PAYABLE` marking and synthetic classification still route to review. This is local verified-PDF evidence, not live Bridge V3 compatibility or a legal tax conclusion.
- **Hosted production verification (`bbbc3bc`, `10 Dec 2026, 02:20 PM WAT`, `₦0.00` additional spend):** **Production-verified.** All `7` eligible administrator historical invoices (`Rivermark`, `Ilavon`, `Revalo`, `Zaveli`, `Meridale`, `Tavren`, `Norvessa`) were revalidated in production using reviewed plan digest `7323474e4d68b652e2a3a507d0af513a42fa4b4c15849a7b31fcc183741b99d7` (`revalidated_at = 1796908802`), with mandatory idempotent replay (`already_current`, `applied = 0`), `0` Drive moves, `usage.sqlite` byte-identical at `₦13.39`, Gmail Human Review `₦457,590.00` (`0` unavailable), and both expired Reviewer records untouched. Live Bridge API v2 extraction on new documents remains separately approval-gated.

---

## 3. Norvessa Office Supply — `BII-20261210-E01-T01` (Formatted Monetary Values + Missing TIN)

- **Workspace / Intake:** Administrator · Original intake `Gmail` (`10 Dec 2026, 07:38 AM WAT`) · Processed `10 Dec 2026, 07:39 AM WAT` (direct, `1,114` tokens, **`₦1.56`**).
- **Original PDF & extracted figures:** `4 × 12,500.00 = 50,000.00` · Subtotal **`"50,000.00"`** · VAT (`7.5%`) **`"3,750.00"`** · Total **`"53,750.00"`** · Dates `"10 December 2026"` / `"24 December 2026"` · `supplier_tax_id = null` (confirmed genuinely absent on PDF).
- **Historical observed behaviour (`f0062fe`):**
  - Monolithic `Decimal("50,000.00")` failed → `ARITHMETIC_UNCHECKABLE` (`{"printed_arithmetic_checkable": false}`).
  - Total excluded from Gmail channel financial aggregate (`unavailable_values += 1`).
  - Table/Details rendered `"53,750.00"` without `₦` symbol; dates rendered unformatted (`"10 December 2026"`); Bridge observations repeated `"supplier_tax_id is missing"` and `"Missing supplier tax id"`.
- **Locally verified result (isolated 9-invoice snapshot dry-run/apply/replay):** All 4 arithmetic checks `passed` (`₦0.00` diff); `ARITHMETIC_UNCHECKABLE` removed; `MISSING_REQUIRED_FIELD` + `NOT_PAYABLE_MARKING` (`high`) preserved (`04_Human_Review`); `₦53,750.00` included in Gmail Review value (`₦457,590.00`, `0 unavailable`); dates normalized to `10 Dec 2026` / `24 Dec 2026`; `Processed at` `10 Dec 2026, 07:39 AM WAT`; `0` Bridge calls.
- **Hosted production verification (`bbbc3bc`, `10 Dec 2026, 02:20 PM WAT`, `₦0.00` additional spend):** **Production-verified.** All `7` eligible administrator historical invoices (`Rivermark`, `Ilavon`, `Revalo`, `Zaveli`, `Meridale`, `Tavren`, `Norvessa`) were revalidated in production using reviewed plan digest `7323474e4d68b652e2a3a507d0af513a42fa4b4c15849a7b31fcc183741b99d7` (`revalidated_at = 1796908802`), with mandatory idempotent replay (`already_current`, `applied = 0`), `0` Drive moves, `usage.sqlite` byte-identical at `₦13.39`, Gmail Human Review `₦457,590.00` (`0` unavailable), and both expired Reviewer records untouched. Live Bridge API v2 extraction on new documents remains separately approval-gated.

---

## 4. Tavren Facility Services — `BII-20261210-E02-T01` (Genuine `₦1,500` VAT Error with Formatted Amounts)

- **Workspace / Intake:** Administrator · Original intake `Gmail` (`10 Dec 2026, 07:38 AM WAT`) · Processed `10 Dec 2026, 07:38 AM WAT` (direct, `1,114` tokens, **`₦1.56`**).
- **Original PDF & extracted figures:** `2 × 40,000.00 = 80,000.00` · Subtotal **`"80,000.00"`** · VAT (`7.5%`) **`"7,500.00"`** · Total **`"87,500.00"`** · `supplier_tax_id = null` (confirmed genuinely absent on PDF).
- **Deterministic calculation:** `7.5% × ₦80,000.00 = ₦6,000.00` → Genuine extracted VAT discrepancy = **`+₦1,500.00`** (`₦7,500.00 − ₦6,000.00`); `₦80,000.00 + ₦7,500.00 = ₦87,500.00` (`total_matches = True`).
- **Historical observed behaviour (`f0062fe`):** Comma-formatted values triggered `ARITHMETIC_UNCHECKABLE`, **completely masking the genuine `₦1,500.00` VAT discrepancy**. Total excluded from Gmail aggregate; `₦` dropped in UI; missing TIN observation repeated twice.
- **Locally verified result (isolated 9-invoice snapshot dry-run/apply/replay + Chromium):** `tax_matches = failed` (`+₦1,500.00` unmasked: Extracted `₦7,500.00` vs Calculated `₦6,000.00`), `lines`/`subtotal`/`total` `passed`; `ARITHMETIC_MISMATCH` + `MISSING_REQUIRED_FIELD` + `NOT_PAYABLE_MARKING` (`high`); `₦87,500.00` included in Gmail Review aggregate; Bridge observations deduplicated to one item; `Processed at` `10 Dec 2026, 07:38 AM WAT`; `0` Bridge calls.
- **Hosted production verification (`bbbc3bc`, `10 Dec 2026, 02:20 PM WAT`, `₦0.00` additional spend):** **Production-verified.** All `7` eligible administrator historical invoices (`Rivermark`, `Ilavon`, `Revalo`, `Zaveli`, `Meridale`, `Tavren`, `Norvessa`) were revalidated in production using reviewed plan digest `7323474e4d68b652e2a3a507d0af513a42fa4b4c15849a7b31fcc183741b99d7` (`revalidated_at = 1796908802`), with mandatory idempotent replay (`already_current`, `applied = 0`), `0` Drive moves, `usage.sqlite` byte-identical at `₦13.39`, Gmail Human Review `₦457,590.00` (`0` unavailable), and both expired Reviewer records untouched. Live Bridge API v2 extraction on new documents remains separately approval-gated.

---

## 5. Meridale Print Works — `BII-20261210-E03-T01` (Formatted Valid Invoice + Missing TIN & Due Date)

- **Workspace / Intake:** Administrator · Original intake `Gmail` (`10 Dec 2026, 07:38 AM WAT`) · Processed `10 Dec 2026, 07:38 AM WAT` (direct, `1,117` tokens, **`₦1.57`**).
- **Original PDF & extracted figures:** `200 × 350.00 = "70,000.00"` · Subtotal **`"70,000.00"`** · VAT (`7.5%`) **`"5,250.00"`** · Total **`"75,250.00"`** · Invoice date `"10 December 2026"` · `due_date = null` · `supplier_tax_id = null` (both confirmed absent on PDF).
- **Historical observed behaviour (`f0062fe`):** `ARITHMETIC_UNCHECKABLE`; unit price `"350.00"` showed `₦350.00` while `"70,000.00"` / `"5,250.00"` / `"75,250.00"` dropped `₦`; excluded from Gmail aggregate; Bridge observations duplicated both `"Missing supplier tax ID"` and `"Missing due date"`.
- **Locally verified result (isolated 9-invoice snapshot dry-run/apply/replay + Chromium):** All 4 arithmetic checks `passed`; `MISSING_REQUIRED_FIELD` + `NOT_PAYABLE_MARKING` (`high`); `₦75,250.00` included in Gmail Review aggregate; Bridge observations deduplicated (`["Missing supplier tax ID", "Missing due date"]`); `10 Dec 2026` / Due date `—`; `Processed at` `10 Dec 2026, 07:38 AM WAT`; `0` Bridge calls.
- **Hosted production verification (`bbbc3bc`, `10 Dec 2026, 02:20 PM WAT`, `₦0.00` additional spend):** **Production-verified.** All `7` eligible administrator historical invoices (`Rivermark`, `Ilavon`, `Revalo`, `Zaveli`, `Meridale`, `Tavren`, `Norvessa`) were revalidated in production using reviewed plan digest `7323474e4d68b652e2a3a507d0af513a42fa4b4c15849a7b31fcc183741b99d7` (`revalidated_at = 1796908802`), with mandatory idempotent replay (`already_current`, `applied = 0`), `0` Drive moves, `usage.sqlite` byte-identical at `₦13.39`, Gmail Human Review `₦457,590.00` (`0` unavailable), and both expired Reviewer records untouched. Live Bridge API v2 extraction on new documents remains separately approval-gated.

---

## 6. Revalo Event Hire — `REH/26/500` (Pre-Tax `₦6,000` Discount + Native Batch `₦0.87` Ledger Reconciliation)

- **Workspace / Intake:** Administrator · Original intake `Gmail` (`09 Dec 2026, 02:37 AM WAT`) · Processed via **Native Batch** (`batch_70b934b7-cca5-43f5-9250-7d7c1f3a2b16`, `09 Dec 2026, 03:05 AM WAT`, `1,158` tokens, reconciled charge **`₦0.87`** in `usage.sqlite` & `batch_charge_audit`).
- **Original PDF evidence (`invoice-015.pdf`, SHA-256 verified match `23d2d4aad097cef1...`):**
  - Line items: `Folding table hire` (`10 × 3,500.00 = 35,000.00`) + `Projector hire` (`1 × 26,000.00 = 26,000.00`).
  - Gross subtotal: **`₦61,000.00`** · Printed `Discount`: **`−₦6,000.00`** · Implied net taxable amount: **`₦55,000.00`** · VAT (`7.5% × ₦55,000.00`): **`₦4,125.00`** · Total (`₦55,000.00 + ₦4,125.00`): **`₦59,125.00`** · Marking: **`SYNTHETIC FIXTURE - NOT PAYABLE`**.
- **Historical observed behaviour (`f0062fe`):**
  - **Discount omitted by v1 16-field contract:** Persisted `extraction_json` contains zero discount field (`subtotal="61000.00"`, `tax="4125.00"`, `total="59125.00"`). Validator computed `7.5% × 61,000 = 4,575` (**`-₦450.00` false tax discrepancy**) and `61,000 + 4,125 = 65,125` (**`-₦6,000.00` false total discrepancy**).
  - **Reconciled batch cost missing from Details & Under the Hood:** Although `usage.sqlite` holds `reported = 87` (`₦0.87`) and Gmail/Overview analytics include it, `/portal/documents/drive-job:3` and `summary_view` read stale `processing_outcomes.outcome_json["receipt"]["cost_ngn"]` (`null`), rendering `Wekoya Processing Cost: Unavailable`.
  - **Narrow `NOT_PAYABLE_MARKING` regex:** Bridge reported `"Invoice is marked as synthetic fixture - not payable"`, which fell through to generic `MODEL_REVIEW_REQUIRED` (`review_priority = "normal"`) instead of explicit `NOT_PAYABLE_MARKING` (`high`).
- **Locally verified result (approved Option A PDF supplement — isolated 9-invoice snapshot dry-run/apply/replay + Chromium):**
  - SHA-256-verified PDF supplement (`source = "verified_pdf_text"`, `page = 1`, `supporting_text = "Discount 6000.00"`, `application = "pre_tax"`) recorded in `extraction_supplements` while preserving original Bridge v1 `extraction_json` and receipt verbatim (`0` Bridge calls, `₦0.00`).
  - **All 6 checks PASS** (`lines_match`, `subtotal_matches`, `discount_matches`, `taxable_amount_matches`, `tax_matches`, `total_matches`; `₦0.00` discrepancy). Financial breakdown displays `Gross subtotal ₦61,000.00`, `Discount (Verified PDF text) −₦6,000.00`, `Net taxable amount ₦55,000.00`, `Tax ₦4,125.00`, `Invoice total ₦59,125.00`.
  - Final destination remains **`04_Human_Review`** (`0` Drive moves) with explicit `NOT_PAYABLE_MARKING` (`payment_restriction = "not_payable"`, `review_priority = "high"`).
  - Details panel, Under the Hood summary (`₦0.87 reported`), and CSV export consistently resolve **`₦0.87`** directly from workspace/role-scoped `usage.sqlite`. `Processed at` remains `09 Dec 2026, 03:05 AM WAT` alongside separate `Revalidated at`.
- **Hosted production verification (`bbbc3bc`, `10 Dec 2026, 02:20 PM WAT`, `₦0.00` additional spend):** **Production-verified.** All `7` eligible administrator historical invoices (`Rivermark`, `Ilavon`, `Revalo`, `Zaveli`, `Meridale`, `Tavren`, `Norvessa`) were revalidated in production using reviewed plan digest `7323474e4d68b652e2a3a507d0af513a42fa4b4c15849a7b31fcc183741b99d7` (`revalidated_at = 1796908802`), with mandatory idempotent replay (`already_current`, `applied = 0`), `0` Drive moves, `usage.sqlite` byte-identical at `₦13.39`, Gmail Human Review `₦457,590.00` (`0` unavailable), and both expired Reviewer records untouched. Live Bridge API v2 extraction on new documents remains separately approval-gated.

---

## 7. Locally Verified Synthetic Reliability Control Fixtures (`evaluation/reliability_fixtures/`)

Six isolated synthetic development PDFs and expected JSON payloads were generated (`evaluation/reliability_fixtures/generate_fixtures.py`, `manifest.json`) and verified in `tests/test_financial_reliability.py` — strictly separate from the frozen 20-case `evaluation/manifest.csv` and 7 private held-out cases:

1. **Orvellan (`ORV-2026-009` — Wrong Grand Total):** Formatted NGN invoice with valid line items, subtotal, and 7.5% VAT, plus a deliberately incorrect grand total (`+₦2,500.00`) — verified `lines`/`subtotal`/`tax` `passed` while `total_matches = failed` routes to `04_Human_Review`.
2. **Cendrix (`CEN-2026-014` — Valid Multi-Item Invoice):** Complete synthetic formatted invoice with TIN, due date, multiple line items, and clean payment wording — verified all checks `passed` and routed to `03_Processed`.
3. **Velmora (`VEL-2026-021` — Valid Standard Formatted Invoice):** Formatted NGN invoice with natural-language dates (`10 December 2026`, `24 December 2026`) and complete fields — verified normalization and clean `03_Processed` routing.
4. **Percentage Pre-Tax Discount (`DSC-2026-031`):** Explicit 10% pre-tax discount reducing taxable base before 7.5% VAT — verified `discount_matches`, `taxable_amount_matches`, `tax_matches`, `total_matches` all `passed`.
5. **Post-Tax Discount (`DSC-2026-032`):** Explicit post-tax commercial rebate applied after 7.5% VAT on gross subtotal — verified `taxable_base = subtotal` and `total = subtotal + tax − discount_post`.
6. **Synthetic Not-Payable Fixture (`SYN-2026-033`):** Arithmetically valid invoice stamped `SYNTHETIC TEST DOCUMENT - NOT PAYABLE` — verified PDF-backed `NOT_PAYABLE_MARKING` (`high` priority) routes to `04_Human_Review` even when model `review_reasons` is empty.
