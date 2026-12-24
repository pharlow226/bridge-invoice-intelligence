# Authentication & Team Management - Next.js Dashboard

Production-grade authentication and team management system for Automatrik Release 3.

## Overview

```
AUTHENTICATION FLOW:
  Login Page → Dashboard (Protected)
  Sign Up → Email Verification → Dashboard
  Password Reset → Email Link → Reset Form

TEAM MANAGEMENT:
  Admin invites team members (email)
  → Transactional email sent
  → Recipient clicks link
  → Sign up / Accept invite
  → Added to workspace
  → Admin can edit/deactivate/resend
```

## 1. Database Schema (cloud/models.py)

Add to existing User model:

```python
class User(Base):
    __tablename__ = "users"
    
    id = Column(String(36), primary_key=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(String(255))  # bcrypt
    name = Column(String(255))
    is_active = Column(Boolean, default=True)
    email_verified = Column(Boolean, default=False)
    email_verified_at = Column(DateTime)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    team_memberships = relationship("TeamMember", back_populates="user")
    invitations_sent = relationship("TeamInvitation", back_populates="invited_by")


class TeamMember(Base):
    __tablename__ = "team_members"
    
    id = Column(String(36), primary_key=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    workspace_id = Column(String(36), ForeignKey("workspaces.id"), nullable=False)
    
    # Role: admin, financial_head, analyst, viewer
    role = Column(String(50), nullable=False)
    is_active = Column(Boolean, default=True)
    
    joined_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, onupdate=datetime.utcnow)
    
    # Relationships
    user = relationship("User", back_populates="team_memberships")
    workspace = relationship("Workspace")


class TeamInvitation(Base):
    __tablename__ = "team_invitations"
    
    id = Column(String(36), primary_key=True)
    workspace_id = Column(String(36), ForeignKey("workspaces.id"), nullable=False)
    invited_by_user_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    
    invited_email = Column(String(255), nullable=False)
    role = Column(String(50), nullable=False)
    
    # Status: pending, accepted, expired, rejected
    status = Column(String(50), default="pending")
    
    created_at = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime)
    accepted_at = Column(DateTime)
    
    resent_count = Column(Integer, default=0)
    last_sent_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    invited_by = relationship("User", back_populates="invitations_sent")
    workspace = relationship("Workspace")
```

## 2. Authentication Pages (Next.js App)

### Login Page (`app/auth/login/page.tsx`)

```tsx
"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export default function LoginPage() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const router = useRouter();

  async function handleLogin(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setLoading(true);

    try {
      const response = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
      });

      if (!response.ok) {
        const data = await response.json();
        setError(data.error || "Login failed");
        return;
      }

      // Redirect to dashboard
      router.push("/");
    } catch (err) {
      setError("An error occurred. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex items-center justify-center min-h-screen bg-zinc-50 dark:bg-zinc-950">
      <div className="w-full max-w-md">
        <Card>
          <CardHeader className="text-center">
            <CardTitle className="text-2xl">Automatrik</CardTitle>
            <CardDescription>Sign in to your account</CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleLogin} className="space-y-4">
              {error && (
                <div className="rounded-md border border-red-200 bg-red-50/50 p-3 dark:border-red-900/50 dark:bg-red-950/20">
                  <p className="text-sm text-red-700 dark:text-red-400">{error}</p>
                </div>
              )}

              <div className="space-y-2">
                <label className="text-sm font-medium text-zinc-900 dark:text-zinc-50">Email</label>
                <Input
                  type="email"
                  placeholder="you@company.com"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                />
              </div>

              <div className="space-y-2">
                <label className="text-sm font-medium text-zinc-900 dark:text-zinc-50">Password</label>
                <Input
                  type="password"
                  placeholder="••••••••"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                />
              </div>

              <Button type="submit" className="w-full" disabled={loading}>
                {loading ? "Signing in..." : "Sign In"}
              </Button>

              <div className="text-center space-y-2">
                <p className="text-sm text-zinc-600 dark:text-zinc-400">
                  Don't have an account?{" "}
                  <a href="/auth/signup" className="text-zinc-900 dark:text-zinc-50 font-medium hover:underline">
                    Sign up
                  </a>
                </p>
                <a href="/auth/forgot-password" className="text-sm text-zinc-500 hover:text-zinc-700 dark:text-zinc-400 dark:hover:text-zinc-200">
                  Forgot password?
                </a>
              </div>
            </form>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
```

