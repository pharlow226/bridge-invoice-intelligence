# Strict Rules for AI Agents & Future Development

**ENFORCE THESE RULES ALWAYS**

---

## Critical Rule: Never Commit dossier.md

```
⛔ DO NOT COMMIT: dossier.md
✅ DO COMMIT: DEVELOPER_GUIDE.md (always update it)
```

**Why:** 
- Dossier is working notes (private, ephemeral)
- Developer guide is permanent architecture (shared knowledge)
- Dossier gets updated continuously but stays uncommitted
- Next agent finds it, updates it, leaves it uncommitted

**How to enforce:**
1. `.gitignore` already includes `dossier.md`
2. If you accidentally stage it: `git reset HEAD dossier.md`
3. At session end: Verify with `git status` (should not show dossier)

---

## Mandatory Before Every Commit

### 1. Update DEVELOPER_GUIDE.md

**Every time** you make significant changes:

```bash
# Update these sections in docs/DEVELOPER_GUIDE.md:
1. Release status (Release 1/2/3 progress)
2. Files Changed This Session
3. Commits This Session
4. What's Done vs Pending
```

**Example:**
```
OLD:
Release 2 (MCP Server) ⏳ PLANNED
Status: Specification complete, implementation pending

NEW:
Release 2 (MCP Server) 🔨 IN PROGRESS
Status: 50% complete
- ✅ MCP server.py with validate_invoice tool (DONE)
- ⏳ validate_batch tool (IN PROGRESS)
- ⏳ Python SDK (PENDING)
- ⏳ Testing (PENDING)
```

### 2. Update dossier.md

**After session ends:**

```bash
# Add session summary in dossier.md:
## Current Session Summary

**Dates:** [START] to [END]
**Agent:** [Your model name]
**Work:** [What you did]
**Tests:** [Results]
**Commits:** [Hash and message]
**Next:** [What's pending]
```

**DO NOT COMMIT IT** - Just leave it updated for next agent.

### 3. Run Test Suite

**Before every push:**

```bash
cd /c/Users/hp/Desktop/automatrik-invoice-intelligence
python tests/test_batch_processing.py
```

**Result must be:**
```
RESULTS: 5/5 tests PASSED

[OK] All production readiness tests PASSED
     [OK] Determinism (idempotency)
     [OK] Batch processing
     [OK] Concurrent validation
     [OK] Retry safety
     [OK] Edge case handling
```

**If ANY test fails:**
- ❌ DO NOT PUSH
- ❌ DO NOT COMMIT
- 🔧 Fix the issue
- 🧪 Re-run tests
- ✅ Only then commit

### 4. Verify dossier.md Protection

**Before committing:**

```bash
git status | grep dossier.md
# Should show NOTHING (file is in .gitignore)

# If dossier.md appears in staging:
git reset HEAD dossier.md
# Leave it uncommitted
```

### 4. Idempotency Check

**For any new code that processes invoices:**

```python
# Test: Same invoice → Same result 3x
invoice = {...}
result1 = decide(raw=invoice)
result2 = decide(raw=invoice)
result3 = decide(raw=invoice)

hash1 = hashlib.md5(json.dumps(result1, sort_keys=True).encode()).hexdigest()
hash2 = hashlib.md5(json.dumps(result2, sort_keys=True).encode()).hexdigest()
hash3 = hashlib.md5(json.dumps(result3, sort_keys=True).encode()).hexdigest()

assert hash1 == hash2 == hash3, "NOT IDEMPOTENT!"
```

**This is mandatory** - Determinism is core promise.

---

## Separation of Concerns: Strict Boundaries

### Private Repo ONLY

**What belongs here:**
- ✅ Core validation engine (copied from public, independent)
- ✅ CLI tool (standalone, no FastAPI)
- ✅ Agent skill (Agensi marketplace)
- ✅ MCP server (Release 2)
- ✅ Cloud edition (Release 3)
- ✅ Pricing & licensing docs
- ✅ Commercial branding

