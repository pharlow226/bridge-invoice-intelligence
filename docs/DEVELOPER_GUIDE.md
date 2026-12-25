# Developer Guide: Two-Repository Architecture

**For future AI agents and developers continuing this project.**

---

## Overview

This project uses a **two-repository strategy** to separate public demo work from private commercial products.

```
┌─────────────────────────────────────────────────────────────┐
│          Automatrik Invoice Intelligence Project            │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  PUBLIC REPO                    PRIVATE REPO               │
│  (Wekoya Demo)                  (Commercial Products)      │
│  ═════════════════              ════════════════════       │
│                                                             │
│  bridge-invoice-intelligence    automatrik-invoice-        │
│  (GitHub: public)               intelligence               │
│                                 (GitHub: private)          │
│                                                             │
│  Purpose:                       Purpose:                   │
│  • Wekoya partnership demo      • Standalone products      │
│  • Show Bridge integration      • Agent skill (Agensi)     │
│  • Public documentation         • MCP server (future)      │
│  • Reference implementation     • Cloud edition (future)   │
│                                 • Independent of Wekoya    │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

---

## Repository Purposes

### Public Repository: `bridge-invoice-intelligence`

**URL:** https://github.com/pharlow226/bridge-invoice-intelligence  
**Visibility:** Public  
**Owner:** Wekoya partnership  
**Purpose:** Demonstrate Bridge integration and financial validation

**What's here:**
- FastAPI demo application
- Bridge integration code
- Portal UI (approval/review)
- Drive and Gmail integration
- Dashboard and inspector tools
- Public documentation

**What's NOT here:**
- Commercial products
- Automatrik branding
- Pricing/licensing information
- Self-contained tools (requires FastAPI)

**Who maintains it:**
- Wekoya team
- Public contributors welcome

**When to use:**
- Demonstrating Wekoya + Bridge integration
- Learning how the validator works in a full system
- Understanding portal architecture
- Reviewing financial validation logic (copied from private)

---

### Private Repository: `automatrik-invoice-intelligence`

**URL:** https://github.com/pharlow226/automatrik-invoice-intelligence  
**Visibility:** Private  
**Owner:** Faloye Samuel (Automatrik Solutions)  
**Purpose:** Commercial products independent of Wekoya

**What's here:**
- Core validation engine (copied from public)
- CLI tool (standalone)
- Agent skill package (Agensi marketplace)
- MCP server specification (Release 2)
- Pricing & licensing documentation
- All commercial products

**What's NOT here:**
- FastAPI application
- Portal UI
- Drive/Gmail integration
- Wekoya-specific code
- Operational dashboards

**Who maintains it:**
- Faloye Samuel (lead)
- Future contractors/employees
- Not open-source

**When to use:**
- Building commercial products
- Continuing development of agent skill
- Implementing MCP server (Release 2)
- Cloud edition (Release 3)
- Any Automatrik-branded work

---

## Code Sharing Between Repos

### What's Shared

The **core validation engine** is copied from public → private:

```
PUBLIC REPO (bridge-invoice-intelligence)
│
├── app/
│   ├── financial_normalization.py    ← COPIED TO
│   ├── financial_validation.py        ← PRIVATE REPO
│   ├── invoice_policy.py              ← core/
│   ├── finding_registry.py
│   ├── invoice_contract.py
│   └── source_evidence.py
│
↓ (Copy process)