### Sign Up Page (`app/auth/signup/page.tsx`)

```tsx
"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export default function SignUpPage() {
  const [formData, setFormData] = useState({
    email: "",
    name: "",
    password: "",
    confirmPassword: "",
  });
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const router = useRouter();

  async function handleSignUp(e: React.FormEvent) {
    e.preventDefault();
    setError("");

    if (formData.password !== formData.confirmPassword) {
      setError("Passwords do not match");
      return;
    }

    setLoading(true);

    try {
      const response = await fetch("/api/auth/signup", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          email: formData.email,
          name: formData.name,
          password: formData.password,
        }),
      });

      if (!response.ok) {
        const data = await response.json();
        setError(data.error || "Sign up failed");
        return;
      }

      // Redirect to email verification
      router.push(`/auth/verify?email=${formData.email}`);
    } catch (err) {
      setError("An error occurred. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex items-center justify-center min-h-screen bg-zinc-50 dark:bg-zinc-950">
      <div className="w-full max-w-md">
        <Card>
          <CardHeader className="text-center">
            <CardTitle className="text-2xl">Create Account</CardTitle>
            <CardDescription>Get started with Automatrik</CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSignUp} className="space-y-4">
              {error && (
                <div className="rounded-md border border-red-200 bg-red-50/50 p-3 dark:border-red-900/50">
                  <p className="text-sm text-red-700 dark:text-red-400">{error}</p>
                </div>
              )}

              <div className="space-y-2">
                <label className="text-sm font-medium text-zinc-900 dark:text-zinc-50">Full Name</label>
                <Input
                  type="text"
                  placeholder="John Doe"
                  value={formData.name}
                  onChange={(e) => setFormData({ ...formData, name: e.target.value })}
                  required
                />
              </div>

              <div className="space-y-2">
                <label className="text-sm font-medium text-zinc-900 dark:text-zinc-50">Email</label>
                <Input
                  type="email"
                  placeholder="you@company.com"
                  value={formData.email}
                  onChange={(e) => setFormData({ ...formData, email: e.target.value })}
                  required
                />
              </div>

              <div className="space-y-2">
                <label className="text-sm font-medium text-zinc-900 dark:text-zinc-50">Password</label>
                <Input
                  type="password"
                  placeholder="••••••••"
                  value={formData.password}
                  onChange={(e) => setFormData({ ...formData, password: e.target.value })}
                  required
                />
              </div>

              <div className="space-y-2">
                <label className="text-sm font-medium text-zinc-900 dark:text-zinc-50">Confirm Password</label>
                <Input
                  type="password"
                  placeholder="••••••••"
                  value={formData.confirmPassword}
                  onChange={(e) => setFormData({ ...formData, confirmPassword: e.target.value })}
                  required
                />
              </div>

              <Button type="submit" className="w-full" disabled={loading}>
                {loading ? "Creating account..." : "Create Account"}
              </Button>

              <p className="text-center text-sm text-zinc-600 dark:text-zinc-400">
                Already have an account?{" "}
                <a href="/auth/login" className="text-zinc-900 dark:text-zinc-50 font-medium hover:underline">
                  Sign in
                </a>
              </p>
            </form>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
```

## 3. Team Management Page (`app/team/page.tsx`)

