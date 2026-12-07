# Bridge contract verification

4 December 2026. Public documentation and local records were reviewed. The saved task is account-specific. The local source records its display name and past console observations, with no usable task/workload identifier or current configuration export found.

## Evidence and open checks

| Contract | Classification | Finding |
| --- | --- | --- |
| Historical AI Task | VERIFIED FROM OBSERVED PLATFORM BEHAVIOUR | The project’s prior console record says `Supplier Invoice Extraction and Classification` was created. Pasting JSON Schema into the example builder produced `properties.*` fields. The prior wrapped pilot appeared as `invoice-001` with an attachment and expected answer. This is historical evidence from the supplied record. |
| Saved task ID and settings | REQUIRES MANUAL CONFIRMATION | Obtain the opaque task or workload ID, workspace, saved mode, saved instructions, baseline config and model, and enabled grading options. The historical display name serves only as a locator. |
| Input variable names | REQUIRES MANUAL CONFIRMATION | Public chat and workload cases use `messages`. The saved task’s variable keys, types, required flags and bindings are unknown. |
| Direct document input | VERIFIED FROM DOCUMENTATION | Chat Completions uses a user message with typed content parts. PDF uses a `file` part with `file.file_data` containing an inline `data:application/pdf;base64,` URL. The example includes `file.filename`. JPEG input uses an `image_url` part with an inline JPEG data URL. The multimodal chat docs state a 20 MB total inline file limit. [Bridge multimodal chat](https://bridge.wekoya.tech/docs/images) |
| Candidate model identifiers | VERIFIED FROM DOCUMENTATION | `gemini-3.5-flash-lite` is the PDF chat and batch example. `auto` is a router. The model catalog is discoverable through `GET /v1/models`. Check entitlement and requested capabilities for the actual key before execution. [Bridge multimodal chat](https://bridge.wekoya.tech/docs/images), [Bridge batches](https://bridge.wekoya.tech/docs/batches), [Bridge developer guidance](https://bridge.wekoya.tech/docs/cline) |
| JSON mode and workload schema | VERIFIED FROM DOCUMENTATION | Chat supports `response_format.type=json_object`; the instructions should also request JSON. Workload docs show an output schema, object arrays and grading fields using paths such as `items[*].sku`. The example uses set matching, which cannot establish order-sensitive scoring. [Bridge developer guidance](https://bridge.wekoya.tech/docs/cline), [Bridge workloads](https://bridge.wekoya.tech/docs/workloads) |
| Saved schema, required and nullable fields, nested items, categories | REQUIRES MANUAL CONFIRMATION | Obtain the saved contract or export. The local fixtures use the exact project-spec field names and string-or-null printed values, ordered line items and proposed `{field, reason}` ambiguity entries. `category: null` is a local marker pending the approved enum. Local expense labels are in metadata. |
| Null and array grading | REQUIRES LIVE API TEST | Check absent versus null versus zero, array cardinality, order, element paths and whether associated fields are graded on the same item. A schema example does not establish grading semantics. |
| Workload case JSONL and expected answers | VERIFIED FROM DOCUMENTATION | `POST /v1/workloads/{id}/cases` accepts `application/x-ndjson`, one record per line. Examples use `id`, `messages`, an optional object-valued `expected`, and show `slice`. [Bridge workloads](https://bridge.wekoya.tech/docs/workloads) |
| Console import | VERIFIED FROM OBSERVED PLATFORM BEHAVIOUR | The supplied console record reports a wrapped `{"cases":[...]}` JSON pilot and an unsuccessful mobile JSONL picker attempt. Upload acceptance leaves actual PDF inference unverified. |
| Multimodal workload import and evaluation | REQUIRES LIVE API TEST | Verify the API case importer preserves PDF and JPEG content parts, and that the task runner sends them to a compatible model and scores the full expected object. Practice export is gated by this and the saved contract. Verify an independent final evaluation mechanism before any held-out upload. |
| Live Names | VERIFIED FROM DOCUMENTATION | Workloads can deploy a config under a stable name and Chat Completions addresses it as `cfg:<name>`. Admin rights are needed to change what it serves. [Bridge workloads](https://bridge.wekoya.tech/docs/workloads) |
| Invoice Live Name | REQUIRES MANUAL CONFIRMATION | Confirm whether any name exists, its exact spelling and active config/fallback. The locally proposed name has no deployment evidence. |
| Batch API | VERIFIED FROM DOCUMENTATION | The public Gemini batch example uses a top-level model and request entries with unique `custom_id` and a `body`. Results are per-request JSON lines with a response or error. The docs specify up to 2,000 requests, 20 MB including files, and half-price processing. These are documented service terms. [Bridge batches](https://bridge.wekoya.tech/docs/batches) |
| PDF batch and Live Name compatibility | REQUIRES LIVE API TEST | Verify explicit-model PDF batch, partial failures and usage first. Exact `cfg:` compatibility with PDF batches remains open. |
| Usage and pricing | VERIFIED FROM DOCUMENTATION | Bridge documents NGN pricing, model rates, reply cost visibility, prompt/cache token usage, and batch token usage examples. [Bridge developer guidance](https://bridge.wekoya.tech/docs/cline), [Google model pricing](https://bridge.wekoya.tech/models/google), [Bridge batches](https://bridge.wekoya.tech/docs/batches) |
| Exact billing fields and spend | REQUIRES LIVE API TEST | Capture the redacted synchronous PDF response metadata and usage, confirm billed NGN in the console, and verify which cost fields or headers are present. Repeat separately for batches. Record unavailable values as null. |

## Console evidence needed

Use the [console checklist](BRIDGE_CONSOLE_VERIFICATION_CHECKLIST.md) to collect a redacted export or screenshots from the saved AI Task:

1. Task overview with display name, task/workload ID from the URL or export, output mode, and saved baseline config ID and model.
2. Instructions and Inputs showing the saved prompt, exact variable names, types, required settings and attachment bindings.
3. Output contract editor or export showing all required keys, nullable types, line-item schema, category enum, and grading paths and match modes. Capture the actual saved state after leaving and reopening the editor if possible.
4. Evaluation dataset view showing the imported pilot ID, how its attachment is bound, expected-answer structure and current rubric. Include any documented independent evaluation mode available in the task.
5. Live Names view showing the name and active and fallback configs if deployed, or the empty state.

Redact keys, account details, balances, real documents and raw attachment data. The public PDF chat contract is sufficient to plan an explicit-model smoke call independently of the saved AI Task. Task-equivalent classification and import still depend on console evidence.


## 7 December 2026 workload recheck

Authenticated GET requests located the existing task and verified the saved 16-field schema, baseline model and single pilot case. The [preflight report](BRIDGE_WORKLOAD_PREFLIGHT.md) records current evidence and replaces the older material above where the findings differ.
