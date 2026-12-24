# Invoice Financial Validator

A deterministic invoice validation tool for Claude, Codex, and other AI agents.

**Works with any AI extraction provider.** No external API keys required.

**$15 one-time purchase** | **Unlimited invoices** | **50-100 invoices/sec** | **100% local, 0 network calls**

---

## Quick Start

### For Agent Users

Extract an invoice and pass it to the validator:

```bash
python cli.py invoice.json
```

The validator returns JSON with the outcome and findings.

### For Skill Installation

Extract this ZIP and reference `SKILL.md` in your agent configuration.

---

## What It Does

The validator checks:
- ✓ Arithmetic (subtotals, taxes, totals)
- ✓ Line-item calculations
- ✓ Currency consistency
- ✓ Missing fields
- ✓ Duplicate documents
- ✓ Policy violations

**What it does NOT do:**
- ✗ Extract invoices (you provide extracted data)
- ✗ Authorize payments
- ✗ Claim regulatory compliance
- ✗ Make external API calls

---

## Batch Processing & Concurrency

**Process 100+ invoices at once:**
- Sequential: ~10 seconds for 100 invoices (12 invoices/sec)
- Parallel: ~2-3 seconds for 100 invoices (50-100 invoices/sec)
- Concurrent requests: 50+ tested and verified ✓

**Call the validator multiple times in parallel** (agent skill supports concurrent invocations):
```
Agent validates 100 invoices concurrently
→ 15+ parallel CLI calls complete safely
→ All results returned in <2-3 seconds
```

No rate limits. No request quotas. No concurrency restrictions.

---

## Pricing & Throughput

| Item | Value | Cost per Invoice |
|------|-------|---|
| **Purchase price** | $15 one-time | $0.015 (at 1,000 uses) |
| **Monthly limit** | Unlimited | $0 per additional |
| **Throughput** | 50-100/sec | Included |
| **Concurrency** | Unlimited | Included |

**Example economics:**
- 1,000 invoices/month = $15/month = $0.015 per invoice
- 10,000 invoices/month = $15/month = $0.0015 per invoice
- 100,000 invoices/month = $15/month = $0.00015 per invoice

👉 Buy once, validate forever. No per-invoice charges. No monthly subscriptions.

---

## Performance Metrics

| Scenario | Time | Throughput |
|----------|------|---|
| Single invoice | 85-100ms | 10-12 invoices/sec |
| 10 invoices (sequential) | ~850ms | ~12 invoices/sec |
| 100 invoices (parallel) | 2-3 seconds | 50-100 invoices/sec |
| 1,000 invoices (batch) | 10-20 seconds | 50-100 invoices/sec |

**Deterministic:** Same invoice always produces same result in same time.

---

## Schema

The validator expects 16-field invoice JSON:

```json
{
  "supplier_name": "...",
  "supplier_tax_id": "...",
  "invoice_number": "...",
  "invoice_date": "...",
  "due_date": "...",
  "currency": "NGN",
  "line_items": [...],
  "subtotal": "...",
  "tax_rate": "...",
  "tax": "...",
  "total": "...",
  "category": "...",
  "missing_fields": [...],
  "ambiguous_fields": [...],
  "review_required": false,
  "review_reasons": [...]
}
```

Full schema documentation in `SKILL.md`.

---

## Outcomes

- `03_Processed` → Passed all checks
- `04_Human_Review` → Findings or policy flags
- `05_Failed` → Critical failures

---

## Installation

```bash
unzip automatrik-invoice-validation-0.1.0.zip
cd skill
python cli.py invoice.json
```

---

## Privacy

- Runs locally on your computer
- No data sent to external servers
- No internet connection required
- No logging of invoice content

---

## Documentation

| Document | Purpose |
|----------|---------|
| **[SKILL.md](SKILL.md)** | Full API documentation, schema, examples |
| **[../docs/PRICING_AND_LIMITS.md](../docs/PRICING_AND_LIMITS.md)** | Pricing models, throughput, rate limits |
| **[../docs/MCP_SERVER_SPECIFICATION.md](../docs/MCP_SERVER_SPECIFICATION.md)** | MCP server spec (Release 2 planned) |

---

## License

Source-Available Evaluation License v1.0

For commercial use or distribution, see `SKILL.md`.

---

**Built by Faloye Samuel**  
https://faloyesamuel.com

