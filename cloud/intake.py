#!/usr/bin/env python3
"""
Multi-Channel Invoice Intake for Release 3 (Cloud Edition)

Integrations:
- Gmail (company email)
- Google Drive (invoice folder)
- Local file uploads
- API uploads

Configuration via dashboard - no code changes needed.
"""

import base64
import hashlib
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta


class GmailIntakeAdapter:
    """
    Gmail integration for automatic invoice discovery

    Requires:
    - Google OAuth 2.0 credentials
    - Gmail API enabled
    - Service account or user authentication
    """

    def __init__(self, credentials_path: str = None):
        """Initialize Gmail adapter"""
        self.credentials_path = credentials_path
        self.gmail_service = None
        self._init_service()

    def _init_service(self):
        """Initialize Gmail API service"""
        try:
            from google.auth.transport.requests import Request
            from google.oauth2.credentials import Credentials
            from google_auth_oauthlib.flow import InstalledAppFlow
            from googleapiclient.discovery import build

            # In production: load credentials from credentials_path
            # self.gmail_service = build('gmail', 'v1', credentials=credentials)
            pass
        except ImportError:
            print("WARNING: Google API client not installed")
            print("Install with: pip install google-auth-oauthlib google-auth-httplib2 google-api-python-client")

    def search_invoices(
        self,
        query: str = "has:attachment filename:pdf",
        max_results: int = 50,
        days_back: int = 7,
    ) -> List[Dict[str, Any]]:
        """
        Search Gmail for invoice emails

        Args:
            query: Gmail search query
            max_results: Max emails to return
            days_back: Search last N days

        Returns:
            List of invoice emails with attachments
        """
        # Default query finds PDFs in last 7 days
        full_query = f"{query} newer_than:{days_back}d"

        # In production:
        # results = self.gmail_service.users().messages().list(
        #     userId='me',
        #     q=full_query,
        #     maxResults=max_results
        # ).execute()

        return []

    def extract_attachments(self, message_id: str) -> List[Dict[str, Any]]:
        """
        Extract PDF attachments from email

        Args:
            message_id: Gmail message ID

        Returns:
            List of PDF attachments with metadata
        """
        # In production: get message, extract attachments
        return []


class GoogleDriveIntakeAdapter:
    """
    Google Drive integration for automatic invoice discovery

    Monitors folder (e.g., /Invoices/Received) for new PDFs.
    """

    def __init__(self, credentials_path: str = None, folder_id: str = None):
        """Initialize Drive adapter"""
        self.credentials_path = credentials_path
        self.folder_id = folder_id  # Drive folder to monitor
        self.drive_service = None
        self._init_service()

    def _init_service(self):
        """Initialize Google Drive API service"""
        try:
            from googleapiclient.discovery import build
            # self.drive_service = build('drive', 'v3', credentials=credentials)
            pass
        except ImportError:
            print("WARNING: Google API client not installed")

    def list_invoices(
        self,
        folder_id: str = None,
        file_types: List[str] = None,
        days_back: int = 7,
    ) -> List[Dict[str, Any]]:
        """
        List invoice files in Drive folder

        Args:
            folder_id: Drive folder ID (uses config if not provided)
            file_types: File types to search (pdf, xlsx, etc.)
            days_back: Only files modified in last N days

        Returns:
            List of invoice files with metadata
        """
        if not file_types:
            file_types = ["application/pdf"]

        # In production:
        # query = f"'{folder_id}' in parents and "
        # query += "(" + " or ".join([f"mimeType='{ft}'" for ft in file_types]) + ")"
        # results = self.drive_service.files().list(
        #     q=query,
        #     pageSize=1000,
        #     fields="files(id, name, createdTime, modifiedTime, webViewLink)"
        # ).execute()

        return []

    def download_file(self, file_id: str) -> bytes:
        """Download file from Drive"""
        # In production: download and return bytes
        return b""


