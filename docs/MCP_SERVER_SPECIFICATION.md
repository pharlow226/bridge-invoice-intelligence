# MCP Server Specification

**Automatrik Invoice Intelligence MCP Server**  
Release 2 (Planned - Based on Release 1 Core Engine)

---

## Overview

The Automatrik MCP server wraps the deterministic validation engine for use in development tools, IDEs, and custom integrations.

**Transport:** Stdio (local execution)  
**Cost Model:** One-time license ($39-$99) or per-request  
**Concurrency:** 50+ concurrent validations  
**Performance:** <100ms per invoice  
**Privacy:** 100% local execution (no network calls)

---

## Installation

### For Claude Desktop

```json
{
  "mcpServers": {
    "automatrik-invoice": {
      "command": "python",
      "args": ["-m", "automatrik.mcp"],
      "disabled": false
    }
  }
}
```

### For CLI/Standalone

```bash
pip install automatrik-invoice-intelligence
automatrik-mcp --serve
```

---

## Tools Available

### 1. `validate_invoice`

Validate a single invoice against the financial and policy rules.

**Input:**
```json
{
  "invoice": {
    "supplier_name": "...",
    "supplier_tax_id": "...",
    "invoice_number": "...",
    "invoice_date": "...",
    "due_date": "...",
    "currency": "NGN",
    "line_items": [...],
    "subtotal": "1000.00",
    "tax_rate": "7.5%",
    "tax": "75.00",
    "total": "1075.00",
    "category": "Materials and Stock",
    "missing_fields": [],
    "ambiguous_fields": [],
    "review_required": false,
    "review_reasons": []
  }
}
```

**Output:**
```json
{
  "outcome": "03_Processed",
  "folder": "03_Processed",
  "findings": [],
  "arithmetic": {
    "lines_match": true,
    "subtotal_matches": true,
    "tax_matches": true,
    "total_matches": true
  },
  "reasons": [],
  "version": 1,
  "contract_version": 1
}
```

**Outcomes:**
- `03_Processed` — Passed all checks
- `04_Human_Review` — Requires review (findings or policy flags)
- `05_Failed` — Critical failures

---

### 2. `validate_batch`

Validate multiple invoices in parallel or sequentially.

**Input:**
```json
{
  "invoices": [
    { "supplier_name": "...", ... },
    { "supplier_name": "...", ... }
  ],
  "mode": "parallel",
  "max_workers": 10,
  "timeout_seconds": 60
}
```

**Parameters:**
- `invoices` (array) — List of invoices (1-100)
- `mode` (string) — "sequential" or "parallel"
- `max_workers` (int) — Parallel workers (default: 5)
- `timeout_seconds` (int) — Batch timeout (default: 60)

**Output:**
```json
{
  "results": [
    {
      "invoice_number": "INV-001",
      "outcome": "03_Processed",
      "findings": [],
      "processing_time_ms": 85
    },
    {
      "invoice_number": "INV-002",
      "outcome": "04_Human_Review",
      "findings": ["MISSING_TAX_INFORMATION"],
      "processing_time_ms": 92
    }
  ],
  "batch_stats": {
    "total_invoices": 2,
    "passed": 1,
    "review": 1,
    "failed": 0,
    "total_time_ms": 2340,
    "avg_time_per_invoice_ms": 86.5
  }
}
```

---

### 3. `get_outcome_explanation`

Get human-readable explanation of an invoice outcome.

**Input:**
```json
{
  "outcome": "04_Human_Review",
  "findings": ["MISSING_TAX_INFORMATION", "AMBIGUOUS_FIELD"],
  "invoice": { ... }
}
```

**Output:**
```json
{
  "summary": "This invoice requires human review before processing.",
  "details": [
    {
      "finding": "MISSING_TAX_INFORMATION",
      "explanation": "Tax rate and/or tax amount not found in extracted data",
      "action": "Verify tax calculation from source document"
    },
    {
      "finding": "AMBIGUOUS_FIELD",
      "explanation": "One or more fields could not be interpreted unambiguously",
      "action": "Clarify ambiguous fields with supplier"
    }
  ],
  "next_action": "Review with finance team"
}
```

---

### 4. `batch_import`

Import invoices from file (JSON, CSV) and validate all.

**Input:**
```json
{
  "file_path": "/path/to/invoices.json",
  "format": "json",
  "skip_errors": true
}
```

**Output:**
```json
{
  "file": "invoices.json",
  "invoices_found": 100,
  "invoices_valid": 95,
  "invoices_invalid": 5,
  "results": [
    {
      "row": 1,
      "invoice_number": "INV-001",
      "outcome": "03_Processed"
    }
  ],
  "errors": [
    {
      "row": 5,
      "error": "Invalid schema: missing 'currency' field"
    }
  ]
}
```

---

## Usage Examples

### Claude Desktop

