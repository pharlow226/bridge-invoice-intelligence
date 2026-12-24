#!/usr/bin/env python3
"""
Transactional Email Service for Release 3 (Cloud Edition)

Handles:
- User signup confirmation
- Invite team members
- Resend invites
- Password reset
- Notifications (processed, review, errors)
"""

import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Dict, Any, List, Optional
from datetime import datetime
from abc import ABC, abstractmethod


class EmailProvider(ABC):
    """Base email provider"""

    @abstractmethod
    def send(self, to: str, subject: str, html_body: str, text_body: str) -> bool:
        pass


class SMTPEmailProvider(EmailProvider):
    """SMTP-based email provider (Gmail, SendGrid, etc.)"""

    def __init__(self, smtp_host: str, smtp_port: int, username: str, password: str):
        self.smtp_host = smtp_host
        self.smtp_port = smtp_port
        self.username = username
        self.password = password

    def send(self, to: str, subject: str, html_body: str, text_body: str) -> bool:
        """Send email via SMTP"""
        try:
            msg = MIMEMultipart("alternative")
            msg["Subject"] = subject
            msg["From"] = self.username
            msg["To"] = to

            part1 = MIMEText(text_body, "plain")
            part2 = MIMEText(html_body, "html")
            msg.attach(part1)
            msg.attach(part2)

            # In production: use actual SMTP server
            # with smtplib.SMTP_SSL(self.smtp_host, self.smtp_port) as server:
            #     server.login(self.username, self.password)
            #     server.send_message(msg)

            return True
        except Exception as e:
            print(f"Email send error: {e}")
            return False


class SendGridEmailProvider(EmailProvider):
    """SendGrid email provider"""

    def __init__(self, api_key: str):
        self.api_key = api_key

    def send(self, to: str, subject: str, html_body: str, text_body: str) -> bool:
        """Send email via SendGrid"""
        try:
            # In production: use sendgrid library
            # from sendgrid import SendGridAPIClient
            # from sendgrid.helpers.mail import Mail
            # mail = Mail(from_email="noreply@automatrik.com", to_emails=to, subject=subject, html_content=html_body)
            # sg = SendGridAPIClient(self.api_key)
            # sg.send(mail)
            return True
        except Exception as e:
            print(f"SendGrid error: {e}")
            return False


