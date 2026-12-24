#!/usr/bin/env python3
"""
Invoice Intake Scheduler for Release 3 (Cloud Edition)

Automatic scanning of Gmail, Google Drive, local folders on schedule.
Configuration via dashboard - no code changes.

Schedules:
- Hourly (every hour)
- Daily (8 AM / configurable)
- Weekly (Monday 8 AM / configurable)
- Manual (on-demand)
"""

from datetime import datetime, timedelta
from typing import Dict, List, Any, Callable
import enum


class ScheduleFrequency(str, enum.Enum):
    """Schedule frequency options"""

    HOURLY = "hourly"
    DAILY = "daily"
    WEEKLY = "weekly"
    MANUAL = "manual"


class ScheduleConfig:
    """
    Schedule configuration for intake

    Example:
    {
        "enabled": True,
        "frequency": "daily",
        "time": "08:00",  # 8 AM
        "timezone": "UTC",
        "channels": ["gmail", "drive", "local"],
        "retry_failed": True,
        "retry_max_attempts": 3,
    }
    """

    def __init__(self, config: Dict[str, Any]):
        """Initialize schedule config"""
        self.enabled = config.get("enabled", True)
        self.frequency = ScheduleFrequency(config.get("frequency", "daily"))
        self.time = config.get("time", "08:00")
        self.timezone = config.get("timezone", "UTC")
        self.channels = config.get("channels", ["gmail", "drive", "local"])
        self.retry_failed = config.get("retry_failed", True)
        self.retry_max_attempts = config.get("retry_max_attempts", 3)

    def should_run_now(self) -> bool:
        """Check if schedule should run now"""
        now = datetime.utcnow()

        if not self.enabled:
            return False

        if self.frequency == ScheduleFrequency.HOURLY:
            return True  # Always ready (call hourly)

        elif self.frequency == ScheduleFrequency.DAILY:
            # Check if it's past the scheduled time today
            scheduled_hour, scheduled_minute = map(int, self.time.split(":"))
            scheduled_time = now.replace(hour=scheduled_hour, minute=scheduled_minute, second=0)
            return now >= scheduled_time

        elif self.frequency == ScheduleFrequency.WEEKLY:
            # Check if it's the right day and time
            # Assuming Monday = 0
            if now.weekday() == 0:  # Monday
                scheduled_hour, scheduled_minute = map(int, self.time.split(":"))
                scheduled_time = now.replace(hour=scheduled_hour, minute=scheduled_minute, second=0)
                return now >= scheduled_time

        return False


class InvoiceIntakeScheduler:
    """
    Scheduler for automatic invoice intake

    Runs intake process on schedule:
    - Scans Gmail inbox
    - Checks Google Drive folder
    - Monitors local folders
    - Deduplicates
    - Routes to validation
    """

    def __init__(self, intake_callback: Callable, config: Dict[str, Any]):
        """
        Initialize scheduler

        Args:
            intake_callback: Function to call when schedule fires
                            Receives: channels_to_check, timestamp
            config: Schedule configuration
        """
        self.intake_callback = intake_callback
        self.config = ScheduleConfig(config)
        self.last_run: Dict[str, datetime] = {}
        self.run_history: List[Dict[str, Any]] = []

    def check_and_run(self) -> Dict[str, Any]:
        """
        Check if schedule should run and execute if needed

        Returns:
            {
                "ran": bool,
                "next_scheduled": datetime,
                "result": {...}
            }
        """
        should_run = self.config.should_run_now()

        if should_run:
            return self._execute_intake()
        else:
            return {
                "ran": False,
                "next_scheduled": self._get_next_scheduled_time(),
            }

    def _execute_intake(self) -> Dict[str, Any]:
        """Execute intake process"""
        start_time = datetime.utcnow()

        try:
            # Call intake callback
            result = self.intake_callback(
                channels=self.config.channels,
                timestamp=start_time,
            )

            execution = {
                "ran": True,
                "timestamp": start_time,
                "duration_seconds": (datetime.utcnow() - start_time).total_seconds(),
                "status": "success",
                "invoices_found": result.get("invoices_found", 0),
                "invoices_new": result.get("invoices_new", 0),
                "invoices_duplicate": result.get("invoices_duplicate", 0),
                "errors": result.get("errors", []),
            }

            # Record in history
            self.run_history.append(execution)
            self.last_run[str(start_time)] = start_time

            return execution

        except Exception as e:
            execution = {
                "ran": True,
                "timestamp": start_time,
                "status": "error",
                "error": str(e),
            }
            self.run_history.append(execution)
            return execution

    def _get_next_scheduled_time(self) -> datetime:
        """Calculate next scheduled run time"""
        now = datetime.utcnow()

        if self.config.frequency == ScheduleFrequency.HOURLY:
            return now + timedelta(hours=1)

        elif self.config.frequency == ScheduleFrequency.DAILY:
            scheduled_hour, scheduled_minute = map(int, self.config.time.split(":"))
            next_run = now.replace(hour=scheduled_hour, minute=scheduled_minute, second=0)

            if next_run <= now:
                next_run += timedelta(days=1)

            return next_run

        elif self.config.frequency == ScheduleFrequency.WEEKLY:
            scheduled_hour, scheduled_minute = map(int, self.config.time.split(":"))

            # Find next Monday
            days_until_monday = (7 - now.weekday()) % 7
            next_run = now + timedelta(days=days_until_monday)
            next_run = next_run.replace(hour=scheduled_hour, minute=scheduled_minute, second=0)

            return next_run

        return now

    def get_schedule_info(self) -> Dict[str, Any]:
        """Get current schedule information"""
        return {
            "enabled": self.config.enabled,
            "frequency": self.config.frequency.value,
            "time": self.config.time,
            "channels": self.config.channels,
            "next_scheduled": self._get_next_scheduled_time().isoformat(),
            "last_run": self.run_history[-1] if self.run_history else None,
            "run_count": len(self.run_history),
            "success_count": sum(1 for r in self.run_history if r["status"] == "success"),
            "failure_count": sum(1 for r in self.run_history if r["status"] == "error"),
        }

    def get_run_history(self, limit: int = 20) -> List[Dict[str, Any]]:
        """Get recent run history"""
        return self.run_history[-limit:]


# Example configuration for dashboard
SCHEDULER_CONFIG_TEMPLATE = {
    "enabled": True,
    "frequency": "daily",  # hourly, daily, weekly
    "time": "08:00",  # For daily/weekly
    "timezone": "UTC",
    "channels": ["gmail", "drive", "local"],
    "retry_failed": True,
    "retry_max_attempts": 3,
    "notifications": {
        "email_on_complete": True,
        "email_on_error": True,
        "slack_webhook": "https://hooks.slack.com/...",  # Optional
    },
}

# Example usage
if __name__ == "__main__":
    def mock_intake_callback(channels, timestamp):
        """Mock intake function"""
        return {
            "invoices_found": 5,
            "invoices_new": 3,
            "invoices_duplicate": 2,
            "errors": [],
        }

    # Create scheduler
    config = {
        "enabled": True,
        "frequency": "daily",
        "time": "08:00",
        "channels": ["gmail", "drive"],
    }

    scheduler = InvoiceIntakeScheduler(mock_intake_callback, config)

    # Check and run
    result = scheduler.check_and_run()
    print(f"Result: {result}")

    # Get schedule info
    info = scheduler.get_schedule_info()
    print(f"\nSchedule Info:")
    print(f"  Frequency: {info['frequency']}")
    print(f"  Next scheduled: {info['next_scheduled']}")
    print(f"  Run count: {info['run_count']}")
