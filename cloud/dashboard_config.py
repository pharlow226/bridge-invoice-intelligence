#!/usr/bin/env python3
"""
Dashboard Configuration API for Release 3 (Cloud Edition)

Handles:
- Deployment mode (cloud vs self-hosted)
- Gmail/Drive configuration
- Scheduler setup
- Bulk upload processing
- Settings management
"""

import json
import hashlib
from typing import Dict, List, Any, Optional
from datetime import datetime
from pathlib import Path


class DeploymentMode:
    """Deployment configuration"""

    CLOUD = "cloud"
    SELF_HOSTED = "self_hosted"


class DashboardConfig:
    """
    Complete dashboard configuration

    Covers:
    - Deployment type (Cloud or Self-hosted)
    - Integration settings (Gmail, Drive)
    - Scheduler configuration
    - Upload settings
    - Notification preferences
    """

    def __init__(self, workspace_id: str):
        """Initialize dashboard config"""
        self.workspace_id = workspace_id
        self.deployment_mode = DeploymentMode.SELF_HOSTED
        self.created_at = datetime.utcnow()
        self.updated_at = datetime.utcnow()

        # Integration settings
        self.integrations = {
            "gmail": {
                "enabled": False,
                "configured": False,
                "credentials_file": None,
                "search_query": "has:attachment filename:pdf -in:spam",
                "max_results": 100,
                "days_back": 7,
            },
            "drive": {
                "enabled": False,
                "configured": False,
                "folder_id": None,
                "folder_name": None,
                "file_types": ["pdf", "xlsx"],
            },
            "local": {
                "enabled": False,
                "folders": [],
                "watch_subdirectories": True,
            },
        }

        # Scheduler settings
        self.scheduler = {
            "enabled": False,
            "frequency": "daily",  # hourly, daily, weekly
            "time": "08:00",  # 8 AM
            "timezone": "UTC",
            "day_of_week": "monday",  # For weekly
            "channels": ["gmail", "drive", "local"],
            "retry_enabled": True,
            "max_retries": 3,
        }

        # Upload settings
        self.uploads = {
            "max_file_size_mb": 500,
            "allowed_formats": ["pdf", "xlsx", "json"],
            "auto_extract_zip": True,
            "deduplication_enabled": True,
        }

        # Notification settings
        self.notifications = {
            "email_enabled": False,
            "email_address": None,
            "slack_enabled": False,
            "slack_webhook": None,
            "notify_on_complete": True,
            "notify_on_error": True,
        }

        # Google Cloud settings (for Gmail/Drive OAuth)
        self.google_cloud = {
            "configured": False,
            "project_id": None,
            "credentials_type": "service_account",  # service_account or user
            "oauth_scopes": [
                "https://www.googleapis.com/auth/gmail.readonly",
                "https://www.googleapis.com/auth/drive.readonly",
            ],
        }

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            "workspace_id": self.workspace_id,
            "deployment_mode": self.deployment_mode,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "integrations": self.integrations,
            "scheduler": self.scheduler,
            "uploads": self.uploads,
            "notifications": self.notifications,
            "google_cloud": self.google_cloud,
        }

    def save_to_file(self, file_path: str):
        """Save config to JSON file"""
        with open(file_path, "w") as f:
            json.dump(self.to_dict(), f, indent=2)

    @classmethod
    def load_from_file(cls, file_path: str) -> "DashboardConfig":
        """Load config from JSON file"""
        with open(file_path, "r") as f:
            data = json.load(f)

        config = cls(data["workspace_id"])
        config.deployment_mode = data.get("deployment_mode", DeploymentMode.SELF_HOSTED)
        config.integrations = data.get("integrations", config.integrations)
        config.scheduler = data.get("scheduler", config.scheduler)
        config.uploads = data.get("uploads", config.uploads)
        config.notifications = data.get("notifications", config.notifications)
        config.google_cloud = data.get("google_cloud", config.google_cloud)
        return config