class TransactionalEmailService:
    """Service for sending transactional emails"""

    def __init__(self, provider: EmailProvider, from_email: str = "noreply@automatrik.com"):
        self.provider = provider
        self.from_email = from_email

    # SIGNUP & AUTHENTICATION

    def send_welcome_email(self, user_email: str, user_name: str) -> bool:
        """Send welcome email to new user"""
        subject = "Welcome to Automatrik Invoice Intelligence"

        html_body = f"""
        <html>
            <body style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; color: #333;">
                <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                    <h1 style="color: #2563eb; margin-bottom: 20px;">Welcome to Automatrik</h1>

                    <p>Hi {user_name},</p>

                    <p>Your account has been created successfully. You can now log in and start managing your invoices.</p>

                    <div style="background: #f9fafb; border: 1px solid #e5e7eb; border-radius: 8px; padding: 20px; margin: 20px 0;">
                        <h2 style="margin-top: 0; color: #1f2937;">Getting Started</h2>
                        <ul style="color: #666;">
                            <li>Configure Gmail or Google Drive integration</li>
                            <li>Set up automatic invoice scanning schedule</li>
                            <li>Invite team members to collaborate</li>
                            <li>Start validating invoices</li>
                        </ul>
                    </div>

                    <a href="https://dashboard.automatrik.com/login" style="background: #2563eb; color: white; padding: 10px 20px; border-radius: 4px; text-decoration: none; display: inline-block;">Go to Dashboard</a>

                    <p style="color: #999; font-size: 12px; margin-top: 30px;">
                        Questions? Contact support@automatrik.com<br>
                        © 2026 Automatrik Solutions. All rights reserved.
                    </p>
                </div>
            </body>
        </html>
        """

        text_body = f"""
        Welcome to Automatrik

        Hi {user_name},

        Your account has been created successfully. Log in at:
        https://dashboard.automatrik.com/login

        Getting Started:
        - Configure Gmail or Google Drive integration
        - Set up automatic invoice scanning
        - Invite team members
        - Start validating invoices

        Questions? Contact support@automatrik.com
        """

        return self.provider.send(user_email, subject, html_body, text_body)

    def send_invite_email(
        self,
        invite_email: str,
        invited_by: str,
        invite_link: str,
        expires_in_days: int = 7,
    ) -> bool:
        """Send team member invitation email"""
        subject = f"Join {invited_by}'s team on Automatrik"

        html_body = f"""
        <html>
            <body style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; color: #333;">
                <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                    <h1 style="color: #2563eb; margin-bottom: 20px;">You're Invited</h1>

                    <p>{invited_by} has invited you to join their Automatrik workspace to collaborate on invoice management.</p>

                    <div style="background: #f0f4ff; border: 1px solid #bfdbfe; border-radius: 8px; padding: 20px; margin: 20px 0; text-align: center;">
                        <a href="{invite_link}" style="background: #2563eb; color: white; padding: 12px 24px; border-radius: 4px; text-decoration: none; display: inline-block; font-weight: 500;">Accept Invitation</a>
                    </div>

                    <p style="color: #666; font-size: 14px;">This invitation will expire in {expires_in_days} days.</p>

                    <p style="color: #999; font-size: 12px;">If you didn't expect this invitation, you can ignore this email.</p>

                    <p style="color: #999; font-size: 12px; margin-top: 30px;">
                        © 2026 Automatrik Solutions. All rights reserved.
                    </p>
                </div>
            </body>
        </html>
        """

        text_body = f"""
        You're Invited to Automatrik

        {invited_by} has invited you to collaborate on invoice management.

        Accept invitation: {invite_link}

        This invitation expires in {expires_in_days} days.

        If you didn't expect this, you can ignore this email.
        """

        return self.provider.send(invite_email, subject, html_body, text_body)

    def send_invite_accepted_email(
        self,
        admin_email: str,
        new_member_name: str,
        new_member_email: str,
    ) -> bool:
        """Notify admin that invitation was accepted"""
        subject = f"{new_member_name} accepted your Automatrik invitation"

        html_body = f"""
        <html>
            <body style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; color: #333;">
                <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                    <h1 style="color: #2563eb; margin-bottom: 20px;">Invitation Accepted</h1>

                    <p>{new_member_name} ({new_member_email}) has accepted your invitation and joined your workspace.</p>

                    <div style="background: #dcfce7; border: 1px solid #86efac; border-radius: 8px; padding: 15px; margin: 20px 0;">
                        <p style="margin: 0; color: #166534;"><strong>✓ {new_member_name} is now part of your team</strong></p>
                    </div>

                    <a href="https://dashboard.automatrik.com/team" style="background: #2563eb; color: white; padding: 10px 20px; border-radius: 4px; text-decoration: none; display: inline-block;">View Team</a>

                    <p style="color: #999; font-size: 12px; margin-top: 30px;">
                        © 2026 Automatrik Solutions. All rights reserved.
                    </p>
                </div>
            </body>
        </html>
        """

        text_body = f"""
        Invitation Accepted

        {new_member_name} ({new_member_email}) has accepted your invitation.

        View your team: https://dashboard.automatrik.com/team
        """

        return self.provider.send(admin_email, subject, html_body, text_body)

    def send_password_reset_email(
        self,
        user_email: str,
        user_name: str,
        reset_link: str,
    ) -> bool:
        """Send password reset email"""
        subject = "Reset your Automatrik password"

        html_body = f"""
        <html>
            <body style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; color: #333;">
                <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                    <h1 style="color: #2563eb; margin-bottom: 20px;">Reset Password</h1>

                    <p>Hi {user_name},</p>

                    <p>We received a request to reset your password. Click the button below to set a new password.</p>

                    <div style="background: #f0f4ff; border: 1px solid #bfdbfe; border-radius: 8px; padding: 20px; margin: 20px 0; text-align: center;">
                        <a href="{reset_link}" style="background: #2563eb; color: white; padding: 12px 24px; border-radius: 4px; text-decoration: none; display: inline-block; font-weight: 500;">Reset Password</a>
                    </div>

                    <p style="color: #666; font-size: 14px;">This link will expire in 1 hour.</p>

                    <p style="color: #999; font-size: 12px;">If you didn't request this, you can ignore this email.</p>

                    <p style="color: #999; font-size: 12px; margin-top: 30px;">
                        © 2026 Automatrik Solutions. All rights reserved.
                    </p>
                </div>
            </body>
        </html>
        """

        text_body = f"""
        Reset Your Password

        Hi {user_name},

        Reset link: {reset_link}

        This link expires in 1 hour.

        If you didn't request this, ignore this email.
        """

        return self.provider.send(user_email, subject, html_body, text_body)

    # OPERATIONAL NOTIFICATIONS

    def send_invoice_summary_email(
        self,
        recipient_email: str,
        summary: Dict[str, Any],
    ) -> bool:
        """Send daily invoice processing summary"""
        subject = f"Daily Invoice Summary - {summary['date']}"

        html_body = f"""
        <html>
            <body style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; color: #333;">
                <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                    <h1 style="color: #2563eb; margin-bottom: 20px;">Daily Invoice Summary</h1>

                    <div style="background: #f9fafb; border: 1px solid #e5e7eb; border-radius: 8px; padding: 20px; margin: 20px 0;">
                        <table style="width: 100%; border-collapse: collapse;">
                            <tr style="border-bottom: 1px solid #e5e7eb;">
                                <td style="padding: 12px 0; color: #666;">Total Processed</td>
                                <td style="padding: 12px 0; text-align: right; font-weight: 500; color: #1f2937;">{summary.get('total', 0)}</td>
                            </tr>
                            <tr style="border-bottom: 1px solid #e5e7eb; background: #f0fdf4;">
                                <td style="padding: 12px 0; color: #166534;">Approved ✓</td>
                                <td style="padding: 12px 0; text-align: right; font-weight: 500; color: #166534;">{summary.get('approved', 0)}</td>
                            </tr>
                            <tr style="border-bottom: 1px solid #e5e7eb; background: #fffbeb;">
                                <td style="padding: 12px 0; color: #92400e;">Needs Review ⚠️</td>
                                <td style="padding: 12px 0; text-align: right; font-weight: 500; color: #92400e;">{summary.get('review', 0)}</td>
                            </tr>
                            <tr style="background: #fef2f2;">
                                <td style="padding: 12px 0; color: #991b1b;">Failed ✗</td>
                                <td style="padding: 12px 0; text-align: right; font-weight: 500; color: #991b1b;">{summary.get('failed', 0)}</td>
                            </tr>
                        </table>
                    </div>

                    <a href="https://dashboard.automatrik.com/invoices" style="background: #2563eb; color: white; padding: 10px 20px; border-radius: 4px; text-decoration: none; display: inline-block;">View Details</a>

                    <p style="color: #999; font-size: 12px; margin-top: 30px;">
                        © 2026 Automatrik Solutions. All rights reserved.
                    </p>
                </div>
            </body>
        </html>
        """

        text_body = f"""
        Daily Invoice Summary

        Total Processed: {summary.get('total', 0)}
        Approved: {summary.get('approved', 0)}
        Needs Review: {summary.get('review', 0)}
        Failed: {summary.get('failed', 0)}

        View details: https://dashboard.automatrik.com/invoices
        """

        return self.provider.send(recipient_email, subject, html_body, text_body)


# Example configuration
EMAIL_CONFIG = {
    "provider": "smtp",  # smtp, sendgrid
    "smtp": {
        "host": "smtp.gmail.com",
        "port": 587,
        "username": "noreply@automatrik.com",
        "password": "your-app-password",  # Use environment variable in production
    },
    "sendgrid": {
        "api_key": "SG.xxxxxxxxxxxxxx",
    },
    "from_email": "noreply@automatrik.com",
}

# Example usage
if __name__ == "__main__":
    # Initialize provider
    smtp = SMTPEmailProvider(
        smtp_host="smtp.gmail.com",
        smtp_port=587,
        username="noreply@automatrik.com",
        password="app-password",
    )

    # Create service
    email_service = TransactionalEmailService(smtp)

    # Send welcome email
    email_service.send_welcome_email("user@company.com", "John Doe")

    # Send invite
    email_service.send_invite_email(
        invite_email="colleague@company.com",
        invited_by="John Doe",
        invite_link="https://dashboard.automatrik.com/invite/abc123",
    )

    # Send summary
    email_service.send_invoice_summary_email(
        recipient_email="admin@company.com",
        summary={"date": "2026-12-24", "total": 50, "approved": 45, "review": 5, "failed": 0},
    )
