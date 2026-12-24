# Phase 6 Development Checkpoint
## Independent Commercialization, Cloud Multi-Tenancy and MCP Integration

**Date:** 24 December 2026  
**Repository:** bridge-invoice-intelligence (existing, public)  
**Commercial Entity:** Automatrik Solutions  
**Baseline Commit:** 245cea7 (Improve live execution inspector)  
**Branch:** codex/phase-6-commercial (to be created)

---

## 1. Current Implementation Status

### What Exists
- ✅ Authenticated portal with role-based access (admin/reviewer)
- ✅ Workspace model (one workspace per account)
- ✅ Session management with CSRF protection
- ✅ SQLite persistence for accounts, sessions, usage
- ✅ Expenditure ledger with per-workspace tracking
- ✅ Google Drive OAuth and service account support
- ✅ Background worker with scheduling
- ✅ Gmail inbox integration (optional module)
- ✅ Financial validation engine (financial_normalization.py, invoice_policy.py, etc.)
- ✅ 20+ integration tests covering core functionality
- ✅ Docker and Coolify deployment setup

### What Needs to Change for Commercial Multi-Tenancy

| Requirement | Current State | Commercial Gap | Priority |
|-------------|---------------|-----------------|----------|
| Customer registration | Manual provision via code | Self-service signup | High |
| Customer Google OAuth | Operator setup (drive_oauth.py) | Customer-initiated connection | High |
| Multi-customer Gmail | Single admin account | Per-customer connection | Medium |
| Customer isolation | Workspace field exists | Enforce throughout stack | High |
| Expenditure per customer | UsageLedger tracks workspace | Segregate from demo | High |
| Scheduler multi-customer | Single admin scheduler | Per-customer job dispatch | High |
| Repository visibility | Public (evaluation licence) | Decide: keep or private fork | Blocker |
| Google Cloud verification | Not started | Required for commercial OAuth | Blocker |

---

## 2. Proposed Commercial Distribution Architecture

```
AUTOMATRIK INVOICE INTELLIGENCE

┌─────────────────────────────────────────────────────────┐
│          Shared Financial Validation Engine              │
│  (financial_core: normalization, validation, policy)    │
│           Decimal arithmetic, no I/O                      │
└─────────────────────────────────────────────────────────┘

Consumed by:
├─ Existing demo (bridge.faloyesamuel.com)
├─ Cloud portal (invoice.automatrik.ai) ← NEW
├─ Local MCP server (stdio, later HTTP)
├─ Standalone CLI
└─ Agent skill (Agensi marketplace)

Data flow:
1. External AI extracts invoice → structured JSON
2. Customer submits via portal, MCP, or CLI
3. Shared engine validates (deterministic, no inference)
4. Results routed based on policy
5. Human review and reports
```

---

## 3. Priority Implementation Path

### Phase 6.1: Shared Financial Validation Engine
**Objective:** Extract reusable core, remove app-specific dependencies  
**Deliverables:**
- `packages/financial-core/` module
- Standalone imports: `from financial_core import validate_invoice, check_duplicate`
- Pydantic models for invoice schema (16-field contract v1)
- Tests verify no external I/O, no Wekoya calls

**Gaps to address:**
- Current code imports `app.execution_events` (remove)
- Current code may reference FastAPI or database (review and extract)
- Decimal rounding and currency handling (preserve exactly)

### Phase 6.2: Standalone Financial Engine as Python Package
**Objective:** Create installable, distribution-ready package  
**Deliverables:**
- PyPI-compatible `invoice-core` or `automatrik-validation` package
- CLI: `invoice-validate invoice.json`
- MCP server skeleton
- Agent skill skeleton

### Phase 6.3: Cloud Multi-Tenant Portal Extension
**Objective:** Support independent customer accounts with their own Google credentials  
**Deliverables:**
- Customer self-service registration endpoint
- Customer-initiated Google OAuth for Gmail and Drive
- Per-customer credential storage (encrypted at rest)
- Multi-tenant scheduler that respects customer isolation
- Expenditure separated: demo vs. commercial customer pools

