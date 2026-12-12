# Stage 5A schema alignment

6 December 2026. The schema below was saved and verified in the Bridge task. The evaluation answers were left unchanged.

**Stage 9B classification clarification (12 December 2026):** This correction does not change the frozen 16-field schema or rewrite stored V1/V2 extraction bytes. Any `document_classification_evidence` returned in a versioned extraction remains a Bridge observation. The application confirms `SYNTHETIC`/`SAMPLE` only from independently extracted original PDF text or a provenance- and canonical-SHA-256-bound verified supplement. An unverified claim remains `UNKNOWN` and routes to Human Review. Corrective local regression passes 308 tests; the corrected candidate's OCI and hosted release gates remain pending.

## Previous Bridge shape compared with the saved contract

All keys below are required in both contracts. The proposed schema also rejects extra properties at each object level.

| Field | Previous Bridge | Current Python and Bridge |
| --- | --- | --- |
| `supplier_name` | String | Printed string or null |
| `supplier_tax_id` | String | Printed string or null |
| `invoice_number` | String | Printed string or null |
| `invoice_date` | String | Printed string or null |
| `due_date` | String | Printed string or null |
| `currency` | String | Printed string or null |
| `line_items` | Array of objects with required string fields | Ordered array. Every item requires `description`, `quantity`, `unit_price` and `amount`. Each value is a printed string or null. |
| `subtotal` | String | Printed string or null |
| `tax_rate` | String | Printed string or null |
| `tax` | String | Printed string or null |
| `total` | String | Printed string or null |
| `category` | Any string | One of the 12 canonical labels |
| `missing_fields` | Array without item types | Array of field-path strings |
| `ambiguous_fields` | Array without item types | Array of objects with required string keys `field` and `reason` |
| `review_required` | Boolean | Boolean |
| `review_reasons` | Array without item types | Array of reason strings |

Use a printed string as it appears on the invoice, including `"0.00"`. Use null for an absent or wholly unreadable printed field. List absent field paths in `missing_fields` and flag unreadable or ambiguous values with their reasons. Preserve legible ambiguous text as printed. A blank string and numeric zero are invalid as replacements for missing printed strings. The smoke CLI preserves the raw extraction in its receipt and reports schema errors without changing it.

## Taxonomy

All 20 expected answers have `category: null` as a provisional ground-truth marker. Separate metadata supplies 20 descriptive expense labels. Those labels are examples, rather than a canonical enum. The proposed taxonomy groups the fixture concepts without relying on held-out identities or publishing their label mapping. No answer was rewritten.

| Label | Boundary |
| --- | --- |
| Materials and Stock | Trade materials, consumables and inventory inputs |
| Office Supplies | Stationery, paper and routine printing |
| IT and Software | IT equipment, licences and identifiable software purchases |
| Professional Services | Consulting, accounting and similar expert services |
| Utilities | Electricity, water and utility connectivity |
| Transport and Logistics | Delivery, freight and transportation services |
| Equipment and Machinery | Equipment purchase or hire unless a more specific label applies |
| Maintenance and Repairs | Servicing and repair, including vehicle maintenance |
| Rent and Facilities | Premises and identifiable facilities services |
| Marketing and Advertising | Advertising, promotion and related services |
| Other | The expense is identifiable and outside the listed categories |
| Unclassified | The document provides insufficient evidence to classify |

For example, the Stage 5 fixture's electrical supplies suggest **Materials and Stock**, while the existing expected-answer file still has a null category. Some descriptive labels, such as digital services, need line-item context to distinguish IT purchases, professional work and marketing. Utilities and Marketing and Advertising do not yet have clear standalone fixture coverage. Review proposed mappings and adjudicate ambiguous labels before changing or scoring evaluation answers. Held-out answers stay private.

## Dashboard changes to review

1. Run `python -m app.invoice_contract` to emit the exact schema. A copy is available locally at `data/bridge-stage5a-schema.json`.
2. In **AI tasks → Supplier Invoice Extraction and Classification → Overview → Say what a good answer is → Change it**, keep **JSON** selected. Bridge exposes an **Example answer** field and a separate optional **JSON Schema** field. Keep the existing example. Put the emitted schema into the JSON Schema field, not Example answer. Preserve the grading selections and the 95% pass mark.
3. After approving and saving the proposed configuration, reopen **Shape of the answer**. Check that all 16 fields, nested requirements, the category enum and the string/null unions survived. This inspection confirmed the editor exists. Acceptance and scoring of those keywords remain unverified. If nullable unions are rejected, propose a separate transport schema with empty strings only for designated printed fields and deterministic conversion to null on a copy. Preserve the raw response, leave printed zero unchanged, and test the fallback before use. If the enum is stripped, retain it in the instructions and enforce it through the Python validator. Neither fallback is silently enabled.
4. Under **Setups**, prepare a baseline named `Gemini 3.5 Flash Lite baseline` with model ID `gemini-3.5-flash-lite` and the same extraction instructions. Use the original PDF and JSON output. Bridge documents saving the setup separately from estimating or running optimisation. The specific console save behavior has not been exercised. Review the button and any cost prompt before saving. Leave automatic checks off. A 95% pass mark is a target. [Bridge workloads](https://bridge.wekoya.tech/docs/workloads)

The first approved call uses direct Chat Completions with the explicit model. It does not invoke the saved AI Task or verify native workload evaluation. See the [smoke plan](SMOKE_TEST_PLAN.md).

## Verification

Saved the schema in Bridge, reloaded the task, reopened **Shape of the answer**, and compared the complete saved JSON with the Python export. The schemas matched after accounting for JSON property order. The 16 required fields, nullable unions, category enum and four required line-item fields all persisted. The 95% pass mark remained configured.

Saved **Gemini 3.5 Flash Lite baseline** with model `gemini-3.5-flash-lite` and the extraction instructions. Similar-example learning remained off. Bridge showed one saved setup and zero results after saving. No inference or evaluation was initiated.

The local audit inspected all 20 expected-answer files and their descriptive metadata, and independently matched SHA-256 of the downloaded PDF. The catalog reports native PDF and vision support, a 1,048,576-token context, 16,384 maximum output tokens, and NGN rates of 471.90 input, 3,932.50 output, 47.19 cache read, and 471.90 cache write per million tokens. These are catalog rates. Actual inference cost is unknown.

`python -m pytest -q` returned **66 passed in 14.95s**. Tests confirmed schema export, missing versus printed zero, nullable nested fields, invalid category rejection, required keys, and the mocked one-request receipt. Live evaluation and classification accuracy remain unverified. Cases with null expected categories cannot be scored for classification accuracy until their labels are independently annotated and verified.