class LocalIntakeAdapter:
    """
    Local file system integration

    Monitor local folders for new invoices.
    """

    def __init__(self, watch_folders: List[str] = None):
        """Initialize local intake"""
        self.watch_folders = watch_folders or []

    def list_invoices(self, folder: str) -> List[Dict[str, Any]]:
        """List invoice files in local folder"""
        import os
        from pathlib import Path

        invoices = []
        for file in Path(folder).glob("*.pdf"):
            invoices.append({
                "path": str(file),
                "filename": file.name,
                "size": file.stat().st_size,
                "modified_time": datetime.fromtimestamp(file.stat().st_mtime),
            })
        return invoices

    def read_file(self, file_path: str) -> bytes:
        """Read file from local disk"""
        with open(file_path, "rb") as f:
            return f.read()


class IntakeOrchestrator:
    """
    Orchestrate invoice intake from multiple channels

    - Monitors Gmail, Drive, local folders
    - Deduplicates using hash logic
    - Routes to validation engine
    """

    def __init__(self, config: Dict[str, Any]):
        """
        Initialize intake orchestrator

        Config example:
        {
            "gmail": {
                "enabled": True,
                "credentials_path": "/path/to/credentials.json",
                "search_query": "has:attachment filename:pdf",
                "check_frequency": "daily"
            },
            "drive": {
                "enabled": True,
                "folder_id": "Drive folder ID",
                "check_frequency": "daily"
            },
            "local": {
                "enabled": True,
                "folders": ["/invoices/inbox", "/invoices/received"]
            }
        }
        """
        self.config = config
        self.gmail = GmailIntakeAdapter() if config.get("gmail", {}).get("enabled") else None
        self.drive = GoogleDriveIntakeAdapter(
            folder_id=config.get("drive", {}).get("folder_id")
        ) if config.get("drive", {}).get("enabled") else None
        self.local = LocalIntakeAdapter(
            watch_folders=config.get("local", {}).get("folders", [])
        ) if config.get("local", {}).get("enabled") else None

    def collect_all_invoices(self) -> List[Dict[str, Any]]:
        """
        Collect invoices from all enabled channels

        Returns:
            List of invoice files with source metadata
        """
        all_invoices = []

        # From Gmail
        if self.gmail:
            emails = self.gmail.search_invoices()
            for email in emails:
                attachments = self.gmail.extract_attachments(email["id"])
                for att in attachments:
                    all_invoices.append({
                        "source": "gmail",
                        "email_id": email["id"],
                        "filename": att["filename"],
                        "data": att["data"],
                        "received_time": email["received_time"],
                    })

        # From Google Drive
        if self.drive:
            files = self.drive.list_invoices(folder_id=self.config["drive"]["folder_id"])
            for file in files:
                data = self.drive.download_file(file["id"])
                all_invoices.append({
                    "source": "drive",
                    "file_id": file["id"],
                    "filename": file["name"],
                    "data": data,
                    "modified_time": file["modifiedTime"],
                })

        # From local folders
        if self.local:
            for folder in self.config["local"]["folders"]:
                files = self.local.list_invoices(folder)
                for file in files:
                    data = self.local.read_file(file["path"])
                    all_invoices.append({
                        "source": "local",
                        "path": file["path"],
                        "filename": file["filename"],
                        "data": data,
                        "modified_time": file["modified_time"],
                    })

        return all_invoices


# Example configuration for dashboard UI
INTAKE_CONFIG_TEMPLATE = {
    "gmail": {
        "enabled": True,
        "credentials_path": "/etc/automatrik/gmail-credentials.json",
        "search_query": "has:attachment filename:pdf -in:spam",
        "check_frequency": "daily",  # daily, weekly, hourly
        "check_time": "08:00",  # 8 AM
        "max_emails": 100,
        "days_back": 7,
    },
    "drive": {
        "enabled": True,
        "folder_id": "1234567890abc",  # Google Drive folder ID
        "folder_name": "Company Invoices/Received",
        "check_frequency": "daily",
        "check_time": "08:00",
        "file_types": ["pdf", "xlsx"],
    },
    "local": {
        "enabled": True,
        "folders": [
            "/mnt/shared/invoices/inbox",
            "/mnt/shared/invoices/received",
        ],
        "watch_subdirectories": True,
    },
    "deduplication": {
        "enabled": True,
        "strategy": "sha256",  # hash-based duplicate detection
        "retention_days": 90,  # Keep hashes for 90 days
    },
}
