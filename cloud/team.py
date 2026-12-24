#!/usr/bin/env python3
"""
Team Management for Release 3 (Cloud Edition)

Handles:
- User roles (Admin, Financial Head, Analyst, Viewer)
- Team member invitations
- Team member management (add, edit, deactivate)
- Accept/reject invites
- Resend invites
"""

from datetime import datetime, timedelta
from typing import Dict, List, Optional
import enum
import uuid


class UserRole(str, enum.Enum):
    """User roles in workspace"""

    ADMIN = "admin"  # Full access, can invite, manage billing
    FINANCIAL_HEAD = "financial_head"  # Can approve invoices, manage team
    ANALYST = "analyst"  # Can view and validate invoices
    VIEWER = "viewer"  # Read-only access


class InviteStatus(str, enum.Enum):
    """Invitation status"""

    PENDING = "pending"
    ACCEPTED = "accepted"
    EXPIRED = "expired"
    REJECTED = "rejected"


class TeamMember:
    """Team member in workspace"""

    def __init__(
        self,
        user_id: str,
        workspace_id: str,
        email: str,
        name: str,
        role: UserRole,
        is_active: bool = True,
        joined_at: datetime = None,
    ):
        self.user_id = user_id
        self.workspace_id = workspace_id
        self.email = email
        self.name = name
        self.role = role
        self.is_active = is_active
        self.joined_at = joined_at or datetime.utcnow()
        self.last_active_at = datetime.utcnow()

    def to_dict(self) -> Dict:
        return {
            "user_id": self.user_id,
            "email": self.email,
            "name": self.name,
            "role": self.role.value,
            "is_active": self.is_active,
            "joined_at": self.joined_at.isoformat(),
            "last_active_at": self.last_active_at.isoformat(),
        }

    def deactivate(self):
        """Deactivate team member"""
        self.is_active = False

    def reactivate(self):
        """Reactivate team member"""
        self.is_active = True

    def change_role(self, new_role: UserRole):
        """Change member's role"""
        self.role = new_role


class TeamInvitation:
    """Invitation to join workspace"""

    def __init__(
        self,
        invite_id: str,
        workspace_id: str,
        invited_email: str,
        invited_by_user_id: str,
        invited_by_name: str,
        role: UserRole,
        expires_at: datetime = None,
    ):
        self.invite_id = invite_id
        self.workspace_id = workspace_id
        self.invited_email = invited_email
        self.invited_by_user_id = invited_by_user_id
        self.invited_by_name = invited_by_name
        self.role = role
        self.created_at = datetime.utcnow()
        self.expires_at = expires_at or (datetime.utcnow() + timedelta(days=7))
        self.status = InviteStatus.PENDING
        self.accepted_at = None
        self.resent_count = 0
        self.last_sent_at = datetime.utcnow()

    def to_dict(self) -> Dict:
        return {
            "invite_id": self.invite_id,
            "workspace_id": self.workspace_id,
            "invited_email": self.invited_email,
            "invited_by": self.invited_by_name,
            "role": self.role.value,
            "status": self.status.value,
            "created_at": self.created_at.isoformat(),
            "expires_at": self.expires_at.isoformat(),
            "accepted_at": self.accepted_at.isoformat() if self.accepted_at else None,
            "resent_count": self.resent_count,
        }

    def is_expired(self) -> bool:
        """Check if invitation expired"""
        return datetime.utcnow() > self.expires_at

    def accept(self, accepted_user_id: str) -> bool:
        """Accept invitation"""
        if self.is_expired():
            self.status = InviteStatus.EXPIRED
            return False

        if self.status != InviteStatus.PENDING:
            return False

        self.status = InviteStatus.ACCEPTED
        self.accepted_at = datetime.utcnow()
        return True

    def reject(self) -> bool:
        """Reject invitation"""
        if self.status != InviteStatus.PENDING:
            return False

        self.status = InviteStatus.REJECTED
        return True

    def resend(self) -> bool:
        """Resend invitation"""
        if self.is_expired():
            # Extend expiration
            self.expires_at = datetime.utcnow() + timedelta(days=7)

        self.resent_count += 1
        self.last_sent_at = datetime.utcnow()
        return True