PRIVATE REPO (automatrik-invoice-intelligence)
│
├── core/
│   ├── financial_normalization.py    ← All imports fixed
│   ├── financial_validation.py        ← app.* → relative
│   ├── invoice_policy.py              ← All tests pass
│   ├── finding_registry.py
│   ├── invoice_contract.py
│   └── source_evidence.py
```

### How Sharing Works

1. **Initial copy** (Release 1 - DONE):
   - Extracted core validation logic to `private/core/`
   - Fixed all imports (app.* → relative imports)
   - Replaced app.execution_events with standard time.time()
   - All 2,363 lines of financial logic preserved exactly
   - Tests verify bit-for-bit compatibility

2. **Future updates** (Release 2+):
   - Public repo updates validation logic → private repo pulls updates
   - Use git subtree or manual copy (not automated)
   - Version the schema (16-field contract is frozen for Release 1)
   - Private repo stays independent (no live git link)

3. **Reverse sharing** (Never):
   - Private repo improvements do NOT go back to public
   - Private is for commercial customization only
   - Public stays pure Bridge demo

---

## Project Status by Release

### Release 1: Agent Skill ✅ COMPLETE

**Public Repo Status:**
- ✅ Core validation engine (financial_normalization, etc.)
- ✅ FastAPI application
- ✅ Portal UI (dashboard, invoice details, inspector)
- ✅ Bridge integration
- ✅ Drive intake workflow
- ✅ Full test suite
- ✅ Public documentation (README, BRIDGE_INTEGRATION_FINDINGS.md)
- ✅ Dashboard on loopback only
- ⏳ Gmail module (optional, separate credentials)

**Private Repo Status:**
- ✅ Core validation engine extracted and tested
- ✅ CLI tool created and working
- ✅ Agent skill package (SKILL.md, examples, docs)
- ✅ Reproducible ZIP archive (0.03 MB, Agensi-ready)
- ✅ Comprehensive test suite (idempotency, batch, concurrency, retry)
- ✅ Pricing & limits documentation
- ✅ MCP specification (Release 2 roadmap)
- ✅ Ready for Agensi.io marketplace listing

**Files Changed This Session:**
```
PRIVATE REPO (automatrik-invoice-intelligence)
├── core/                          ← Validation engine (DONE)
│   ├── __init__.py
│   ├── financial_normalization.py
│   ├── financial_validation.py
│   ├── invoice_policy.py
│   ├── finding_registry.py
│   ├── invoice_contract.py
│   └── source_evidence.py
├── cli.py                         ← CLI tool (DONE)
├── skill/                         ← Agent skill package (DONE)
│   ├── SKILL.md                   ← Agensi manifest
│   ├── README.md
│   ├── cli.py
│   ├── validate.py
│   ├── lib/                       ← Core packaged
│   └── examples/                  ← Test invoices
├── tests/
│   └── test_batch_processing.py   ← Production tests (DONE)
├── automatrik-invoice-validation-0.1.0.zip  ← Marketplace ZIP (DONE)
├── README.md                      ← Root documentation
├── docs/
│   ├── PRICING_AND_LIMITS.md      ← Pricing & throughput (DONE)
│   ├── MCP_SERVER_SPECIFICATION.md ← Release 2 spec (DONE)
│   └── DEVELOPER_GUIDE.md         ← This file
└── .gitignore, LICENSE, etc.
```

**Commits This Session:**
```
906719b docs: add comprehensive pricing, limits, batching, and throughput documentation
8cb0681 test: add production readiness test suite
9c1f076 docs: add root README for Release 1 agent skill
9c03ae8 feat: add agent skill package for Agensi and other marketplaces
6b0b03d feat: add CLI invoice validator
1f1779f feat: add core validation engine from bridge-invoice-intelligence
```

**What's Ready:**
- ✅ Agensi.io marketplace listing (ZIP file complete)
- ✅ All documentation for agents & developers
- ✅ Production test suite (5/5 tests passing)
- ✅ Pricing models documented
- ✅ Throughput & concurrency proven

---

### Release 2: MCP Server ⏳ PLANNED

**Status:** Specification complete, implementation pending

**What needs to be done:**
1. Create `mcp_server.py` with tool definitions
   - `validate_invoice(invoice)` → outcome + findings
   - `validate_batch(invoices, mode, max_workers)` → batch results
   - `get_outcome_explanation(outcome, findings)` → human-readable text
   - `batch_import(file_path, format)` → import and validate

2. Create MCP protocol wrapper
   - Stdio transport setup
   - Request/response marshalling
   - Error handling

3. Create Python SDK
   - `InvoiceValidator` class
   - Batch processing methods
   - Performance metrics

4. Create CLI for MCP
   - `automatrik-mcp validate invoice.json`
   - `automatrik-mcp validate-batch invoices.json --mode parallel`
   - `automatrik-mcp validate-batch invoices.json --metrics`

5. Update documentation
   - MCP integration guide for Claude Desktop
   - IDE setup instructions (VS Code, JetBrains)
   - Python SDK examples

6. Test & release
   - Performance benchmarks
   - Integration tests with Claude Desktop
   - Security audit

**Pricing:** $39-$99 one-time  
**Timeline:** When customer demand validates  
**Location:** `private/mcp_server.py`, `private/mcp_cli.py`, `private/sdk.py`

---

### Release 3: Cloud Edition ⏳ PLANNED

**Status:** Architecture only, implementation pending

**What needs to be done:**
1. Cloud infrastructure setup
   - Managed Cloud or Coolify deployment
   - Multi-tenant database schema
   - Per-workspace isolation

2. Dashboard UI
   - Invoices page (search, filter, export)
   - Details page (supplier, amounts, findings, PDF)
   - Expenditure/usage tracking
   - Team management

3. API endpoints
   - POST /validate (single)
   - POST /validate-batch (multiple)
   - GET /invoices (list with filters)
   - GET /invoices/{id} (details)
   - GET /usage (monthly metrics)

4. Billing & payments
   - Monthly subscription tiers
   - Usage limits enforcement
   - Payment processing (Stripe)
   - Invoice generation

5. Authentication
   - Google OAuth for sign-up
   - Per-workspace API keys
   - Team member invitations

6. Monitoring & support
   - Usage dashboards (admin view)
   - Error tracking (Sentry)
   - Support tickets

**Pricing:** $29-$99/month (1,000-10,000 invoices/month)  
**Timeline:** Only after Release 2 + market validation  
**Location:** `private/cloud/`, `private/api/`, `private/ui/`

---

## Workflow: How Development Continues

### For Release 1 (Current - Skill)

**Status:** ✅ COMPLETE  
**Next action:** Publish to Agensi.io

```
1. User approves Agensi listing
   ↓
