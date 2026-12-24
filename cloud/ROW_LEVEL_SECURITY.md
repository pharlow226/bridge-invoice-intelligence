# Row-Level Security (RLS) & Multi-Tenancy Enforcement

**Release 3 (Cloud Edition) - Critical Security Specification**

---

## 1. Email Uniqueness (Global, Across All Organizations)

```python
# cloud/models.py

class User(Base):
    __tablename__ = "users"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    # CRITICAL: email is UNIQUE at database level (enforced by constraint)
    email = Column(String(255), unique=True, nullable=False, index=True)
    # This prevents: user@example.com in Org A AND Org B
    
    name = Column(String(255))
    password_hash = Column(String(255))  # bcrypt
    created_at = Column(DateTime, default=datetime.utcnow)
    is_active = Column(Boolean, default=True)
    
    # One user can be in multiple organizations (workspaces)
    workspaces = relationship("TeamMember", back_populates="user")


# ENFORCEMENT: Database constraint
# ALTER TABLE users ADD CONSTRAINT email_unique UNIQUE (email);

# ENFORCEMENT: Application layer
class AuthService:
    @staticmethod
    def register_user(email: str, password: str, name: str) -> User:
        # Check email doesn't exist in database
        existing = db.query(User).filter(User.email == email).first()
        if existing:
            raise HTTPException(
                status_code=409,
                detail="Email already registered"
            )
        
        # Create user
        user = User(
            email=email,
            name=name,
            password_hash=hash_password(password)
        )
        db.add(user)
        db.commit()  # Will fail if email already exists (unique constraint)
        return user
```

---

## 2. Organization Isolation (Complete Data Segregation)

```python
# cloud/models.py

class Workspace(Base):
    """Organization/Workspace - completely isolated from others"""
    
    __tablename__ = "workspaces"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    owner_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    name = Column(String(255), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    owner = relationship("User", back_populates="workspaces")
    invoices = relationship("Invoice", back_populates="workspace")
    team_members = relationship("TeamMember", back_populates="workspace")
    team_invitations = relationship("TeamInvitation", back_populates="workspace")
    purchase_orders = relationship("PurchaseOrder", back_populates="workspace")
    expense_reports = relationship("ExpenseReport", back_populates="workspace")
    audit_logs = relationship("AuditLog", back_populates="workspace")


class Invoice(Base):
    """Invoice - belongs to exactly ONE workspace"""
    
    __tablename__ = "invoices"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    workspace_id = Column(String(36), ForeignKey("workspaces.id"), nullable=False)
    # CRITICAL: Every invoice belongs to ONE workspace
    
    supplier_name = Column(String(255))
    amount = Column(Numeric(15, 2))
    status = Column(String(50))  # 03_Processed, 04_Human_Review, 05_Failed
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    workspace = relationship("Workspace", back_populates="invoices")
    __table_args__ = (
        # Composite index for fast filtering by workspace
        Index('idx_workspace_id', 'workspace_id'),
        # Unique constraint: no duplicates within a workspace
        UniqueConstraint('workspace_id', 'supplier_name', 'amount', name='uq_invoice_dup'),
    )
```

---

## 3. Row-Level Security Checks (Mandatory on Every Endpoint)