```tsx
"use client";

import { useState, useEffect } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Badge } from "@/components/ui/badge";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { X, Mail, Eye, Trash2 } from "lucide-react";

export default function TeamPage() {
  const [members, setMembers] = useState([]);
  const [pendingInvites, setPendingInvites] = useState([]);
  const [isInviteOpen, setIsInviteOpen] = useState(false);
  const [inviteData, setInviteData] = useState({ email: "", role: "analyst" });
  const [loading, setLoading] = useState(false);

  // Fetch team members
  useEffect(() => {
    fetchTeamData();
  }, []);

  async function fetchTeamData() {
    try {
      const [membersRes, invitesRes] = await Promise.all([
        fetch("/api/team/members"),
        fetch("/api/team/invitations"),
      ]);

      if (membersRes.ok) {
        setMembers(await membersRes.json());
      }

      if (invitesRes.ok) {
        setPendingInvites(await invitesRes.json());
      }
    } catch (err) {
      console.error("Failed to fetch team data", err);
    }
  }

  // Send invite
  async function handleInvite(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);

    try {
      const response = await fetch("/api/team/invite", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(inviteData),
      });

      if (response.ok) {
        setIsInviteOpen(false);
        setInviteData({ email: "", role: "analyst" });
        fetchTeamData();
      }
    } finally {
      setLoading(false);
    }
  }

  // Deactivate member
  async function deactivateMember(userId: string) {
    try {
      await fetch(`/api/team/members/${userId}`, {
        method: "DELETE",
      });
      fetchTeamData();
    } catch (err) {
      console.error("Failed to deactivate member", err);
    }
  }

  // Resend invite
  async function resendInvite(inviteId: string) {
    try {
      await fetch(`/api/team/invitations/${inviteId}/resend`, {
        method: "POST",
      });
      fetchTeamData();
    } catch (err) {
      console.error("Failed to resend invite", err);
    }
  }

  return (
    <div className="max-w-7xl mx-auto p-6 space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold text-zinc-900 dark:text-zinc-50">Team Members</h1>
          <p className="text-sm text-zinc-500 dark:text-zinc-400 mt-1">Manage your workspace team</p>
        </div>
        <Button onClick={() => setIsInviteOpen(true)}>Invite Member</Button>
      </div>

      {/* Team Members */}
      <Card>
        <CardHeader>
          <CardTitle>Active Members</CardTitle>
          <CardDescription>{members.length} member(s)</CardDescription>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Name</TableHead>
                <TableHead>Email</TableHead>
                <TableHead>Role</TableHead>
                <TableHead>Joined</TableHead>
                <TableHead className="text-right">Actions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {members.map((member) => (
                <TableRow key={member.user_id}>
                  <TableCell className="font-medium">{member.name}</TableCell>
                  <TableCell>{member.email}</TableCell>
                  <TableCell>
                    <Badge variant="outline" className="capitalize">
                      {member.role.replace("_", " ")}
                    </Badge>
                  </TableCell>
                  <TableCell className="text-sm text-zinc-500">
                    {new Date(member.joined_at).toLocaleDateString()}
                  </TableCell>
                  <TableCell className="text-right">
                    <button
                      onClick={() => deactivateMember(member.user_id)}
                      className="text-zinc-500 hover:text-red-600 transition"
                      title="Remove member"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      {/* Pending Invitations */}
      {pendingInvites.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle>Pending Invitations</CardTitle>
            <CardDescription>{pendingInvites.length} invitation(s) awaiting response</CardDescription>
          </CardHeader>
          <CardContent>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Email</TableHead>
                  <TableHead>Role</TableHead>
                  <TableHead>Sent</TableHead>
                  <TableHead className="text-right">Actions</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {pendingInvites.map((invite) => (
                  <TableRow key={invite.invite_id}>
                    <TableCell>{invite.invited_email}</TableCell>
                    <TableCell>
                      <Badge variant="outline" className="capitalize">
                        {invite.role.replace("_", " ")}
                      </Badge>
                    </TableCell>
                    <TableCell className="text-sm text-zinc-500">
                      {new Date(invite.created_at).toLocaleDateString()}
                    </TableCell>
                    <TableCell className="text-right space-x-2">
                      <button
                        onClick={() => resendInvite(invite.invite_id)}
                        className="text-zinc-500 hover:text-zinc-900 dark:hover:text-zinc-50 transition"
                        title="Resend invite"
                      >
                        <Mail className="w-4 h-4" />
                      </button>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      )}

      {/* Invite Dialog */}
      <Dialog open={isInviteOpen} onOpenChange={setIsInviteOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Invite Team Member</DialogTitle>
            <DialogDescription>Add a new member to your workspace</DialogDescription>
          </DialogHeader>

          <form onSubmit={handleInvite} className="space-y-4">
            <div className="space-y-2">
              <label className="text-sm font-medium text-zinc-900 dark:text-zinc-50">Email</label>
              <Input
                type="email"
                placeholder="colleague@company.com"
                value={inviteData.email}
                onChange={(e) => setInviteData({ ...inviteData, email: e.target.value })}
                required
              />
            </div>

            <div className="space-y-2">
              <label className="text-sm font-medium text-zinc-900 dark:text-zinc-50">Role</label>
              <Select value={inviteData.role} onValueChange={(value) => setInviteData({ ...inviteData, role: value })}>
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="financial_head">Financial Head</SelectItem>
                  <SelectItem value="analyst">Analyst</SelectItem>
                  <SelectItem value="viewer">Viewer</SelectItem>
                </SelectContent>
              </Select>
            </div>

            <DialogFooter>
              <Button variant="outline" onClick={() => setIsInviteOpen(false)}>
                Cancel
              </Button>
              <Button type="submit" disabled={loading}>
                {loading ? "Sending..." : "Send Invite"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
```

