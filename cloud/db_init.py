#!/usr/bin/env python3
"""
Initialize Release 3 Cloud Database

Creates SQLite database with all tables:
- users (email unique, global constraint)
- workspaces (organization isolation)
- subscriptions (Starter/Pro/Enterprise tiers, pricing from DB)
- invoices (validation records)
- api_keys (API authentication)
- audit_logs (audit trail with timestamps, user IDs)
- password_reset_tokens (forgot password flow with JWT)
- team_members (team collaboration with roles)
"""

import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from models import Base, User, Workspace, Subscription, SubscriptionTier
from datetime import datetime, timedelta
import uuid

def init_database(db_path: str = "cloud.db"):
    """Initialize SQLite database"""

    # Create database
    db_url = f"sqlite:///{db_path}"
    engine = create_engine(db_url, echo=False)

    # Create all tables
    Base.metadata.create_all(engine)

    print(f"[OK] Database initialized: {db_path}")
    print(f"\nTables created:")
    print("  [+] users (global email uniqueness)")
    print("  [+] workspaces (multi-tenant isolation)")
    print("  [+] subscriptions (billing tiers)")
    print("  [+] invoices (validation records)")
    print("  [+] api_keys (API authentication)")
    print("  [+] audit_logs (audit trail)")
    print("  [+] password_reset_tokens (forgot password)")
    print("  [+] team_members (team collaboration)")

    return engine

def add_sample_data(engine):
    """Add sample data for testing"""
    Session = sessionmaker(bind=engine)
    session = Session()

    try:
        # Create sample user
        user = User(
            id=str(uuid.uuid4()),
            email="admin@automatrik.local",
            name="Admin User",
            is_active=True,
            created_at=datetime.utcnow(),
        )
        session.add(user)

        # Create sample workspace
        workspace = Workspace(
            id=str(uuid.uuid4()),
            owner_id=user.id,
            name="Demo Workspace",
            description="Sample workspace for testing",
            created_at=datetime.utcnow(),
        )
        session.add(workspace)

        # Create sample subscription
        subscription = Subscription(
            id=str(uuid.uuid4()),
            workspace_id=workspace.id,
            tier=SubscriptionTier.STARTER,
            monthly_limit=1000,
            is_active=True,
            billing_period_start=datetime.utcnow(),
            billing_period_end=datetime.utcnow() + timedelta(days=30),
        )
        session.add(subscription)

        session.commit()

        print(f"\n[OK] Sample data added:")
        print(f"  User: {user.email}")
        print(f"  Workspace: {workspace.name}")
        print(f"  Subscription: {subscription.tier.value} (${subscription.monthly_cost}/month)")

    except Exception as e:
        session.rollback()
        print(f"[ERROR] Error adding sample data: {e}")
    finally:
        session.close()

if __name__ == "__main__":
    # Initialize
    db_path = "cloud.db"
    engine = init_database(db_path)

    # Add sample data
    add_sample_data(engine)

    print(f"\n[READY] Release 3 database initialized!")
    print(f"   Database: {os.path.abspath(db_path)}")
    print(f"   Run: python cloud/db_init.py")