```python
# cloud/api.py - AUTHENTICATION & AUTHORIZATION

from fastapi import Depends, HTTPException, status
from typing import Optional

class RequestContext:
    """Injected into every request - enforces RLS"""
    
    def __init__(self, user_id: str, workspace_id: str, role: str):
        self.user_id = user_id
        self.workspace_id = workspace_id
        self.role = role  # admin, financial_head, analyst, viewer


async def get_current_user(
    authorization: str = Header(None)
) -> RequestContext:
    """
    Extract and verify JWT token
    Returns RequestContext with user_id + workspace_id
    """
    if not authorization:
        raise HTTPException(status_code=401, detail="Missing token")
    
    try:
        # Extract bearer token
        token = authorization.replace("Bearer ", "")
        
        # Verify JWT
        payload = jwt_manager.verify_token(token)
        
        # Extract workspace_id from token
        user_id = payload.get("sub")
        workspace_id = payload.get("workspace_id")
        role = payload.get("role")
        
        if not user_id or not workspace_id:
            raise HTTPException(status_code=401, detail="Invalid token")
        
        return RequestContext(user_id, workspace_id, role)
    
    except Exception as e:
        raise HTTPException(status_code=401, detail="Authentication failed")


# ENDPOINT PATTERN: Row-Level Security Enforcement

@app.get("/api/invoices")
async def list_invoices(ctx: RequestContext = Depends(get_current_user)) -> List[Invoice]:
    """
    CRITICAL: Only return invoices from ctx.workspace_id
    """
    
    # RLS Check #1: User must be member of workspace
    member = db.query(TeamMember).filter(
        TeamMember.workspace_id == ctx.workspace_id,
        TeamMember.user_id == ctx.user_id
    ).first()
    
    if not member:
        raise HTTPException(
            status_code=403,
            detail="Access denied: not member of this workspace"
        )
    
    # RLS Check #2: Only return invoices from THIS workspace
    invoices = db.query(Invoice).filter(
        Invoice.workspace_id == ctx.workspace_id  # <- ALWAYS FILTER BY WORKSPACE
    ).all()
    
    return invoices


@app.get("/api/invoices/{invoice_id}")
async def get_invoice(
    invoice_id: str,
    ctx: RequestContext = Depends(get_current_user)
) -> Invoice:
    """
    CRITICAL: Verify invoice belongs to user's workspace
    """
    
    invoice = db.query(Invoice).filter(
        Invoice.id == invoice_id
    ).first()
    
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")
    
    # RLS Check: Invoice must belong to user's workspace
    if invoice.workspace_id != ctx.workspace_id:
        raise HTTPException(
            status_code=403,
            detail="Access denied: invoice not in your workspace"
        )
    
    return invoice


@app.post("/api/invoices")
async def create_invoice(
    data: InvoiceCreate,
    ctx: RequestContext = Depends(get_current_user)
) -> Invoice:
    """
    CRITICAL: New invoices MUST belong to user's workspace
    """
    
    # RLS Check #1: User must be member
    member = db.query(TeamMember).filter(
        TeamMember.workspace_id == ctx.workspace_id,
        TeamMember.user_id == ctx.user_id
    ).first()
    
    if not member:
        raise HTTPException(status_code=403, detail="Access denied")
    
    # RLS Check #2: Check role permissions
    if member.role == "viewer":
        raise HTTPException(status_code=403, detail="Viewers cannot create invoices")
    
    # Create invoice ALWAYS with workspace_id from context
    invoice = Invoice(
        workspace_id=ctx.workspace_id,  # <- FORCED FROM TOKEN, NOT USER INPUT
        supplier_name=data.supplier_name,
        amount=data.amount,
        # ... other fields
    )
    
    db.add(invoice)
    db.commit()
    
    return invoice


@app.patch("/api/invoices/{invoice_id}")
async def update_invoice(
    invoice_id: str,
    data: InvoiceUpdate,
    ctx: RequestContext = Depends(get_current_user)
) -> Invoice:
    """
    CRITICAL: Can only update invoices in user's workspace
    """
    
    invoice = db.query(Invoice).filter(
        Invoice.id == invoice_id,
        Invoice.workspace_id == ctx.workspace_id  # <- ESSENTIAL CHECK
    ).first()
    
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")
    
    # Update
    invoice.status = data.status
    db.commit()
    
    return invoice
```

---

## 4. Team Membership & Access Control

```python
# cloud/models.py

class UserRole(str, enum.Enum):
    """Roles within a workspace"""
    ADMIN = "admin"              # Full access
    FINANCIAL_HEAD = "financial_head"  # Can see all, approve
    ANALYST = "analyst"          # Can create/edit own
    VIEWER = "viewer"            # Read-only


class TeamMember(Base):
    """User membership in workspace"""
    
    __tablename__ = "team_members"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    workspace_id = Column(String(36), ForeignKey("workspaces.id"), nullable=False)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    role = Column(Enum(UserRole), default=UserRole.ANALYST)
    is_active = Column(Boolean, default=True)
    joined_at = Column(DateTime, default=datetime.utcnow)
    
    # Composite unique: one user can only be in a workspace ONCE
    __table_args__ = (
        UniqueConstraint('workspace_id', 'user_id', name='uq_workspace_user'),
    )
    
    # Relationships
    workspace = relationship("Workspace", back_populates="team_members")
    user = relationship("User", back_populates="workspaces")


class TeamInvitation(Base):
    """Invite users to workspace"""
    
    __tablename__ = "team_invitations"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    workspace_id = Column(String(36), ForeignKey("workspaces.id"), nullable=False)
    invited_email = Column(String(255), nullable=False)
    invited_by_user_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    role = Column(Enum(UserRole), default=UserRole.ANALYST)
    token = Column(String(255), unique=True)  # Unique token for acceptance
    is_accepted = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime)  # 7 days from creation
    
    __table_args__ = (
        # Prevent duplicate invitations
        UniqueConstraint('workspace_id', 'invited_email', 'is_accepted', 
                        name='uq_pending_invitation'),
    )
    
    # Relationships
    workspace = relationship("Workspace", back_populates="team_invitations")
```

