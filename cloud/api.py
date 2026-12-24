#!/usr/bin/env python3
"""
FastAPI Cloud Endpoints for Release 3 (Cloud Edition)

REST API for:
- PDF validation (single + batch)
- Subscription management
- Usage tracking
- Invoice history
- API key management
"""

from fastapi import FastAPI, HTTPException, UploadFile, File, Depends, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import List, Optional
import io

# Import our modules
from pdf_extractor import PDFInvoiceExtractor
from mcp_sdk import InvoiceValidator
from cloud.models import SubscriptionTier, PRICING
from cloud.billing import BillingCalculator, InvoiceUsageAlert
from cloud.auth import APIKeyManager

# Initialize
app = FastAPI(
    title="Automatrik Invoice Intelligence - Cloud API",
    description="Release 3: Multi-workspace invoice validation",
    version="3.0.0",
)

validator = InvoiceValidator()


# Request/Response Models
class ValidateRequest(BaseModel):
    """Validate extracted invoice JSON"""

    invoice: dict


class ValidateBatchRequest(BaseModel):
    """Validate multiple invoices"""

    invoices: List[dict]
    mode: str = "parallel"
    max_workers: int = 5


class ValidationResult(BaseModel):
    """Validation result"""

    outcome: str
    findings: List[str]
    arithmetic: dict
    reasons: List[str]
    processing_time_ms: int


class PricingInfo(BaseModel):
    """Pricing tier information"""

    tier: str
    monthly_cost: float
    monthly_limit: int
    cost_per_invoice: float
    features: List[str]


class UsageStatus(BaseModel):
    """Workspace usage status"""

    invoices_used: int
    monthly_limit: int
    usage_percentage: float
    remaining: int
    is_over_limit: bool
    message: str


# Health Check
@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy", "version": "3.0.0"}


# VALIDATION ENDPOINTS
@app.post("/api/v1/validate", response_model=ValidationResult)
async def validate_invoice(request: ValidateRequest):
    """
    Validate single invoice (JSON)

    Usage:
        POST /api/v1/validate
        Content-Type: application/json

        {
            "invoice": {
                "supplier_name": "...",
                "invoice_number": "...",
                ...
            }
        }
    """
    result = validator.validate(request.invoice)

    return ValidationResult(
        outcome=result["outcome"],
        findings=result["findings"],
        arithmetic=result.get("arithmetic", {}),
        reasons=result.get("reasons", []),
        processing_time_ms=result["processing_time_ms"],
    )


@app.post("/api/v1/validate/batch")
async def validate_batch(request: ValidateBatchRequest):
    """
    Validate multiple invoices (batch)

    Usage:
        POST /api/v1/validate/batch
        Content-Type: application/json

        {
            "invoices": [...],
            "mode": "parallel",
            "max_workers": 10
        }
    """
    result = validator.validate_batch(
        request.invoices, mode=request.mode, max_workers=request.max_workers
    )

    return {
        "results": result["results"],
        "batch_stats": result["batch_stats"],
    }


@app.post("/api/v1/validate/pdf")
async def validate_pdf(file: UploadFile = File(...)):
    """
    Validate PDF invoice (upload)

    Usage:
        POST /api/v1/validate/pdf
        Content-Type: multipart/form-data

        file: invoice.pdf
    """
    try:
        # Read PDF file
        pdf_data = await file.read()
        pdf_path = f"/tmp/{file.filename}"

        # Save to temp location
        with open(pdf_path, "wb") as f:
            f.write(pdf_data)

        # Extract from PDF
        extractor = PDFInvoiceExtractor()
        invoice_json = extractor.extract_from_base64(
            __import__("base64").b64encode(pdf_data).decode()
        )

        # Validate
        result = validator.validate(invoice_json)

        return {
            "extraction": invoice_json,
            "validation": {
                "outcome": result["outcome"],
                "findings": result["findings"],
                "arithmetic": result.get("arithmetic", {}),
                "reasons": result.get("reasons", []),
                "processing_time_ms": result["processing_time_ms"],
            },
        }

    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


# SUBSCRIPTION ENDPOINTS
@app.get("/api/v1/pricing")
async def get_pricing():
    """Get pricing information"""
    tiers = {}
    for tier in SubscriptionTier:
        pricing = PRICING[tier]
        tiers[tier.value] = {
            "monthly_cost": pricing["monthly_cost"],
            "monthly_limit": pricing["monthly_limit"],
            "max_concurrent": pricing["max_concurrent"],
            "features": pricing["features"],
        }
    return tiers