**What does NOT belong here:**
- ❌ FastAPI application (use public repo)
- ❌ Portal UI (use public repo)
- ❌ Drive/Gmail integration (use public repo)
- ❌ Wekoya-specific code (use public repo)
- ❌ Bridge integration (use public repo)
- ❌ Dashboard/inspector (use public repo)

### Public Repo ONLY

**Location:** https://github.com/pharlow226/bridge-invoice-intelligence

**What belongs here:**
- ✅ Wekoya partnership demo
- ✅ FastAPI application
- ✅ Portal UI
- ✅ Drive intake workflow
- ✅ Gmail module (optional)
- ✅ Bridge integration code
- ✅ Operational dashboards

**What does NOT belong here:**
- ❌ Standalone products (use private repo)
- ❌ Agent skill (use private repo)
- ❌ MCP server (use private repo)
- ❌ Automatrik branding (use private repo)
- ❌ Commercial pricing (use private repo)

---

## Code Changes: What's Allowed vs Forbidden

### ✅ ALLOWED: Release 1 (Skill) Bug Fixes

If you find bugs in Release 1:

```
Good:
- Fix incorrect calculation
- Fix null-handling edge case
- Improve performance
- Update documentation
- Add more tests

✅ FIX and PUSH
```

### ✅ ALLOWED: Release 2 (MCP) Implementation

If starting Release 2:

```
Create new files:
- mcp_server.py (MCP protocol)
- sdk.py (Python SDK)
- mcp_cli.py (CLI wrapper)

Update files:
- docs/MCP_SERVER_SPECIFICATION.md (remove "Planned", update status)
- docs/DEVELOPER_GUIDE.md (Release 2 section)
- README.md (mention MCP availability)

✅ NEW CODE and PUSH
```

### ✅ ALLOWED: Release 3 (Cloud) Implementation

If starting Release 3 (after Release 2 success):

```
Create new folder:
- cloud/
  - api.py (FastAPI endpoints)
  - models.py (database schemas)
  - auth.py (authentication)
  - billing.py (payments)
  - ui/ (dashboard frontend)

✅ NEW FOLDER and PUSH
```

### ❌ FORBIDDEN: Break Release 1

```
Bad:
- Change 16-field schema (frozen in Release 1)
- Modify core validation logic without tests
- Remove test suite
- Add Wekoya dependencies
- Use floating-point instead of Decimal
- Commit dossier file
- Leave code uncommitted locally
- Break idempotency guarantee

❌ DO NOT DO THIS
```

### ❌ FORBIDDEN: Duplicate Code

```
Bad:
- Copy code from public repo without testing compatibility
- Modify core logic in private AND public separately
- Change imports without updating all references

Good:
- Pull changes from public → test in private → commit
- Keep core logic synchronized (copy-based, not shared)
- Test all imports work before committing

✅ DO THIS
```

---

## Git Workflow: Mandatory

### Before Every Commit

```bash
# 1. Check status
git status
# Should show only the files YOU changed, NOT dossier

# 2. Review changes
git diff --stat

# 3. Run tests
python tests/test_batch_processing.py
# Must pass: 5/5

# 4. Update DEVELOPER_GUIDE.md
# (Edit docs/DEVELOPER_GUIDE.md manually)

# 5. Stage changes (NOT dossier)
git add core/ cli.py tests/ docs/ skill/ README.md
# NOT: git add TECHNICAL_WORK_DOSSIER.md

# 6. Commit with meaningful message
git commit -m "feat: [what you did]

[Longer explanation if needed]

Test: [What you tested]
Status: [What works, what doesn't]"

# 7. Push immediately (no local accumulation)
git push
```

### No Accumulation Rule

**USER REQUIREMENT:** "test each milestone if its passes push to github immediatley do not compile alot of work locally"

**This means:**

✅ Build feature → Test thoroughly → Commit → Push → Continue

❌ Build feature 1 → Build feature 2 → Build feature 3 → Test all → Commit all