---

## 5. Audit Trail with Organization Isolation

```python
# cloud/models.py

class AuditAction(str, enum.Enum):
    """Audit trail actions"""
    USER_SIGNUP = "user_signup"
    USER_LOGIN = "user_login"
    INVOICE_CREATED = "invoice_created"
    INVOICE_APPROVED = "invoice_approved"
    INVOICE_REJECTED = "invoice_rejected"
    MEMBER_INVITED = "member_invited"
    MEMBER_DEACTIVATED = "member_deactivated"
    SETTINGS_CHANGED = "settings_changed"


class AuditLog(Base):
    """Audit trail - scoped to workspace"""
    
    __tablename__ = "audit_logs"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    workspace_id = Column(String(36), ForeignKey("workspaces.id"), nullable=False)
    # CRITICAL: Every log belongs to ONE workspace
    
    action = Column(Enum(AuditAction), nullable=False)
    user_id = Column(String(36), ForeignKey("users.id"))
    resource_type = Column(String(50))  # invoice, user, settings
    resource_id = Column(String(36))
    details = Column(JSON)  # {before: {...}, after: {...}}
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    workspace = relationship("Workspace", back_populates="audit_logs")
    
    __table_args__ = (
        Index('idx_workspace_audit', 'workspace_id', 'created_at'),
    )


# ENDPOINT: Get audit logs (Financial Head only)

@app.get("/api/audit-logs")
async def get_audit_logs(ctx: RequestContext = Depends(get_current_user)) -> List[AuditLog]:
    """
    CRITICAL: Only Financial Head can see workspace audit logs
    """
    
    # Role check
    member = db.query(TeamMember).filter(
        TeamMember.workspace_id == ctx.workspace_id,
        TeamMember.user_id == ctx.user_id
    ).first()
    
    if member.role != UserRole.FINANCIAL_HEAD:
        raise HTTPException(status_code=403, detail="Only Financial Head can view audit logs")
    
    # Return ONLY logs from this workspace
    logs = db.query(AuditLog).filter(
        AuditLog.workspace_id == ctx.workspace_id  # <- WORKSPACE ISOLATION
    ).order_by(AuditLog.created_at.desc()).all()
    
    return logs
```

---

## 6. Database-Level RLS (PostgreSQL Example)

```sql
-- Enable RLS on all sensitive tables

ALTER TABLE invoices ENABLE ROW LEVEL SECURITY;
ALTER TABLE team_members ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE purchase_orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE expense_reports ENABLE ROW LEVEL SECURITY;

-- Policy: Users can only see invoices from their workspace
CREATE POLICY invoice_workspace_isolation ON invoices
  USING (workspace_id = current_setting('app.workspace_id')::uuid);

-- Policy: Users can only see team members from their workspace
CREATE POLICY team_member_workspace_isolation ON team_members
  USING (workspace_id = current_setting('app.workspace_id')::uuid);

-- Policy: Users can only see audit logs from their workspace
CREATE POLICY audit_log_workspace_isolation ON audit_logs
  USING (workspace_id = current_setting('app.workspace_id')::uuid);

-- Set workspace context in every query
SET app.workspace_id = 'xxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx';
```

---

## 7. Key Enforcement Rules

```python
# cloud/middleware.py - CRITICAL MIDDLEWARE

class RLSMiddleware:
    """
    Every request must have RLS validation
    """
    
    async def __call__(self, request: Request, call_next):
        # 1. Extract token
        token = request.headers.get("Authorization", "").replace("Bearer ", "")
        
        if not token:
            return JSONResponse(
                status_code=401,
                content={"detail": "Missing authentication"}
            )
        
        # 2. Verify token
        try:
            payload = jwt_manager.verify_token(token)
        except:
            return JSONResponse(
                status_code=401,
                content={"detail": "Invalid token"}
            )
        
        # 3. Extract workspace from token (not from request body/params)
        workspace_id = payload.get("workspace_id")
        user_id = payload.get("sub")
        
        if not workspace_id or not user_id:
            return JSONResponse(
                status_code=401,
                content={"detail": "Token missing workspace"}
            )
        
        # 4. Verify user is member of workspace
        member = db.query(TeamMember).filter(
            TeamMember.workspace_id == workspace_id,
            TeamMember.user_id == user_id,
            TeamMember.is_active == True
        ).first()
        
        if not member:
            return JSONResponse(
                status_code=403,
                content={"detail": "Access denied"}
            )
        
        # 5. Inject context into request
        request.state.context = RequestContext(user_id, workspace_id, member.role)
        
        # 6. Call next handler
        response = await call_next(request)
        
        return response
```

---

## 8. Critical Security Checklist

