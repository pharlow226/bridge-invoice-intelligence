"""Runtime settings for the isolated reviewer portal and billing admissions."""

import os
import json
from dataclasses import dataclass, field, replace
from zoneinfo import ZoneInfo


def flag(env, key, default=False):
    value = env.get(key, "").strip().lower()
    if not value:
        return default
    if value not in {"true", "false"}:
        raise ValueError(f"{key} must be true or false")
    return value == "true"


def integer(env, key, default, low, high):
    try:
        value = int(env.get(key) or default)
    except ValueError:
        raise ValueError(f"{key} must be an integer") from None
    if not low <= value <= high:
        raise ValueError(f"{key} outside supported range")
    return value


@dataclass(frozen=True)
class RuntimeSettings:
    admin_email: str = "samuel@faloyesamuel.com"
    admin_password: str = field(default="", repr=False)
    demo_email: str = "demo@faloyesamuel.com"
    demo_password: str = field(default="", repr=False)
    session_secret: str = field(default="", repr=False)
    session_hours: int = 8
    enabled: bool = True
    live_inference: bool = False
    batch_enabled: bool = False
    max_files: int = 3
    daily_files: int = 5
    max_file_bytes: int = 5_000_000
    max_pages: int = 5
    max_concurrent: int = 1
    retention_hours: int = 24
    timezone: str = "Africa/Lagos"
    drive_scan_minutes: int = 5
    gmail_scan_minutes: int = 5
    batch_submit_minutes: int = 60
    batch_poll_minutes: int = 5
    retry_minutes: int = 30
    admin_admission: str = "demo"
    admin_daily_kobo: int = 5000
    admin_monthly_kobo: int = 50000
    admin_daily_submissions: int = 10
    admin_max_concurrent: int = 1
    admin_reserve_kobo: int = 700
    daily_report_cron: str = "55 23 * * *"

    def with_portal_auth(self, path):
        """Load web-only credentials without falling back to shared environment values."""
        try:
            credentials = json.loads(path.read_text(encoding="utf-8"))
            admin = credentials["ADMIN_PASSWORD"]
            reviewer = credentials["DEMO_PASSWORD"]
            secret = credentials["SESSION_SECRET"]
            if not all(isinstance(value, str) for value in (admin, reviewer, secret)):
                raise ValueError
            if not (16 <= len(admin) <= 256 and 16 <= len(reviewer) <= 256
                    and admin != reviewer and len(secret) >= 32):
                raise ValueError
        except (OSError, ValueError, KeyError, TypeError):
            raise ValueError("Invalid or unavailable web authentication file") from None
        return replace(self, admin_password=admin, demo_password=reviewer, session_secret=secret)

    @classmethod
    def from_env(cls, env=None):
        env = os.environ if env is None else env
        session_secret = env.get("SESSION_SECRET", "")
        if session_secret and len(session_secret) < 32:
            raise ValueError("SESSION_SECRET requires at least 32 characters")
        if flag(env, "WEKOYA_AUTO_RETRY"):
            raise ValueError("WEKOYA_AUTO_RETRY must remain false")
        if (env.get("WEKOYA_CURRENCY") or "NGN").upper() != "NGN":
            raise ValueError("WEKOYA_CURRENCY must be NGN")
        zone = env.get("APP_TIMEZONE") or "Africa/Lagos"
        ZoneInfo(zone)
        admission = env.get("ADMIN_INVOICE_ADMISSION") or "demo"
        if admission not in {"demo", "authorized"}:
            raise ValueError("ADMIN_INVOICE_ADMISSION must be demo or authorized")
        daily = integer(env, "ADMIN_DAILY_BUDGET_NGN", 50, 1, 100000)
        monthly = integer(env, "ADMIN_MONTHLY_BUDGET_NGN", 500, daily, 1000000)
        reserve = integer(env, "ADMIN_RESERVATION_NGN", 7, 1, daily)
        return cls(
            admin_admission=admission,
            admin_daily_kobo=daily * 100,
            admin_monthly_kobo=monthly * 100,
            admin_daily_submissions=integer(env, "ADMIN_DAILY_SUBMISSION_LIMIT", 10, 1, 10000),
            admin_max_concurrent=integer(env, "ADMIN_MAX_CONCURRENT_JOBS", 1, 1, 100),
            admin_reserve_kobo=reserve * 100,
            admin_email=env.get("ADMIN_EMAIL") or cls.admin_email,
            admin_password=env.get("ADMIN_PASSWORD", ""),
            demo_email=env.get("DEMO_EMAIL") or cls.demo_email,
            demo_password=env.get("DEMO_PASSWORD", ""),
            session_secret=session_secret,
            session_hours=integer(env, "SESSION_EXPIRY_HOURS", 8, 1, 24),
            enabled=flag(env, "DEMO_ENABLED", True),
            live_inference=flag(env, "DEMO_LIVE_INFERENCE_ENABLED"),
            batch_enabled=flag(env, "WEKOYA_BATCH_ENABLED"),
            max_files=integer(env, "DEMO_MAX_FILES_PER_UPLOAD", 3, 1, 10),
            daily_files=integer(env, "DEMO_MAX_FILES_PER_DAY", 5, 1, 100),
            max_file_bytes=integer(env, "DEMO_MAX_FILE_SIZE_MB", 5, 1, 20) * 1_000_000,
            max_pages=integer(env, "DEMO_MAX_PDF_PAGES", 5, 1, 30),
            max_concurrent=integer(env, "DEMO_MAX_CONCURRENT_JOBS", 1, 1, 10),
            retention_hours=integer(env, "DEMO_RETENTION_HOURS", 24, 1, 168),
            timezone=zone,
            drive_scan_minutes=integer(env, "DRIVE_SCAN_INTERVAL_MINUTES", 5, 1, 1440),
            gmail_scan_minutes=integer(env, "GMAIL_SCAN_INTERVAL_MINUTES", 5, 1, 1440),
            batch_submit_minutes=integer(env, "BATCH_SUBMIT_INTERVAL_MINUTES", 60, 1, 1440),
            batch_poll_minutes=integer(env, "BATCH_POLL_INTERVAL_MINUTES", 5, 1, 1440),
            retry_minutes=integer(env, "RETRY_INTERVAL_MINUTES", 30, 1, 1440),
            daily_report_cron=env.get("DAILY_REPORT_CRON") or "55 23 * * *",
        )