## 4. Invite Accept Page (`app/auth/invite/[token]/page.tsx`)

```tsx
"use client";

import { useState, useEffect } from "react";
import { useParams, useRouter } from "next/navigation";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";

export default function AcceptInvitePage() {
  const params = useParams();
  const router = useRouter();
  const [inviteData, setInviteData] = useState<any>(null);
  const [formData, setFormData] = useState({ password: "", confirmPassword: "" });
  const [loading, setLoading] = useState(true);
  const [accepting, setAccepting] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    fetchInvite();
  }, []);

  async function fetchInvite() {
    try {
      const response = await fetch(`/api/team/invitations/${params.token}`);
      if (response.ok) {
        setInviteData(await response.json());
      } else {
        setError("Invitation not found or expired");
      }
    } finally {
      setLoading(false);
    }
  }

  async function handleAccept(e: React.FormEvent) {
    e.preventDefault();
    setAccepting(true);
    setError("");

    if (formData.password !== formData.confirmPassword) {
      setError("Passwords do not match");
      setAccepting(false);
      return;
    }

    try {
      const response = await fetch(`/api/team/invitations/${params.token}/accept`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(formData),
      });

      if (response.ok) {
        router.push("/");
      } else {
        const data = await response.json();
        setError(data.error || "Failed to accept invitation");
      }
    } finally {
      setAccepting(false);
    }
  }

  if (loading) {
    return (
      <div className="flex items-center justify-center min-h-screen">
        <p className="text-zinc-500">Loading invitation...</p>
      </div>
    );
  }

  if (!inviteData) {
    return (
      <div className="flex items-center justify-center min-h-screen bg-zinc-50 dark:bg-zinc-950">
        <Card className="w-full max-w-md">
          <CardContent className="pt-6">
            <p className="text-red-600 text-center">{error || "Invitation not found"}</p>
          </CardContent>
        </Card>
      </div>
    );
  }

  return (
    <div className="flex items-center justify-center min-h-screen bg-zinc-50 dark:bg-zinc-950">
      <div className="w-full max-w-md">
        <Card>
          <CardHeader className="text-center">
            <CardTitle className="text-2xl">Accept Invitation</CardTitle>
            <CardDescription>Set up your password</CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleAccept} className="space-y-4">
              {error && (
                <div className="rounded-md border border-red-200 bg-red-50/50 p-3">
                  <p className="text-sm text-red-700">{error}</p>
                </div>
              )}

              <div className="bg-zinc-50 dark:bg-zinc-900 p-3 rounded-md">
                <p className="text-sm"><strong>Invited to:</strong> {inviteData.workspace_name}</p>
                <p className="text-sm"><strong>Role:</strong> {inviteData.role}</p>
              </div>

              <div className="space-y-2">
                <label className="text-sm font-medium">Password</label>
                <Input
                  type="password"
                  placeholder="••••••••"
                  value={formData.password}
                  onChange={(e) => setFormData({ ...formData, password: e.target.value })}
                  required
                />
              </div>

              <div className="space-y-2">
                <label className="text-sm font-medium">Confirm Password</label>
                <Input
                  type="password"
                  placeholder="••••••••"
                  value={formData.confirmPassword}
                  onChange={(e) => setFormData({ ...formData, confirmPassword: e.target.value })}
                  required
                />
              </div>

              <Button type="submit" className="w-full" disabled={accepting}>
                {accepting ? "Accepting..." : "Accept Invitation"}
              </Button>
            </form>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
```