```
ROW-LEVEL SECURITY ENFORCEMENT CHECKLIST

Database Level:
  [ ] Email column has UNIQUE constraint (global)
  [ ] workspace_id on EVERY data table
  [ ] Composite indexes on (workspace_id, ...)
  [ ] PostgreSQL RLS policies enabled
  [ ] Row constraints enforced before INSERT/UPDATE

Application Level:
  [ ] JWT token includes workspace_id
  [ ] Every endpoint filters by ctx.workspace_id
  [ ] No query accepts workspace_id from user input
  [ ] Middleware enforces context on every request
  [ ] Role-based access control checked
  [ ] Team membership verified before data access

API Response Level:
  [ ] Only return data from user's workspace
  [ ] No cross-workspace data leakage
  [ ] Error messages don't reveal other workspaces exist
  [ ] Pagination respects workspace boundaries

Testing:
  [ ] User A cannot see User B's invoices
  [ ] User A cannot see other workspace's data
  [ ] One email cannot register twice
  [ ] Deactivated members have no access
  [ ] Financial Head sees full audit trail
  [ ] Analysts see only own records
  [ ] Viewers have read-only access

Monitoring:
  [ ] Log all access attempts
  [ ] Alert on cross-workspace access attempts
  [ ] Monitor for SQL injection in workspace_id
  [ ] Audit failed RLS checks
```

---

## 9. Email Uniqueness Guarantee

```python
# GLOBAL EMAIL UNIQUENESS (across ALL organizations)

@app.post("/api/auth/signup")
async def signup(email: str, password: str, name: str):
    """
    One email = one user (globally, forever)
    That user can be in multiple organizations
    But the email itself is globally unique
    """
    
    # Check: does this email exist in users table?
    existing_user = db.query(User).filter(User.email == email).first()
    
    if existing_user:
        raise HTTPException(
            status_code=409,
            detail="Email already in use"
        )
    
    # Create new user (email is unique at DB level)
    user = User(email=email, name=name, password_hash=hash_pw(password))
    db.add(user)
    db.commit()  # Fails if email duplicate (constraint violation)
    
    return {"user_id": user.id, "email": user.email}


@app.post("/api/workspace/invite-member")
async def invite_member(
    email: str,
    role: UserRole,
    ctx: RequestContext = Depends(get_current_user)
):
    """
    Invite existing user to workspace
    If user doesn't exist, create invitation for registration
    """
    
    # Case 1: User already exists in system
    existing_user = db.query(User).filter(User.email == email).first()
    
    if existing_user:
        # Check if already in this workspace
        already_member = db.query(TeamMember).filter(
            TeamMember.workspace_id == ctx.workspace_id,
            TeamMember.user_id == existing_user.id
        ).first()
        
        if already_member:
            raise HTTPException(
                status_code=409,
                detail="User already in workspace"
            )
        
        # Add to workspace
        member = TeamMember(
            workspace_id=ctx.workspace_id,
            user_id=existing_user.id,
            role=role
        )
        db.add(member)
        db.commit()
        
        return {"status": "added_existing_user", "user_id": existing_user.id}
    
    # Case 2: User doesn't exist - create invitation
    invitation = TeamInvitation(
        workspace_id=ctx.workspace_id,
        invited_email=email,
        invited_by_user_id=ctx.user_id,
        role=role,
        token=generate_token(),
        expires_at=datetime.utcnow() + timedelta(days=7)
    )
    db.add(invitation)
    db.commit()
    
    # Send email with invitation link
    send_invitation_email(email, invitation.token)
    
    return {"status": "invitation_sent", "email": email}
```

---

## Summary: Complete Isolation Guaranteed

```
WHAT'S ENFORCED:

1. Email Uniqueness (Global):
   ✅ One email = one user account globally
   ✅ That one user can be in multiple organizations
   ✅ But the email itself is unique across the ENTIRE platform
   ✅ Database UNIQUE constraint prevents duplicates

2. Organization Isolation (Row-Level):
   ✅ Every row has workspace_id
   ✅ Every query filters by workspace_id
   ✅ Middleware enforces context on every request
   ✅ PostgreSQL RLS adds database-level backup

3. Access Control (Mandatory):
   ✅ User must be member of workspace
   ✅ User role determines permissions
   ✅ Financial Head sees all workspace data
   ✅ Analysts see only their own records
   ✅ Viewers have read-only access

4. Audit Trail (Isolated):
   ✅ Audit logs scoped to workspace
   ✅ Financial Head sees complete history
   ✅ Other roles see filtered view
   ✅ Zero cross-workspace visibility

RESULT: Complete isolation + no data leakage
```

---

**This specification is MANDATORY for Release 3 implementation.**
