"""Runtime settings for the isolated reviewer portal and billing admissions."""

import os
import json
import re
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
    raw = env.get(key)
    if isinstance(raw, str):
        raw = raw.strip()
    if raw is None or raw == "":
        value = default
    else:
        try:
            value = int(raw)
        except (ValueError, TypeError):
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
    synthetic_policy: str = "review"
    admin_demo_synthetic_sha256_allowlist: frozenset[str] = frozenset()
    global_daily_kobo: int = 10000
    global_monthly_kobo: int = 100000
    global_max_concurrent: int = 1
    admin_daily_kobo: int = 5000
    admin_monthly_kobo: int = 50000
    admin_daily_submissions: int = 10
    admin_max_concurrent: int = 1
    admin_reserve_kobo: int = 700
    demo_daily_kobo: int = 3500
    demo_monthly_kobo: int = 35000
    demo_reserve_kobo: int = 700
    daily_report_cron: str = "55 23 * * *"

    def __post_init__(self):
        for name in (
            "global_daily_kobo", "global_monthly_kobo", "global_max_concurrent",
            "admin_daily_kobo", "admin_monthly_kobo", "admin_daily_submissions",
            "admin_max_concurrent", "admin_reserve_kobo",
            "demo_daily_kobo", "demo_monthly_kobo", "demo_reserve_kobo",
            "daily_files", "max_concurrent",
        ):
            value = getattr(self, name)
            if type(value) is not int or value < 1:
                raise ValueError(f"{name} must be a positive integer")
        if self.global_monthly_kobo < self.global_daily_kobo:
            raise ValueError("global_monthly_kobo cannot be less than global_daily_kobo")
        if self.admin_monthly_kobo < self.admin_daily_kobo:
            raise ValueError("admin_monthly_kobo cannot be less than admin_daily_kobo")
        if self.demo_monthly_kobo < self.demo_daily_kobo:
            raise ValueError("demo_monthly_kobo cannot be less than demo_daily_kobo")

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
        raw_synthetic = (env.get("INVOICE_SYNTHETIC_POLICY") or "review").strip().lower()
        synthetic = raw_synthetic if raw_synthetic in {"review", "allow_demo"} else "review"
        raw_demo_hashes = env.get("ADMIN_DEMO_SYNTHETIC_SHA256_ALLOWLIST") or ""
        demo_hashes = frozenset(value.strip().lower() for value in raw_demo_hashes.split(",") if value.strip())
        if len(demo_hashes) > 100 or any(not re.fullmatch(r"[a-f0-9]{64}", value) for value in demo_hashes):
            raise ValueError("ADMIN_DEMO_SYNTHETIC_SHA256_ALLOWLIST must contain at most 100 SHA-256 digests")
        global_daily = integer(env, "GLOBAL_DAILY_BUDGET_NGN", 100, 1, 100000)
        global_monthly = integer(env, "GLOBAL_MONTHLY_BUDGET_NGN", 1000, global_daily, 1000000)
        global_concurrent = integer(env, "GLOBAL_MAX_CONCURRENT_JOBS", 1, 1, 100)
        daily = integer(env, "ADMIN_DAILY_BUDGET_NGN", 50, 1, 100000)
        monthly = integer(env, "ADMIN_MONTHLY_BUDGET_NGN", 500, daily, 1000000)
        reserve = integer(env, "ADMIN_RESERVATION_NGN", 7, 1, min(daily, global_daily))
        demo_daily = integer(env, "DEMO_DAILY_BUDGET_NGN", 35, 1, 100000)
        demo_monthly = integer(env, "DEMO_MONTHLY_BUDGET_NGN", 350, demo_daily, 1000000)
        demo_reserve = integer(env, "DEMO_RESERVATION_NGN", 7, 1, min(demo_daily, global_daily))
        return cls(
            admin_admission=admission,
            synthetic_policy=synthetic,
            admin_demo_synthetic_sha256_allowlist=demo_hashes,
            global_daily_kobo=global_daily * 100,
            global_monthly_kobo=global_monthly * 100,
            global_max_concurrent=global_concurrent,
            admin_daily_kobo=daily * 100,
            admin_monthly_kobo=monthly * 100,
            admin_daily_submissions=integer(env, "ADMIN_DAILY_SUBMISSION_LIMIT", 10, 1, 10000),
            admin_max_concurrent=integer(env, "ADMIN_MAX_CONCURRENT_JOBS", 1, 1, 100),
            admin_reserve_kobo=reserve * 100,
            demo_daily_kobo=demo_daily * 100,
            demo_monthly_kobo=demo_monthly * 100,
            demo_reserve_kobo=demo_reserve * 100,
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