class BulkUploadProcessor:
    """
    Process bulk uploads (ZIP files with multiple invoices)

    - Extract ZIP
    - Discover PDFs/JSONs
    - Deduplicate
    - Route to validation
    """

    def __init__(self, deduplicator=None):
        """Initialize processor"""
        self.deduplicator = deduplicator

    def process_zip(self, zip_path: str) -> Dict[str, Any]:
        """
        Process ZIP file containing multiple invoices

        Args:
            zip_path: Path to ZIP file

        Returns:
            {
                "total_files": int,
                "processed": int,
                "new": int,
                "duplicates": int,
                "errors": list,
                "invoices": list
            }
        """
        try:
            import zipfile
        except ImportError:
            return {"error": "zipfile not available"}

        result = {
            "total_files": 0,
            "processed": 0,
            "new": 0,
            "duplicates": 0,
            "errors": [],
            "invoices": [],
        }

        try:
            with zipfile.ZipFile(zip_path, "r") as zip_ref:
                # List all files
                all_files = zip_ref.namelist()
                result["total_files"] = len(all_files)

                # Process each file
                for filename in all_files:
                    if filename.endswith(".pdf"):
                        try:
                            # Read file
                            file_data = zip_ref.read(filename)

                            # Compute hash
                            file_hash = hashlib.sha256(file_data).hexdigest()

                            # Check for duplicate
                            is_new = True
                            if self.deduplicator:
                                is_new = self.deduplicator.register_invoice(
                                    file_hash,
                                    {"filename": filename},
                                    "zip_upload",
                                    datetime.utcnow(),
                                )

                            result["processed"] += 1
                            if is_new:
                                result["new"] += 1
                                result["invoices"].append({
                                    "filename": filename,
                                    "hash": file_hash,
                                    "size": len(file_data),
                                    "status": "new",
                                })
                            else:
                                result["duplicates"] += 1
                                result["invoices"].append({
                                    "filename": filename,
                                    "hash": file_hash,
                                    "status": "duplicate",
                                })

                        except Exception as e:
                            result["errors"].append(f"{filename}: {str(e)}")

        except Exception as e:
            result["error"] = str(e)

        return result

    def process_folder(self, folder_path: str) -> Dict[str, Any]:
        """Process folder containing invoice files"""
        result = {
            "total_files": 0,
            "processed": 0,
            "new": 0,
            "duplicates": 0,
            "errors": [],
            "invoices": [],
        }

        folder = Path(folder_path)
        if not folder.is_dir():
            result["error"] = f"Not a directory: {folder_path}"
            return result

        # Find all PDF files
        pdf_files = list(folder.glob("**/*.pdf"))
        result["total_files"] = len(pdf_files)

        for pdf_file in pdf_files:
            try:
                # Read file
                file_data = pdf_file.read_bytes()

                # Compute hash
                file_hash = hashlib.sha256(file_data).hexdigest()

                # Check for duplicate
                is_new = True
                if self.deduplicator:
                    is_new = self.deduplicator.register_invoice(
                        file_hash,
                        {"filename": pdf_file.name},
                        "folder_upload",
                        datetime.utcnow(),
                    )

                result["processed"] += 1
                if is_new:
                    result["new"] += 1
                    result["invoices"].append({
                        "filename": pdf_file.name,
                        "path": str(pdf_file),
                        "hash": file_hash,
                        "size": len(file_data),
                        "status": "new",
                    })
                else:
                    result["duplicates"] += 1

            except Exception as e:
                result["errors"].append(f"{pdf_file.name}: {str(e)}")

        return result


# Configuration templates for dashboard
CONFIG_TEMPLATES = {
    "cloud": {
        "deployment_mode": DeploymentMode.CLOUD,
        "description": "Cloud deployment - Automatrik manages infrastructure",
        "integrations": {
            "gmail": {"enabled": True, "configured": False},
            "drive": {"enabled": True, "configured": False},
            "local": {"enabled": False},
        },
        "features": ["Gmail", "Drive", "Dashboard", "API", "Webhooks"],
    },
    "self_hosted": {
        "deployment_mode": DeploymentMode.SELF_HOSTED,
        "description": "Self-hosted - Deploy on your own server",
        "integrations": {
            "gmail": {"enabled": True, "configured": False},
            "drive": {"enabled": True, "configured": False},
            "local": {"enabled": True, "configured": True},
        },
        "features": ["Gmail", "Drive", "Local Folders", "On-Premises", "Full Control"],
    },
}

# Example usage
if __name__ == "__main__":
    # Create config
    config = DashboardConfig("workspace_123")

    # Set to self-hosted
    config.deployment_mode = DeploymentMode.SELF_HOSTED

    # Enable integrations
    config.integrations["gmail"]["enabled"] = True
    config.integrations["drive"]["enabled"] = True
    config.integrations["local"]["enabled"] = True
    config.integrations["local"]["folders"] = [
        "/mnt/shared/invoices/inbox",
        "/mnt/shared/invoices/received",
    ]

    # Setup scheduler (Monday 8 AM)
    config.scheduler["enabled"] = True
    config.scheduler["frequency"] = "weekly"
    config.scheduler["day_of_week"] = "monday"
    config.scheduler["time"] = "08:00"
    config.scheduler["channels"] = ["gmail", "drive", "local"]

    # Enable notifications
    config.notifications["email_enabled"] = True
    config.notifications["email_address"] = "admin@company.com"
    config.notifications["slack_enabled"] = True
    config.notifications["slack_webhook"] = "https://hooks.slack.com/..."

    print("Configuration:")
    print(json.dumps(config.to_dict(), indent=2))

    # Bulk upload
    processor = BulkUploadProcessor()
    result = processor.process_zip("invoices.zip")
    print(f"\nBulk Upload Result:")
    print(f"Total: {result['total_files']}")
    print(f"New: {result['new']}")
    print(f"Duplicates: {result['duplicates']}")