**Rationale:**
- Each working piece is independently valuable
- Catch issues early per feature
- Easier to debug per commit
- Cleaner git history
- No lost work if system fails

---

## Testing Mandatory Checklist

### For ANY code change:

```
Checklist:
─────────────────────────────────────────
□ Unit tests pass (5/5 in test_batch_processing.py)
□ Idempotency verified (3 runs = same hash)
□ Batch processing works (100+ invoices)
□ Concurrency tested (15+ parallel calls)
□ Retry safety verified (3 retries = same result)
□ Edge cases handled (null, zero, large values)
□ No secrets in code (grep for API keys, etc.)
□ Imports are correct (relative, no broken refs)
□ Documentation updated (DEVELOPER_GUIDE.md)
□ Git status clean (dossier NOT staged)
└─ Ready to push
```

### For Release 2+ work:

```
Additional:
──────────────────────────────────────
□ Works with clean environment (extract, test)
□ Backward compatible with Release 1 (if applicable)
□ Performance acceptable (<200ms per invoice)
□ MCP protocol correct (validate against spec)
□ Python SDK importable (from setup.py)
□ CLI tool works standalone
└─ Ready to push
```

---

## Documentation Rules: Strict

### DEVELOPER_GUIDE.md: Always Update

**When you change code:**

```markdown
OLD:
Release 2 (MCP Server) ⏳ PLANNED
Status: Specification complete, implementation pending

NEW:
Release 2 (MCP Server) 🔨 IN PROGRESS (60%)
Status: MCP tools partially implemented

What needs to be done:
1. Create `mcp_server.py` with tool definitions ✅ DONE
   - validate_invoice() ✅
   - validate_batch() 🔨 IN PROGRESS
   - get_outcome_explanation() ⏳ PENDING

2. Create MCP protocol wrapper ⏳ PENDING
3. Create Python SDK ⏳ PENDING
4. Create CLI for MCP ⏳ PENDING
5. Update documentation ⏳ PENDING
6. Test & release ⏳ PENDING
```