2. Upload automatrik-invoice-validation-0.1.0.zip to Agensi.io
   ↓
3. Create Agensi account
4. Enable creator mode
5. Set price: $15
6. Configure payout: Stripe or Zoneless USDC
7. Enable for sale
   ↓
8. Add link to faloyesamuel.com portfolio
   ↓
9. Monitor sales and feedback
```

### For Release 2 (MCP Server)

**Status:** Specification ready, await customer demand  
**How it starts:**

```
1. Customer asks: "Can I use this in my IDE?"
   OR "Can I integrate this into my workflow?"
   ↓
2. Assess demand: Is there a real customer?
   ↓
3. Create Release 2 implementation task
   ↓
4. Build MCP server following spec in MCP_SERVER_SPECIFICATION.md
   ↓
5. Test with Claude Desktop, VS Code, etc.
   ↓
6. Release at $39-$99 price point
   ↓
7. Customer integrates and pays
```

### For Release 3 (Cloud)

**Status:** Architecture only, requires Release 2 success  
**How it starts:**

```
1. 50+ MCP customers using the tool
   ↓
2. Customers ask: "Can you host this for my team?"
   ↓
3. Build cloud edition
   ↓
4. Launch at $29-$99/month
```

---

## Code Organization & Conventions

### Private Repo Structure

```
automatrik-invoice-intelligence/
│
├── core/                          Core validation engine
│   ├── __init__.py               Public API (decide, validate_extraction, etc.)
│   ├── invoice_policy.py         Routing decisions (main file)
│   ├── financial_validation.py   Decimal arithmetic
│   ├── financial_normalization.py Value parsing
│   ├── invoice_contract.py       Schema (16 fields, frozen)
│   ├── finding_registry.py       Findings and codes
│   └── source_evidence.py        PDF verification
│
├── cli.py                         Command-line interface
│   └── Entry point: main()
│   └── Wraps core.decide()
│   └── Outputs JSON/CSV
│   └── Exit codes: 0 (pass), 1 (review), 2 (error)
│
├── skill/                         Agent skill package
│   ├── SKILL.md                  Agensi manifest (YAML frontmatter)
│   ├── README.md                 Quick start
│   ├── cli.py                    CLI wrapper
│   ├── validate.py               Path setup
│   ├── lib/                      Core packaged for skill
│   └── examples/                 Test invoices
│
├── mcp_server.py                 MCP server (Release 2, NOT STARTED)
├── sdk.py                        Python SDK (Release 2, NOT STARTED)
│
├── tests/
│   └── test_batch_processing.py  Production readiness tests
│
├── docs/
│   ├── PRICING_AND_LIMITS.md     Pricing models & throughput
│   ├── MCP_SERVER_SPECIFICATION.md Release 2 spec
│   ├── DEVELOPER_GUIDE.md        This file
│   └── PHASE6_GUIDE.md           Implementation guide
│
└── README.md                      Marketplace listing info
```

### Key Design Rules

**1. No Wekoya dependency**
- Private repo works with ANY AI extraction provider
- No FastAPI, no Bridge BYOK required
- Deterministic validation only

**2. Frozen 16-field schema (Release 1)**
- contract_version: 1 (fixed)
- Exact fields defined in invoice_contract.py
- Changes require versioning & migration (Release 2+)

**3. Deterministic execution**
- Same invoice always → same result
- No caching, no state, no randomness
- Testing: idempotency = 3 runs produce identical hash

**4. Decimal-based arithmetic**
- Python Decimal library (not float)
- Exact financial calculations
- No rounding errors

**5. No external calls**
- Zero network requests
- No API keys needed
- 100% local execution

**6. Idempotent operations**
- Safe to retry
- No side effects
- Same inputs → same outputs

---

## Common Development Tasks

### Add a New Finding Code

**File:** `core/finding_registry.py`

```python
# Add to FINDING_REGISTRY dict:
"NEW_FINDING_CODE": {
    "category": "financial|structural|policy|duplicate",
    "severity": "info|warning|error",
    "message": "Human-readable description",
    "action": "What the agent should do",
}
```

**Then:** Add logic in `invoice_policy.py` to emit it.

### Update Invoice Schema

⚠️ **Breaking change!** Only for Release 2+:

1. Create new version (contract_version: 2)
2. Update `invoice_contract.py` with new InvoiceExtractionV2
3. Update `decide()` to handle both versions
4. Create migration tests
5. Document in changelog
6. Bump version: 0.1.0 → 0.2.0

### Add a New Test

**File:** `tests/test_*.py`

```python
def test_new_feature():
    invoice = {... valid 16-field invoice ...}
    result = decide(raw=invoice)
    
    assert result["folder"] in ["03_Processed", "04_Human_Review", "05_Failed"]
    # (Test for idempotency, concurrency, batch, retry, edge cases)