class TeamManager:
    """Manage team members and invitations"""

    def __init__(self):
        self.members: Dict[str, TeamMember] = {}  # user_id -> TeamMember
        self.invitations: Dict[str, TeamInvitation] = {}  # invite_id -> Invitation
        self.workspace_members: Dict[str, List[str]] = {}  # workspace_id -> [user_ids]

    def invite_member(
        self,
        workspace_id: str,
        invited_email: str,
        invited_by_user_id: str,
        invited_by_name: str,
        role: UserRole,
    ) -> Optional[TeamInvitation]:
        """Create invitation for new team member"""
        # Check if already invited
        for invite in self.invitations.values():
            if (
                invite.invited_email == invited_email
                and invite.workspace_id == workspace_id
                and invite.status == InviteStatus.PENDING
            ):
                return None  # Already invited

        invite_id = str(uuid.uuid4())
        invitation = TeamInvitation(
            invite_id=invite_id,
            workspace_id=workspace_id,
            invited_email=invited_email,
            invited_by_user_id=invited_by_user_id,
            invited_by_name=invited_by_name,
            role=role,
        )

        self.invitations[invite_id] = invitation
        return invitation

    def accept_invitation(
        self,
        invite_id: str,
        user_id: str,
        user_email: str,
        user_name: str,
    ) -> Optional[TeamMember]:
        """Accept invitation and add as team member"""
        if invite_id not in self.invitations:
            return None

        invitation = self.invitations[invite_id]

        # Verify email matches
        if invitation.invited_email.lower() != user_email.lower():
            return None

        # Accept invitation
        if not invitation.accept(user_id):
            return None

        # Create team member
        member = TeamMember(
            user_id=user_id,
            workspace_id=invitation.workspace_id,
            email=user_email,
            name=user_name,
            role=invitation.role,
        )

        self.members[user_id] = member

        # Track in workspace
        if invitation.workspace_id not in self.workspace_members:
            self.workspace_members[invitation.workspace_id] = []
        self.workspace_members[invitation.workspace_id].append(user_id)

        return member

    def add_member(
        self,
        user_id: str,
        workspace_id: str,
        email: str,
        name: str,
        role: UserRole,
    ) -> TeamMember:
        """Add member directly (admin action)"""
        member = TeamMember(
            user_id=user_id,
            workspace_id=workspace_id,
            email=email,
            name=name,
            role=role,
        )

        self.members[user_id] = member

        if workspace_id not in self.workspace_members:
            self.workspace_members[workspace_id] = []
        self.workspace_members[workspace_id].append(user_id)

        return member

    def get_member(self, user_id: str) -> Optional[TeamMember]:
        """Get team member"""
        return self.members.get(user_id)

    def get_workspace_members(self, workspace_id: str) -> List[TeamMember]:
        """Get all members in workspace"""
        if workspace_id not in self.workspace_members:
            return []

        user_ids = self.workspace_members[workspace_id]
        return [self.members[uid] for uid in user_ids if uid in self.members]

    def get_invitation(self, invite_id: str) -> Optional[TeamInvitation]:
        """Get invitation"""
        return self.invitations.get(invite_id)

    def get_pending_invitations(self, workspace_id: str) -> List[TeamInvitation]:
        """Get pending invitations for workspace"""
        return [
            invite
            for invite in self.invitations.values()
            if invite.workspace_id == workspace_id and invite.status == InviteStatus.PENDING
        ]

    def resend_invitation(self, invite_id: str) -> bool:
        """Resend invitation email"""
        if invite_id not in self.invitations:
            return False

        invitation = self.invitations[invite_id]
        return invitation.resend()

    def deactivate_member(self, user_id: str) -> bool:
        """Deactivate team member"""
        if user_id not in self.members:
            return False

        self.members[user_id].deactivate()
        return True

    def reactivate_member(self, user_id: str) -> bool:
        """Reactivate team member"""
        if user_id not in self.members:
            return False

        self.members[user_id].reactivate()
        return True

    def change_member_role(self, user_id: str, new_role: UserRole) -> bool:
        """Change member's role"""
        if user_id not in self.members:
            return False

        self.members[user_id].change_role(new_role)
        return True

    def get_statistics(self, workspace_id: str) -> Dict:
        """Get team statistics"""
        members = self.get_workspace_members(workspace_id)
        pending_invites = self.get_pending_invitations(workspace_id)

        return {
            "total_members": len(members),
            "active_members": sum(1 for m in members if m.is_active),
            "inactive_members": sum(1 for m in members if not m.is_active),
            "by_role": {
                role.value: sum(1 for m in members if m.role == role)
                for role in UserRole
            },
            "pending_invitations": len(pending_invites),
        }


# Example usage
if __name__ == "__main__":
    manager = TeamManager()

    # Invite member
    invite = manager.invite_member(
        workspace_id="ws_123",
        invited_email="financial@company.com",
        invited_by_user_id="user_1",
        invited_by_name="John Admin",
        role=UserRole.FINANCIAL_HEAD,
    )
    print(f"Invitation sent: {invite.invite_id}")

    # Accept invitation
    member = manager.accept_invitation(
        invite_id=invite.invite_id,
        user_id="user_2",
        user_email="financial@company.com",
        user_name="Jane Financial",
    )
    print(f"Member added: {member.name} ({member.role.value})")

    # Add analyst
    analyst = manager.add_member(
        user_id="user_3",
        workspace_id="ws_123",
        email="analyst@company.com",
        name="Bob Analyst",
        role=UserRole.ANALYST,
    )

    # Get workspace members
    members = manager.get_workspace_members("ws_123")
    print(f"Workspace members: {len(members)}")
    for m in members:
        print(f"  - {m.name} ({m.role.value}): {m.is_active and 'Active' or 'Inactive'}")

    # Get statistics
    stats = manager.get_statistics("ws_123")
    print(f"Statistics: {stats}")