**Update these sections:**
- Release status (1, 2, or 3)
- What needs to be done (checklist)
- Files Changed This Session
- Commits This Session
- Pending (what's left)

**DO COMMIT THIS FILE** - It's permanent architecture.

### TECHNICAL_WORK_DOSSIER.md: Never Commit

**At end of session:**

```markdown
## Current Session Summary

**Dates:** [START] - [END]
**Agent:** Claude Haiku 4.5
**Repository:** automatrik-invoice-intelligence

### What Was Accomplished
- Implemented MCP validate_batch tool
- Added 50 new tests
- Increased throughput to 200 invoices/sec

### Tests Passing
- All 5 existing tests ✅
- 50 new batch tests ✅
- Performance benchmarks ✅

### Git Commits
- abc1234 feat: add validate_batch MCP tool
- def5678 test: add batch processing tests
- ghi9012 docs: update performance metrics

### Next Steps
1. Finish validate_batch error handling
2. Test MCP protocol wrapper
3. Release Release 2.0
```

**DO NOT COMMIT THIS FILE** - It's ephemeral working notes.

---

## Pricing & Throughput: Non-Negotiable

### Release 1 (Agent Skill)

```
Price: $15 ONE-TIME
Throughput: 50-100 invoices/second
Monthly limit: UNLIMITED
Concurrency: UNLIMITED
Cost per invoice: $0.015 (at 1,000 uses)
```

**DO NOT CHANGE** - This is committed to Agensi listing

### Release 2 (MCP Server)

```
Price: $39-$99 ONE-TIME
Throughput: 50-100 invoices/second
Monthly limit: UNLIMITED
Concurrency: UNLIMITED
Cost per invoice: ~$0.001 (at 100,000 uses)
```

**Documented in:** `docs/MCP_SERVER_SPECIFICATION.md`

### Release 3 (Cloud)

```
Price: $29-$99/MONTH
Throughput: 50-100 invoices/second
Monthly limit: 1,000-10,000 (depends on tier)
Concurrency: Unlimited
Cost per invoice: $0.03-$0.08 (depending on tier)
```

**Documented in:** `docs/DEVELOPER_GUIDE.md` (Release 3 section)

**Rule:** These prices are public commitments. Do not change without approval.

---

## Secrets & Security: Absolute

### NEVER COMMIT:

```
❌ API keys (Bridge, Wekoya, Google, Stripe)
❌ OAuth tokens (Google Drive, Gmail)
❌ Database credentials (passwords, connection strings)
❌ Invoice data (real customer documents)
❌ PDF binaries (test invoices, yes; real invoices, no)
❌ Email addresses (from real documents)
❌ Phone numbers (from real documents)
❌ Tax IDs (real customer tax IDs)
```

### How to prevent:

```bash
# Before commit:
git diff --cached | grep -i "key\|password\|secret\|token\|credentials"
# Should return: nothing

# Check .gitignore
cat .gitignore | grep "TECHNICAL_WORK_DOSSIER"
# Should exist

# Scan for secrets (optional)
pip install detect-secrets
detect-secrets scan --all-files
```

---

## For Next AI Agent

### On First Read

1. Read `docs/DEVELOPER_GUIDE.md` - Understand architecture
2. Read this file (AGENTS.md) - Understand rules
3. Check `TECHNICAL_WORK_DOSSIER.md` - See session status
4. Run tests: `python tests/test_batch_processing.py` - Verify system

### During Work

1. Update `docs/DEVELOPER_GUIDE.md` (commit it)
2. Update `TECHNICAL_WORK_DOSSIER.md` (don't commit)
3. Run test suite before every push
4. Test idempotency (3x same = same result)
5. No local accumulation (push per milestone)

### Before Each Commit

```
Checklist:
─────────
□ DEVELOPER_GUIDE.md updated (DO COMMIT)
□ TECHNICAL_WORK_DOSSIER.md updated (DO NOT COMMIT)
□ Tests passing (5/5)
□ No secrets (grep for key, password, token)
□ TECHNICAL_WORK_DOSSIER.md not staged (git status clean)
□ Meaningful commit message
└─ git push
```

### On Last Day

```
Final checklist:
────────────────
□ All changes committed
□ TECHNICAL_WORK_DOSSIER.md UPDATED (not committed)
□ DEVELOPER_GUIDE.md UPDATED (committed)
□ Tests passing
□ Next steps documented in dossier
□ Next agent can pick up and continue
```

---

## Violation Penalties

**What happens if you:**

```
❌ Commit TECHNICAL_WORK_DOSSIER.md
   → Must git reset HEAD TECHNICAL_WORK_DOSSIER.md
   → Amend commit to remove it
   → Force push (not ideal but necessary)

❌ Break idempotency
   → Tests fail
   → Must fix core logic
   → Regenerate test data
   → Re-commit

❌ Accumulate work locally
   → Risk losing changes
   → Can't review per-feature
   → Harder to debug

❌ Commit secrets
   → Security breach
   → Must rotate keys
   → Repo compromise
   → Very bad

❌ Change Release 1 schema
   → Breaks compatibility
   → Breaks Agensi listing
   → Must revert
```

---

## Summary: The Three Rules

### Rule 1: Never Commit TECHNICAL_WORK_DOSSIER.md

✅ Update it continuously  
❌ Never commit it  
✅ Next agent finds it, continues from there

### Rule 2: Always Update DEVELOPER_GUIDE.md

✅ Commit it every session  
✅ Update Release status  
✅ Document what changed  
❌ Never let it get stale

### Rule 3: Test Before Every Push

✅ Run `python tests/test_batch_processing.py`  
✅ All 5 tests must pass  
✅ Verify idempotency (3 runs = same)  
❌ Never push without passing tests

---

**These rules are non-negotiable. Future AI agents will follow them strictly.**

**Version:** 1.0.0  
**Last Updated:** 24 December 2026  
**Status:** Active enforcement