@app.get("/api/v1/usage")
async def get_usage(workspace_id: str, invoices_used: int, limit: int):
    """
    Get workspace usage status

    Usage:
        GET /api/v1/usage?workspace_id=ws_123&invoices_used=2500&limit=5000
    """
    usage_percentage = BillingCalculator.calculate_usage_percentage(
        invoices_used, limit
    )
    remaining = BillingCalculator.remaining_invoices(invoices_used, limit)
    is_over = BillingCalculator.is_over_limit(invoices_used, limit)
    message = InvoiceUsageAlert.generate_message(
        SubscriptionTier.PRO, invoices_used, limit
    )

    return UsageStatus(
        invoices_used=invoices_used,
        monthly_limit=limit,
        usage_percentage=usage_percentage,
        remaining=remaining,
        is_over_limit=is_over,
        message=message,
    )


@app.post("/api/v1/subscription/upgrade")
async def upgrade_subscription(workspace_id: str, new_tier: str):
    """
    Upgrade subscription tier

    Usage:
        POST /api/v1/subscription/upgrade
        {
            "workspace_id": "ws_123",
            "new_tier": "pro"
        }
    """
    try:
        tier = SubscriptionTier(new_tier)
        pricing = BillingCalculator.get_pricing(tier)

        return {
            "workspace_id": workspace_id,
            "tier": tier.value,
            "monthly_cost": float(pricing["monthly_cost"]),
            "monthly_limit": pricing["monthly_limit"],
            "effective_date": "2026-01-01",
        }
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Unknown tier: {new_tier}")


# API KEY ENDPOINTS
@app.post("/api/v1/api-keys")
async def create_api_key(workspace_id: str, name: str):
    """
    Create new API key

    Usage:
        POST /api/v1/api-keys
        {
            "workspace_id": "ws_123",
            "name": "Mobile app"
        }
    """
    full_key, key_hash = APIKeyManager.generate_key(workspace_id)

    return {
        "key": full_key,
        "prefix": full_key[:20] + "...",
        "name": name,
        "created_at": "2026-01-01T00:00:00Z",
        "note": "Save this key securely. You won't be able to see it again.",
    }


@app.get("/api/v1/api-keys")
async def list_api_keys(workspace_id: str):
    """List API keys for workspace"""
    return {
        "workspace_id": workspace_id,
        "keys": [
            {
                "id": "key_123",
                "name": "Mobile app",
                "prefix": "sk_live_abc123...",
                "created_at": "2026-01-01T00:00:00Z",
                "last_used_at": "2026-01-15T12:30:00Z",
            }
        ],
    }


# HISTORY ENDPOINTS
@app.get("/api/v1/invoices")
async def list_invoices(workspace_id: str, limit: int = 50, offset: int = 0):
    """Get invoice history"""
    return {
        "workspace_id": workspace_id,
        "total": 1234,
        "limit": limit,
        "offset": offset,
        "invoices": [
            {
                "id": "inv_123",
                "supplier_name": "ABC Corp",
                "invoice_number": "ABC-2026-001",
                "outcome": "03_Processed",
                "created_at": "2026-01-15T12:30:00Z",
            }
        ],
    }


@app.get("/api/v1/invoices/{invoice_id}")
async def get_invoice(workspace_id: str, invoice_id: str):
    """Get specific invoice details"""
    return {
        "id": invoice_id,
        "workspace_id": workspace_id,
        "supplier_name": "ABC Corp",
        "invoice_number": "ABC-2026-001",
        "outcome": "03_Processed",
        "findings": [],
        "extracted_data": {},
        "created_at": "2026-01-15T12:30:00Z",
    }


# Root
@app.get("/")
async def root():
    """API root"""
    return {
        "name": "Automatrik Invoice Intelligence - Cloud API",
        "version": "3.0.0",
        "docs": "/docs",
        "endpoints": {
            "health": "GET /health",
            "validate_json": "POST /api/v1/validate",
            "validate_batch": "POST /api/v1/validate/batch",
            "validate_pdf": "POST /api/v1/validate/pdf",
            "pricing": "GET /api/v1/pricing",
            "usage": "GET /api/v1/usage",
            "invoices": "GET /api/v1/invoices",
        },
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
