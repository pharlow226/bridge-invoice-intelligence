#!/usr/bin/env python3
"""
Database Models for Release 3 (Cloud Edition)

SQLAlchemy models for:
- Users (authentication)
- Workspaces (multi-tenant)
- Subscriptions (billing)
- Invoices (validation records)
- API Keys (authentication)
"""

from datetime import datetime, timedelta
from sqlalchemy import Column, Integer, String, DateTime, Boolean, Float, JSON, ForeignKey, Enum
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship
import enum
import uuid

Base = declarative_base()


class User(Base):
    """User account"""

    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    email = Column(String(255), unique=True, nullable=False, index=True)
    name = Column(String(255))
    password_hash = Column(String(255))  # bcrypt hash
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    is_active = Column(Boolean, default=True)

    # Relationships
    workspaces = relationship("Workspace", back_populates="owner")
    api_keys = relationship("APIKey", back_populates="user")


class Workspace(Base):
    """Organization workspace (multi-tenant)"""

    __tablename__ = "workspaces"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    owner_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    name = Column(String(255), nullable=False)
    description = Column(String(1000))
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    owner = relationship("User", back_populates="workspaces")
    subscription = relationship("Subscription", uselist=False, back_populates="workspace")
    invoices = relationship("Invoice", back_populates="workspace")
    api_keys = relationship("APIKey", back_populates="workspace")


class SubscriptionTier(str, enum.Enum):
    """Subscription pricing tiers"""

    STARTER = "starter"  # $29/month, 1,000 invoices
    PRO = "pro"  # $59/month, 5,000 invoices
    ENTERPRISE = "enterprise"  # $99/month, 10,000+ invoices


class Subscription(Base):
    """Workspace subscription"""

    __tablename__ = "subscriptions"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    workspace_id = Column(String(36), ForeignKey("workspaces.id"), unique=True, nullable=False)
    tier = Column(Enum(SubscriptionTier), default=SubscriptionTier.STARTER)
    monthly_limit = Column(Integer)  # Invoices per month
    invoices_used = Column(Integer, default=0)
    stripe_subscription_id = Column(String(255))  # Stripe subscription ID
    billing_period_start = Column(DateTime)
    billing_period_end = Column(DateTime)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    workspace = relationship("Workspace", back_populates="subscription")

    @property
    def monthly_cost(self) -> float:
        """Get monthly cost in USD"""
        tier_pricing = {
            SubscriptionTier.STARTER: 29.0,
            SubscriptionTier.PRO: 59.0,
            SubscriptionTier.ENTERPRISE: 99.0,
        }
        return tier_pricing.get(self.tier, 29.0)

    def is_over_limit(self) -> bool:
        """Check if workspace exceeded monthly limit"""
        return self.invoices_used >= self.monthly_limit

    def reset_monthly_usage(self):
        """Reset usage for new billing period"""
        self.invoices_used = 0
        self.billing_period_start = datetime.utcnow()
        self.billing_period_end = datetime.utcnow() + timedelta(days=30)


class Invoice(Base):
    """Processed invoice"""

    __tablename__ = "invoices"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    workspace_id = Column(String(36), ForeignKey("workspaces.id"), nullable=False, index=True)

    # Invoice metadata
    supplier_name = Column(String(255))
    invoice_number = Column(String(255))
    invoice_hash = Column(String(64), unique=True)  # SHA-256 of PDF for deduplication

    # Validation results
    outcome = Column(String(50))  # 03_Processed, 04_Human_Review, 05_Failed
    findings = Column(JSON)  # List of finding codes
    arithmetic = Column(JSON)  # Arithmetic validation results
    reasons = Column(JSON)  # Routing reasons

    # Extracted data
    extracted_data = Column(JSON)  # Full 16-field JSON

    # Processing
    extraction_time_ms = Column(Integer)  # Claude extraction time
    validation_time_ms = Column(Integer)  # Validation engine time
    total_time_ms = Column(Integer)

    # Metadata
    source = Column(String(50))  # pdf, json, api
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    workspace = relationship("Workspace", back_populates="invoices")


class APIKey(Base):
    """API key for authentication"""

    __tablename__ = "api_keys"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    workspace_id = Column(String(36), ForeignKey("workspaces.id"), nullable=False)

    # Key
    key_hash = Column(String(255), unique=True, nullable=False, index=True)  # SHA-256
    key_prefix = Column(String(10))  # For display: "sk_live_xxxx..."

    # Metadata
    name = Column(String(255))
    is_active = Column(Boolean, default=True)
    last_used_at = Column(DateTime)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    user = relationship("User", back_populates="api_keys")
    workspace = relationship("Workspace", back_populates="api_keys")


class ActivityLog(Base):
    """Activity log for all actions"""

    __tablename__ = "activity_logs"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    workspace_id = Column(String(36), ForeignKey("workspaces.id"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)

    # Action
    action = Column(String(100), nullable=False)  # invoice_validated, invoice_paid, settings_changed
    resource_type = Column(String(50))  # invoice, user, subscription
    resource_id = Column(String(36))

    # Details
    details = Column(JSON)  # Additional context
    ip_address = Column(String(45))  # IPv4 or IPv6
    user_agent = Column(String(500))

    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, index=True)

    # Relationships
    workspace = relationship("Workspace")
    user = relationship("User")


class PasswordResetToken(Base):
    """Secure password reset tokens"""

    __tablename__ = "password_reset_tokens"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    token_hash = Column(String(255), unique=True, nullable=False)  # SHA-256(token)
    expires_at = Column(DateTime, nullable=False)  # 1 hour expiration
    used_at = Column(DateTime)  # When the token was used
    is_revoked = Column(Boolean, default=False)

    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    user = relationship("User")

    def is_valid(self) -> bool:
        """Check if token is still valid"""
        return (
            not self.is_revoked
            and self.used_at is None
            and self.expires_at > datetime.utcnow()
        )


class TeamMember(Base):
    """Team members in a workspace"""

    __tablename__ = "team_members"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    workspace_id = Column(String(36), ForeignKey("workspaces.id"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)

    # Role
    class Role(str, enum.Enum):
        OWNER = "owner"
        ADMIN = "admin"
        FINANCIAL_HEAD = "financial_head"
        ANALYST = "analyst"
        VIEWER = "viewer"

    role = Column(Enum(Role), default=Role.ANALYST)
    is_active = Column(Boolean, default=True)

    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    workspace = relationship("Workspace")
    user = relationship("User")


# Pricing configuration
PRICING = {
    SubscriptionTier.STARTER: {
        "monthly_cost": 29.0,
        "monthly_limit": 1000,
        "max_concurrent": 5,
        "features": ["PDF extraction", "Real-time validation", "Dashboard"],
    },
    SubscriptionTier.PRO: {
        "monthly_cost": 59.0,
        "monthly_limit": 5000,
        "max_concurrent": 25,
        "features": ["PDF extraction", "Real-time validation", "Dashboard", "Batch API", "Webhooks"],
    },
    SubscriptionTier.ENTERPRISE: {
        "monthly_cost": 99.0,
        "monthly_limit": 10000,
        "max_concurrent": 100,
        "features": [
            "PDF extraction",
            "Real-time validation",
            "Dashboard",
            "Batch API",
            "Webhooks",
            "Custom rules",
            "24/7 support",
        ],
    },
}