User in Claude can invoke:

```
<invoke name="validate_invoice">
<param name="invoice">{ ... }</param>
</invoke>
```

### Python SDK

```python
from automatrik.mcp import InvoiceValidator

validator = InvoiceValidator()

# Single invoice
result = validator.validate(invoice_dict)
print(result["outcome"])  # 03_Processed, 04_Human_Review, or 05_Failed

# Batch
results = validator.validate_batch(invoice_list, mode="parallel")
print(f"Processed {len(results)} invoices")

# Explanation
explanation = validator.explain_outcome(result["outcome"], result["findings"])
print(explanation["summary"])
```

### CLI

```bash
# Single invoice
automatrik-mcp validate invoice.json

# Batch
automatrik-mcp validate-batch invoices.json --mode parallel --max-workers 10

# Export results
automatrik-mcp validate-batch invoices.json --output results.json

# Check performance
automatrik-mcp validate-batch invoices.json --metrics
# Output: 100 invoices processed in 2.3 seconds (43 inv/sec)
```

---

## Performance & Limits

### Throughput

| Scenario | Time | Invoices/sec |
|----------|------|---|
| Single | 85-100ms | 10-12 |
| Batch (10 sequential) | ~850ms | ~12 |
| Batch (100 parallel) | ~2-3 sec | 50-100 |
| 1,000 invoices (async) | ~20-30 sec | 50-100 |

### Resource Usage

| Metric | Per Invoice | Per 100 Invoices |
|--------|---|---|
| CPU | <1ms | <100ms |
| Memory | <100 KB | <10 MB |
| Disk | 0 | 0 |
| Network | 0 | 0 |

### Concurrency

- **Tested:** 15 concurrent validations ✓
- **Expected:** 50+ concurrent on modern hardware
- **Limit:** None (stateless, thread-safe)

---

## Configuration

### Server Options

```json
{
  "mcp_server": {
    "port": null,
    "transport": "stdio",
    "timeout_seconds": 30,
    "max_batch_size": 100,
    "enable_telemetry": false,
    "log_level": "info"
  }
}
```

### Client Integration

```python
# .claude/mcp-config.json
{
  "servers": {
    "automatrik": {
      "command": "python -m automatrik.mcp",
      "timeout": 30,
      "max_concurrent_requests": 50
    }
  }
}
```

---

## Error Handling

### Common Errors

| Error | Code | Cause | Action |
|-------|------|-------|--------|
| Invalid schema | `400` | Missing required field | Provide all 16 fields |
| Processing timeout | `408` | Batch > 100 invoices | Split into smaller batches |
| Resource limit | `429` | Too many concurrent | Reduce concurrent workers |
| System error | `500` | Bug in validator | Contact support |

### Retry Logic

**Safe to retry:** All operations are idempotent.

```python
from tenacity import retry, wait_exponential, stop_after_attempt

@retry(
    wait=wait_exponential(multiplier=1, min=1, max=10),
    stop=stop_after_attempt(3)
)
def validate_with_retry(invoice):
    return validator.validate(invoice)
```

---

## Security & Privacy

### Local Execution
- Zero network calls
- No data sent to external servers
- Invoice content never stored
- Complete privacy for sensitive invoices

### Authentication (Optional)
- No auth required for local mode
- API key optional for cloud integration (future)

### Data Retention
- No logging of invoice content
- No persistence between requests
- Stateless validation engine

---

## Versioning

**Current:** 1.0.0  
**Protocol:** MCP v1.0

**Breaking Changes:**
- v2.0.0: Changes to 16-field schema (requires migration)
- v3.0.0: Changes to outcome codes (requires mapping)

---

## Roadmap

### v1.0 (Current)
- Single invoice validation
- Batch processing
- Stdio transport

### v1.1 (Planned)
- File import (JSON, CSV)
- Performance metrics
- Usage telemetry (opt-in)

### v1.2 (Planned)
- HTTP transport (REST API)
- Authentication (API keys)
- Rate limiting

### v2.0 (Planned)
- Multi-currency support
- Custom policy rules
- Integration templates

---

## Integration Guides

### With Claude Desktop

1. Install MCP server
2. Add to `.claude/settings.json`
3. Use in Claude prompts

### With IDEs

VS Code, JetBrains, etc. via stdio transport.

### With Custom Apps

Python SDK or REST API (v1.2+).

### With Zapier/Make

Webhook integration (future).

---

## Pricing

| Tier | Cost | Features |
|------|------|----------|
| Personal | $39 | Unlimited local use |
| Professional | $59 | Priority support |
| Enterprise | Custom | Custom SLA |

---

## Support

- **Issues:** GitHub (automatrik-invoice-intelligence)
- **Email:** Contact creator
- **Docs:** This specification + README

---

## License

Source-Available Evaluation License v1.0

For commercial distribution or cloud hosting, separate licensing required.

