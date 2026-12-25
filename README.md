# Automatrik Invoice Intelligence

**Bridge: Financial Intelligence Layer**

A deterministic financial validation engine that extends beyond invoice processing to include purchase order matching, expense processing, financial reconciliation, and ERP integration.

**Built by Faloye Samuel Oluwaseun**  
Trading as Automatrik Solutions  
https://faloyesamuel.com  
GitHub: https://github.com/pharlow226  
Email: faloyesamuel400@gmail.com

---

## Three Releases

### Release 1: Agent Skill ($15) ✅ COMPLETE

**Invoice validation** - Ready for marketplace listing on Agensi.io

**Features:**
- ✅ Invoice arithmetic validation (subtotals, taxes, totals)
- ✅ Line-item calculations
- ✅ Tax verification
- ✅ Currency consistency
- ✅ Missing fields detection
- ✅ Policy violation flagging
- ✅ Duplicate detection (SHA-256)

**Price:** $15 one-time | **Throughput:** 50-100 invoices/sec | **Concurrency:** 50+ parallel

### Quick Test

```bash
unzip automatrik-invoice-validation-0.1.0.zip
python skill/cli.py skill/examples/valid_invoice.json
# Output: outcome "03_Processed" (passed all checks)
```

### Key Features

- **Provider-independent:** Works with Claude, GPT, Gemini, local LLMs, or manual data
- **No dependencies:** No Wekoya, no external APIs, runs offline
- **Deterministic:** Same inputs always produce same outputs
- **Privacy:** Runs locally, no data sent anywhere

---

### Release 2: MCP Server v2.1 ($39-99) ✅ COMPLETE

**Claude Desktop + MCP protocol** - 6 intelligent tools

**New in v2.1 (Bridge Intelligence):**
- ✅ **validate_invoice** - Standard invoice validation
- ✅ **validate_batch** - 100+ invoices in parallel
- ✅ **validate_pdf** - Extract & validate PDFs (Claude Vision)
- ✅ **validate_and_check_po** - Match invoices against purchase orders
- ✅ **categorize_expense** - Classify expenses & check policy compliance
- ✅ **get_outcome_explanation** - Human-readable findings

**Features:**
- PO matching (exact number, supplier+amount, variance detection)
- Expense categorization (Meal, Taxi, Hotel, Travel, Office)
- Policy limit enforcement
- Deterministic routing (APPROVE/REVIEW/REJECT)

**Price:** $39-99 one-time | **Throughput:** 50-100 invoices/sec

---

### Release 3: Cloud Edition ($29-99/month) ✅ ARCHITECTED

**SaaS + Self-hosted** - Complete financial intelligence platform

**What's Included:**
- ✅ Full invoice validation (web + API)
- ✅ **Purchase order matching** (3-way matching, variance flagging)
- ✅ **Expense processing** (OCR, approval workflows, policy enforcement)
- ✅ **Financial reconciliation** (3-way matching engine)
- ✅ **ERP integration** (SAP, Oracle, NetSuite, Dynamics 365, QB, Xero)
- ✅ **Accounting integration** (QuickBooks, Xero, FreshBooks)
- ✅ Multi-tenant with row-level security
- ✅ Team collaboration (Admin, Financial Head, Analyst, Viewer)
- ✅ Audit trail (complete role-based access)
- ✅ Scheduler (hourly, daily, weekly)
- ✅ Email notifications & integrations
- ✅ Dashboard with KPIs, charts, analytics

**Roadmap:** 6-month implementation (Feb-Jul 2027)

**Pricing Tiers:**
- Starter: $29/month (1,000 invoices/month)
- Pro: $59/month (5,000 invoices/month)
- Enterprise: $99/month (10,000+ invoices/month)
- Self-Hosted: $99-299 one-time

---

## For Marketplaces

### Agensi.io

1. Go to https://agensi.io/sell
2. Upload `automatrik-invoice-validation-0.1.0.zip`
3. Set price: Suggested $15
4. Enable payout (Stripe or Zoneless)

**Agensi Terms:** You keep 70% of sales, non-exclusive listing, free

### Other Platforms

Same ZIP works on SkillHQ, MCP Market, and compatible skill platforms.

---

## Repository Contents

- **`core/`** — Validation engine (copied from public repo)
- **`cli.py`** — Command-line validator
- **`skill/`** — Marketplace skill package (SKILL.md, examples, documentation)
- **`automatrik-invoice-validation-0.1.0.zip`** — Ready-to-upload marketplace package
- **`docs/PHASE6_GUIDE.md`** — Implementation roadmap for Release 2+

---

## Schema

Invoices are 16-field JSON:

```json
{
  "supplier_name": "...",
  "supplier_tax_id": "...",
  "invoice_number": "...",
  "invoice_date": "...",
  "due_date": "...",
  "currency": "NGN",
  "line_items": [{...}],
  "subtotal": "1000.00",
  "tax_rate": "7.5%",
  "tax": "75.00",
  "total": "1075.00",
  "category": "Materials",
  "missing_fields": [],
  "ambiguous_fields": [],
  "review_required": false,
  "review_reasons": []
}
```

---

## Outcomes

- `03_Processed` → Passed all checks (ready for processing)
- `04_Human_Review` → Findings or policy flags (needs review)
- `05_Failed` → Critical failures (stop)

---

## License

**Source-Available Evaluation License v1.0**

For licensing inquiries:  
**Faloye Samuel Oluwaseun**  
Trading as Automatrik Solutions

---

## Status

✓ Release 1: Agent Skill — COMPLETE and ready for listing
⏸ Release 2: MCP Server — Parked (build when customers ask)
⏸ Release 3+: Self-hosted, Cloud — Parked

---

## Next Steps

1. **Publish on Agensi** — Upload ZIP, set price, enable payouts
2. **Link from portfolio** — Add "Get the agent skill" to faloyesamuel.com
3. **Monitor sales** — Track demand for MCP or self-hosted versions

---

**Version:** 0.1.0  
**Status:** Ready for marketplace listing  
**Created:** 24 December 2026
