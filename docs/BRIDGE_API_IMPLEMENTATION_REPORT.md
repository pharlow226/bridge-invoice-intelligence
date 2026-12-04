# Bridge API implementation report

Stage 3 preparation uses a synchronous HTTPX client for Bridge's OpenAI-compatible Chat Completions endpoint. The adapter sends original PDF bytes in a file part and original JPEG bytes in an image URL part. It requests JSON mode and returns the parsed object without normalizing printed values. It rejects malformed and incomplete completions. JSON mode and local fixture comparisons leave the saved Bridge task schema unverified. [Bridge multimodal chat](https://bridge.wekoya.tech/docs/images), [Bridge errors](https://bridge.wekoya.tech/docs/errors)

The adapter sets connect, read, write, and pool timeouts of 10, 90, 30, and 5 seconds. The smoke client disables transport retries and redirects. Authentication, access, insufficient balance, rate limits, transport errors, timeouts, and invalid responses produce fixed messages. Bridge may perform its documented provider fallback within the submitted request. [Bridge quickstart](https://bridge.wekoya.tech/docs)

Receipts capture latency, returned model, available correlation ID and token counts, and an NGN cost if it can be read from the reply. The parser checks for a Bridge cost object and a cost header without assuming either will appear in PDF chat. Missing cost stays null. Verify available billing fields against the console ledger after the approved call. Credentials, request bodies and base64 attachments stay out of console output.

## Manual one-call smoke test

After checking the [saved contract and current pricing](BRIDGE_CONTRACT_VERIFICATION.md) and obtaining explicit approval, run from the repository root:

```powershell
python -m app.bridge_smoke --categories-file credentials/bridge-categories.json --approve-live
```

The CLI verifies invoice-001's SHA-256 and uses the original PDF. It creates one exclusive receipt at `data/bridge-smoke-invoice-001.json` and refuses another call while the receipt exists. Inspect a failed or incomplete receipt and the Bridge ledger before considering any separately approved retry. A local timeout leaves the remote outcome unknown. See the [credential setup guide](CREDENTIAL_SETUP_GUIDE.md) for the category file and environment settings.

The receipt compares extraction fields other than category with the provisional fixture. It checks category membership only. Category correctness needs the confirmed label for this invoice. It also records unexpected fields. Financial validation is a later stage. Discounts, multiple taxes, and rounding adjustments lack dedicated extraction fields and require review under the current project specification.

## Evidence

- `python -m pytest -q` with the existing local evaluation dependency path first reported 50 passed and one failed because the test entered an already-open HTTPX client. The test now patches only the transport factory. The rerun reported **51 passed in 2.12s**.
- `python -m app.bridge_smoke --help` displayed the required category file and approval flag without loading a key or calling Bridge.
- All Bridge requests in tests used HTTPX's mock transport. Live inference, the saved AI Task schema, category enum, PDF/JPEG workload support, live billing fields, and current account pricing remain pending.