```

**Run:** `python tests/test_*.py`

### Build New ZIP

```bash
python << 'EOF'
import zipfile
from pathlib import Path

skill_dir = Path("skill")
zip_path = Path("automatrik-invoice-validation-0.1.0.zip")

with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
    for file_path in sorted(skill_dir.rglob('*')):
        if file_path.is_file():
            arcname = file_path.relative_to(skill_dir.parent)
            zf.write(file_path, arcname)

print(f"Created {zip_path.name} ({zip_path.stat().st_size / 1024 / 1024:.2f} MB)")
EOF
```

---

## Git Workflow

### Branching Strategy

**Private repo uses simple strategy:**

```
main (always deployable)
├── code (latest development)
└── feature/* (optional for large work)

Release 1: main branch (all commits to main)
Release 2: feature/mcp-server branch
Release 3: feature/cloud branch
```

### Commit Messages

**Format:**
```
<type>: <short description>

<longer explanation if needed>

Test: <what was tested>
Status: <what works, what doesn't>
```

**Types:**
- `feat:` New feature
- `fix:` Bug fix
- `docs:` Documentation
- `test:` Tests
- `refactor:` Code cleanup

**Example:**
```
feat: add CLI invoice validator

Create command-line tool wrapping core.decide()
Supports single/batch processing
Outputs JSON or CSV

Test: CLI validates sample invoice correctly
Status: Exit code 0 (passed), outcome 03_Processed
```

### Publishing Checklist

Before pushing a release:

```
Release Checklist:
─────────────────
□ All tests pass (5/5)
□ Documentation updated (README, SKILL.md, docs/)
□ Pricing documented (PRICING_AND_LIMITS.md)
□ Changelog updated (this file)
□ Version bumped (if appropriate)
□ ZIP archive created & tested
□ Security/secrets scan complete
□ Commits have meaningful messages
└─ Ready to push & publish
```

---

## Future AI Agent: What You Need to Know

### Before Starting

1. **Understand the two repos:**
   - Public (bridge-invoice-intelligence): Wekoya demo
   - Private (automatrik-invoice-intelligence): Commercial products
   - They share core validation logic only

2. **Check the status:**
   - Release 1 (Skill): ✅ COMPLETE
   - Release 2 (MCP): ⏳ SPECIFICATION READY
   - Release 3 (Cloud): ⏳ ARCHITECTURE ONLY

3. **Read the specs:**
   - `docs/PRICING_AND_LIMITS.md` → Pricing models
   - `docs/MCP_SERVER_SPECIFICATION.md` → Release 2 spec
   - `docs/PHASE6_GUIDE.md` → Implementation details

### During Development

1. **Test thoroughly:**
   - Idempotency: Same input → same output
   - Concurrency: 50+ parallel calls work
   - Batching: 100+ invoices process correctly
   - Retry safety: Operations are side-effect-free

2. **Keep documentation current:**
   - Update DEVELOPER_GUIDE.md as you go
   - Document status in this file
   - Add comments for complex logic

3. **Preserve design principles:**
   - No Wekoya dependency
   - Deterministic execution
   - Decimal arithmetic
   - Frozen 16-field schema (Release 1)
   - Idempotent operations

4. **Follow the workflow:**
   - Build → Test locally → Commit → Push
   - Test each milestone before moving forward
   - No local accumulation of changes
   - Run production test suite: `python tests/test_batch_processing.py`

### After Completion

1. **Update this file:**
   - Mark tasks as COMPLETE
   - Update status sections
   - Document what changed

2. **Commit with context:**
   - Meaningful commit messages
   - Reference this guide in long work
   - Include test results in commit

3. **Publish appropriately:**
   - Release 1: Push to GitHub (ready for Agensi)
   - Release 2: Push to GitHub (customers can install)
   - Release 3: Deploy cloud (live service)

---

## Support & Questions

**For clarification on:**
- Architecture → This file (DEVELOPER_GUIDE.md)
- Pricing/throughput → `docs/PRICING_AND_LIMITS.md`
- Release 2 spec → `docs/MCP_SERVER_SPECIFICATION.md`
- Financial logic → Core docstrings + tests
- Implementation → `docs/PHASE6_GUIDE.md`

**To reach the creator:**
- faloyesamuel.com
- Contact via portfolio site

---

## Version

**Guide Version:** 1.0.0  
**Last Updated:** 24 December 2026  
**For Release:** 1.0.0 (Skill) through Release 3 (Cloud)

**Status:** Complete for Release 1, ready for Release 2+ development