**Specific changes:**
1. `PortalAccounts` → add customer `account_type` (admin, demo_reviewer, commercial_customer)
2. Customer OAuth flow → new endpoints `/portal/auth/google/request`, `/portal/auth/google/callback`
3. Scheduler → check all active customers' connections, dispatch jobs with correct credentials
4. UsageLedger → `workspace_type` = 'demo' | 'commercial'

### Phase 6.4: Local MCP Server
**Objective:** Publish as standalone installable tool  
**Deliverables:**
- MCP Python SDK v2 server (stdio transport)
- Tools: `validate_invoice`, `validate_batch`, `check_duplicate`, `generate_report`
- Zero external dependencies beyond MCP SDK
- Installation: `pip install automatrik-invoice-intelligence-mcp`

### Phase 6.5: Marketplace Agent Skill
**Objective:** Distributable Agensi listing  
**Deliverables:**
- ZIP archive with SKILL.md, validation engine, examples, installation guide
- Fit within 50 MB limit
- Instructor for AI agent on proper extraction and validation use
- Sample invoices (valid, invalid, edge cases)

### Phase 6.6: Commercial Deployment & Documentation
**Objective:** Production readiness for pilot customers  
**Deliverables:**
- Separate `invoice.automatrik.ai` deployment configuration
- PostgreSQL migration plan (optional for initial pilot)
- Google OAuth verification requirements documented
- Customer data isolation verification tests
- Privacy policy and terms of service for commercial platform

---

## 4. Repository Decisions Required

### Question 1: Keep Public or Create Private Fork?

**Option A: Keep Public (Current)**
- Pros: Transparent, existing community, easier demos
- Cons: Commercial source code visible, competitors can see approach

**Option B: Create Private Fork for Commercial**
- Pros: Commercial confidentiality, separate licensing
- Cons: Duplicate maintenance, two repositories

**Recommendation:** Keep public repo as evaluation/demo. Create **private** `automatrik/invoice-intelligence-commercial` for commercial extensions. Share only the financial-core package (open source).

### Question 2: Rebase or Merge?

**Recommendation:** New branch `codex/phase-6-commercial` from HEAD (245cea7). Keep existing demo app working. Merge backwards to main only after commercial extensions are tested.

---

## 5. Blocking Issues to Resolve

| Issue | Impact | Action |
|-------|--------|--------|
| Google OAuth commercial verification | Cannot launch customer OAuth | Research Google's requirements; prepare docs |
| Repository confidentiality | Leaks commercial logic | Decision on private repo needed |
| PostgreSQL vs SQLite scaling | Customer data isolation | Pilot on existing SQLite; plan migration |
| Wekoya commercial terms | Reseller/BYOK pricing | Confirm with Wekoya before launch |

---

## 6. Test Baseline and Regression

**Command to run baseline:**
```bash
PYTHONPATH="$(cygpath -w "$PWD/.venv/stage4a")" SOURCE_COMMIT=$(git rev-parse HEAD) python -m pytest -q
```

**Expected:** 344 tests passing (from previous session)

**To verify after Phase 6.1:** All existing tests still pass with shared engine extracted

---

## 7. Next Immediate Actions

1. **Run regression baseline** ✓ (in progress)
2. **Create Phase 6 branch** → `git checkout -b codex/phase-6-commercial`
3. **Extract financial-core** → move core validation logic to `packages/financial-core`
4. **Create shell MCP server** → `app/mcp_server.py` with basic structure
5. **Document current multi-tenant gaps** → specific code locations
6. **Write customer OAuth design** → flow diagram, endpoint specifications
7. **Decision on repository visibility** → document choice and rationale

---

## 8. Success Criteria for Phase 6.1-6.3

- [ ] 344+ tests passing with shared engine
- [ ] Financial validation works standalone (no FastAPI, no database)
- [ ] New customer can self-service signup and connect Gmail/Drive
- [ ] Job scheduler respects customer credential isolation
- [ ] Demo app continues to work at bridge.faloyesamuel.com
- [ ] No production API keys or customer data committed
- [ ] Commercial deployment ready for private pilot

