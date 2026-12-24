# Phase 6.2: Standalone CLI and Commercial Distribution Skeleton

**Objective:** Create a command-line interface for the financial-core validation engine and prepare distribution packages (MCP, skill).

**Prerequisites:** Phase 6.1 complete (financial-core extraction)

---

## 1. Standalone CLI Tool

### Purpose
Allow users to validate invoices without running a FastAPI server or installing the full app.

### Installation
```bash
pip install automatrik-invoice-validation-cli
```

### Usage

**Single invoice validation:**
```bash
invoice-validate invoice.json
```

**Output (JSON):**
```json
{
  "outcome": "03_Processed",
  "findings": [...],
  "policy_route": "processed",
  "expenditure": null
}
```

**Batch validation:**
```bash
invoice-validate --batch *.json --format csv > results.csv
```

**Check only arithmetic:**
```bash
invoice-validate invoice.json --check-arithmetic-only
```

### Exit Codes
- `0`: Validation complete (any outcome)
- `1`: Invalid input or error
- `2`: Schema validation failed
- `3`: File not found

### File Structure

```
packages/invoice-cli/
├── __init__.py
├── cli.py                  # Argument parsing and main entry
├── reporter.py             # Output formatting (JSON, CSV, text)
├── batch_processor.py      # Batch operations
├── pyproject.toml          # CLI-specific metadata
└── tests/
    ├── test_cli_arguments.py
    ├── test_batch_processing.py
    └── test_output_formats.py
```

### Implementation Details

**cli.py:**
```python
import argparse
from financial_core import validate_extraction

def main():
    parser = argparse.ArgumentParser(
        description="Validate invoices using deterministic financial rules"
    )
    parser.add_argument("file", help="Invoice JSON file or glob pattern")
    parser.add_argument("--batch", action="store_true")
    parser.add_argument("--format", choices=["json", "csv", "text"], default="json")
    parser.add_argument("--check-arithmetic-only", action="store_true")
    args = parser.parse_args()
    # Implementation...
```

---

## 2. Local MCP Server Skeleton

### Purpose
Publish the validation engine as an MCP server for integration with Claude Desktop, Claude Code, and other compatible clients.

### Installation
```bash
pip install automatrik-invoice-mcp
```

### File Structure

```
packages/invoice-mcp/
├── __init__.py
├── server.py              # MCP server implementation
├── tools.py               # Tool definitions
├── transport.py           # Stdio transport setup
├── pyproject.toml
└── tests/
    ├── test_mcp_tools.py
    └── test_server_discovery.py
```

### MCP Tools

**validate_invoice** (paid)
```
Input: invoice JSON object
Output: validation result with findings and routing
```

**validate_batch** (paid)
```
Input: array of invoices
Output: batch results with summary statistics
```

**check_duplicate** (paid)
```
Input: invoice and history array
Output: duplicate detection results
```

**check_arithmetic** (free)
```
Input: invoice line items and totals
Output: arithmetic verification results
```

**generate_report** (paid)
```
Input: validation results
Output: formatted report (JSON/CSV)
```

**get_usage_summary** (free)
```
Input: session ID or time range
Output: local processing statistics
```

### Configuration

MCP server accepts environment variables:
- `INVOICE_VALIDATION_MODE`: "free_only" | "paid_enabled" (default)
- `INVOICE_POLICY`: "review" | "allow_demo"
- `MAX_INVOICE_SIZE`: 10000000 (bytes)
- `MAX_LINE_ITEMS`: 500

---

## 3. Agent Skill Package

### Purpose
Distribute the validation engine as a Claude agent skill through Agensi marketplace.

### Agensi Requirements
- ZIP archive, max 50 MB
- SKILL.md at root with YAML frontmatter
- Markdown documentation
- Supporting assets
- Example invoices (valid, invalid, edge cases)

### File Structure

```
skill-archive/
├── SKILL.md              # Skill manifest and instructions
├── README.md             # User-facing documentation
├── INSTALL.md            # Installation guide
├── EXAMPLES.md           # Sample workflows
├── examples/
│   ├── valid_invoice.json
│   ├── invalid_invoice.json
│   ├── multiple_tax_invoice.json
│   └── edge_cases/
├── resources/
│   ├── schema.json       # Extraction contract
│   └── findings_guide.md # Finding types and meanings
├── lib/
│   ├── financial_core/   # Packaged module
│   └── requirements.txt  # Dependencies
└── cli.py               # Entrypoint script
```

### SKILL.md Example

```yaml
---
name: Invoice Financial Validator
description: Deterministic financial validation for extracted invoices
keywords: [invoice, validation, accounting, finance]
author: Automatrik Solutions
version: 0.1.0
---

# Invoice Financial Validator

Validates extracted invoice data using deterministic Decimal arithmetic and policy rules.

## Usage

```
@validate_invoice(invoice_data)
```

## Instructions for AI agents...
```

---

## 4. Implementation Order

**Step 1:** Extract financial-core (Phase 6.1) ✓

**Step 2:** Create invoice-cli
- Argument parser
- JSON input validation
- Output formatters (JSON, CSV, text)
- Batch processor
- Tests for each component

**Step 3:** Create invoice-mcp
- MCP server initialization
- Tool definitions
- Input validation
- Output schemas
- Stdio transport

**Step 4:** Create agent skill ZIP
- Gather documentation
- Package financial_core
- Create example invoices
- Assemble SKILL.md
- Test archive integrity

---

## 5. Distribution Channels

| Channel | Package | Installation | Target |
|---------|---------|--------------|--------|
| PyPI (CLI) | automatrik-invoice-validation-cli | `pip install` | Developers, automation |
| PyPI (MCP) | automatrik-invoice-mcp | `pip install` + Claude Desktop config | MCP clients |
| Agensi | Invoice Financial Validator | Skill install | Claude agents, non-tech users |
| Local | packages/invoice-cli | `pip install -e` | Development |

---

## 6. Testing Strategy

Each package includes:
- Unit tests for core functions
- Integration tests with financial_core
- Output format validation
- Error handling verification
- Example invoice regression tests

**Run all tests:**
```bash
pytest packages/invoice-cli/tests packages/invoice-mcp/tests -v
```

---

## 7. Documentation Requirements

- README.md for each package
- API documentation (docstrings)
- Installation guide
- Usage examples
- Troubleshooting guide
- Schema documentation

---

## 8. Success Criteria

✓ CLI tool validates invoices without FastAPI  
✓ MCP server publishes to official registry  
✓ Agent skill installs on Agensi  
✓ All packages pass regression tests  
✓ Documentation is complete and accurate  
✓ Zero production credentials exposed  

---

## Estimated Effort

- Invoice CLI: 4-6 hours
- MCP server: 6-8 hours
- Agent skill packaging: 2-3 hours
- Documentation: 3-4 hours
- Testing and cleanup: 3-4 hours

**Total Phase 6.2:** 18-25 hours

