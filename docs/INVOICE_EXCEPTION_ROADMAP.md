# Invoice Exception Intelligence roadmap

The live Arovia Cable Supply pilot returned financially consistent amounts and flagged the printed NOT PAYABLE marking. Python checked the arithmetic independently, persisted the extraction and review decision, and routed the original PDF to Human Review. Replay verified the same PDF and extraction. [Live verification](STAGE_5C_VERIFICATION.md)

## Responsibilities and routing

Bridge extracts printed data and reports semantic exceptions. Python validates the schema and arithmetic, applies versioned business rules, records evidence, and determines the destination. Processed means extraction and configured validation passed. Human Review retains business exceptions for a person to resolve. Failed captures technical failures such as a definitive response schema failure. An uncertain submission enters reconciliation quarantine because Bridge may have accepted or billed it. Payment authorization and execution are outside project scope.

## Proposed reason codes

| Code | Evidence and proposed action | Current status |
| --- | --- | --- |
| `NOT_PAYABLE_MARKING` | Explicit printed restriction supported by source text. Route to Human Review. | Review behaviour live-verified through the existing model flag. Structured code proposed. |
| `DOCUMENT_RESTRICTION` | Printed draft, dispute, or other restriction. Route to Human Review. | Proposed. |
| `ARITHMETIC_MISMATCH` | Python recalculates printed line amounts, subtotal, tax, and total with Decimal. Route to Human Review. | Arithmetic live-verified; mismatch routing mock-verified. Structured code proposed. |
| `MISSING_REQUIRED_FIELD` | Backend policy cannot establish a required value from the extracted document. Route to Human Review. | Initial checks mock-verified. Policy expansion and code proposed. |
| `AMBIGUOUS_FIELD` | The extraction identifies an unclear value or conflicting evidence. Route to Human Review. | Initial handling implemented in the manual worker. Structured code proposed. |
| `DUPLICATE_CONTENT` | SHA-256 matches an existing job. Preserve the sighting and skip inference. | Identical-byte protection implemented. Structured code proposed. |
| `DUPLICATE_INVOICE_NUMBER` | Historical records contain the same normalized supplier and invoice number on different bytes. Retain both records and review possible corrections. | Planned. |
| `PROFORMA_DOCUMENT` / `CREDIT_NOTE` | Printed document type. Retain the document and route to Human Review. | Proposed. |
| `ALREADY_PAID` / `PARTIALLY_PAID` | Printed payment claim. Route to Human Review. Extract unpaid or unknown when supported by the source. | Proposed. Actual settlement requires accounting evidence. |
| `INVALID_AI_RESPONSE` | Definitively schema-invalid structured reply. Record the validation failure and route to Failed. | Initial schema-failure routing mock-verified. Structured code proposed. |
| `UNCERTAIN_API_SUBMISSION` | Timeout, lost response, or unresolved provider acceptance. Quarantine and reconcile before considering a retry. | Existing recovery safeguard. Structured code proposed. |

## Evidence requiring trusted records

The invoice supports extraction of stated status, restrictions, document type, amounts and identifiers. Python can check arithmetic on printed values and compare bytes with persisted hashes. The following proposed controls depend on independent records:

| Control | Required evidence |
| --- | --- |
| Two-way and three-way matching | Purchase orders, plus goods receipts for three-way matching |
| Approved vendor verification | Trusted vendor master and onboarding records |
| Bank account verification | Independently verified supplier banking records |
| Duplicate numbers and corrections | Historical invoice records and revision relationships |
| Actual payment status and reconciliation | Accounting ledger or authorized payment records |
| Nigerian tax compliance | Current applicable rules, transaction context, and authoritative verification sources |

Purchase order matching, vendor and bank verification, and Nigerian tax compliance checks remain future work. The backend must avoid uncalibrated model confidence as an automatic acceptance threshold.

## Release boundary and migration

Keep the current 16-field schema, saved Bridge task, original fixtures and labels, and verified receipt as the application-release baseline. Finish the manually triggered demo and local dashboard before expanding scope. A later schema version could add document type, stated payment status, payment restriction and source evidence. Python would own durable reason codes and final routing, with semantic observations preserved separately from the backend decision. Introduce versioned parsing and persistence, retain prior receipts and benchmark results, and evaluate the new contract with regression tests and separately approved fresh evaluation before activation.

1. **Invoice Intelligence** — current Drive pilot, native PDF extraction, Decimal validation, duplicate protection and exception routing.
2. **Autonomous Invoice Operations** — planned structured exceptions, Gmail intake, scheduling, batch inference, reporting and private Coolify worker.
3. **Accounts Payable Intelligence** — future procurement, vendor, accounting, reconciliation and compliance integrations.

Stage 6A now implements a version-1 backend decision over the unchanged Bridge contract. It derives only supported semantic observations, records normalized supplier/invoice-number duplicate candidates, and persists the decision separately from the raw reply. The earlier proposal table describes the release baseline. See the [interactive product plan](INTERACTIVE_PRODUCT_PLAN.md) for current implementation evidence and remaining stages.