## 5. API Endpoints (Backend)

Add to `cloud/api.py`:

```python
# Authentication Endpoints
POST   /api/auth/signup          → Create user account
POST   /api/auth/login           → User login (returns JWT)
POST   /api/auth/logout          → User logout
POST   /api/auth/refresh         → Refresh JWT token
POST   /api/auth/forgot-password → Request password reset
POST   /api/auth/reset-password  → Reset password with token

# Team Management Endpoints
GET    /api/team/members         → List workspace members
POST   /api/team/invite          → Send team member invitation
GET    /api/team/invitations     → List pending invitations
POST   /api/team/invitations/{id}/accept  → Accept invitation
POST   /api/team/invitations/{id}/resend  → Resend invitation
DELETE /api/team/members/{id}    → Deactivate team member
PATCH  /api/team/members/{id}    → Update member role
```

## 6. Roles & Permissions

```
ADMIN
  ✓ Manage subscriptions
  ✓ Invite/manage team
  ✓ Configure integrations
  ✓ View all invoices
  ✓ Manage settings

FINANCIAL_HEAD
  ✓ Approve invoices
  ✓ Invite analysts
  ✓ View all invoices
  ✓ Export reports

ANALYST
  ✓ Validate invoices
  ✓ Review flagged items
  ✓ View assigned invoices

VIEWER
  ✓ View invoices (read-only)
  ✓ View reports
```

## 7. Protected Routes Middleware

Create `src/middleware.ts`:

```typescript
import { NextRequest, NextResponse } from "next/server";

export async function middleware(request: NextRequest) {
  const token = request.cookies.get("auth_token")?.value;

  // Redirect to login if accessing protected routes without token
  if (!token && request.nextUrl.pathname.startsWith("/api/")) {
    return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  }

  if (!token && !request.nextUrl.pathname.startsWith("/auth")) {
    return NextResponse.redirect(new URL("/auth/login", request.url));
  }

  return NextResponse.next();
}

export const config = {
  matcher: ["/api/:path*", "/dashboard/:path*", "/team/:path*"],
};
```

## 8. Email Configuration (Backend)

Update `cloud/email.py` in api.py:

```python
from cloud.email import TransactionalEmailService, SMTPEmailProvider

# Initialize email service
smtp_provider = SMTPEmailProvider(
    smtp_host=os.getenv("SMTP_HOST"),
    smtp_port=int(os.getenv("SMTP_PORT", 587)),
    username=os.getenv("SMTP_USERNAME"),
    password=os.getenv("SMTP_PASSWORD"),
)

email_service = TransactionalEmailService(smtp_provider)

# Send welcome email after signup
email_service.send_welcome_email(user.email, user.name)

# Send invite email
email_service.send_invite_email(
    invite_email=invitation.invited_email,
    invited_by=current_user.name,
    invite_link=f"https://dashboard.automatrik.com/auth/invite/{invitation.invite_id}",
)

# Send accepted notification
email_service.send_invite_accepted_email(
    admin_email=invitation.invited_by.email,
    new_member_name=new_member.name,
    new_member_email=new_member.email,
)
```

## 9. User Roles in Database (cloud/models.py)

```python
class TeamMember(Base):
    __tablename__ = "team_members"
    
    id = Column(String(36), primary_key=True)
    user_id = Column(String(36), ForeignKey("users.id"))
    workspace_id = Column(String(36), ForeignKey("workspaces.id"))
    
    # Roles
    role = Column(Enum(UserRole), default=UserRole.ANALYST)
    
    is_active = Column(Boolean, default=True)
    joined_at = Column(DateTime, default=datetime.utcnow)
    
    __table_args__ = (
        UniqueConstraint("user_id", "workspace_id", name="unique_user_workspace"),
    )
```

## Features Checklist

✅ User registration (email + password)  
✅ User login with JWT  
✅ Email verification  
✅ Password reset  
✅ Invite team members  
✅ Accept invitations  
✅ Resend invitations  
✅ Team member list  
✅ Deactivate members  
✅ Change member roles  
✅ Transactional emails  
✅ Role-based access control  
✅ Protected routes  
✅ Dashboard access control  

---

**Next: Implement pages and test authentication flow**
