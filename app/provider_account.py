"""Private read-only Wekoya polling and the sanitized administrator snapshot."""

import json
import time
from datetime import datetime, timedelta, timezone

import httpx


def _counter(value):
    if type(value) is int and 0 <= value <= 10**14:
        return value
    if isinstance(value, str) and len(value) <= 14 and value.isascii() and value.isdecimal():
        return int(value)
    raise ValueError("Unrecognized provider account counter")


def _period(period):
    start, end = (datetime.fromisoformat(period[key]) for key in ("from", "to"))
    if (period["timezone"] != "UTC" or start.utcoffset() != timedelta(0)
            or end.utcoffset() != timedelta(0) or end - start != timedelta(days=30)):
        raise ValueError("Provider did not return a trailing 30-day UTC window")
    return start.isoformat(), end.isoformat()


def _read(path):
    try:
        data = json.loads(path.read_bytes())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def account_snapshot(root, now):
    saved = _read(root / "wekoya-account.json")
    observed = saved.get("observed_at")
    if type(observed) is not int:
        return {"availability": "unavailable", "freshness": "unavailable", "snapshot": None}
    try:
        fields = {name: _counter(saved[name]) for name in ("spendable_minor", "charged_minor", "requests")}
        start, end = _period({"from": saved["period_start"], "to": saved["period_end"], "timezone": "UTC"})
        timestamp = datetime.fromtimestamp(observed, timezone.utc).isoformat()
    except (KeyError, TypeError, ValueError, OverflowError, OSError):
        return {"availability": "unavailable", "freshness": "unavailable", "snapshot": None}
    return {
        "availability": "unavailable" if saved.get("failures") or now - observed > 1800 else "available",
        "freshness": "fresh" if 0 <= now - observed <= 1800 else "stale",
        "snapshot": {**fields, "currency": "NGN", "observed_at": timestamp,
                     "period_start": start, "period_end": end},
    }


class ProviderAccount:
    def __init__(self, root, bridge, clock):
        self.path = root / "wekoya-account.json"
        self.client = bridge.client
        self.base = bridge.url.removesuffix("/chat/completions")
        self.headers = {"Authorization": f"Bearer {bridge.api_key}"}
        self.clock = clock

    def _get(self, route, deadline):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise ValueError("Provider account refresh timed out")
        with self.client.stream("GET", self.base + route, headers=self.headers,
                                timeout=httpx.Timeout(min(5, remaining), connect=min(3, remaining)),
                                follow_redirects=False) as response:
            response.raise_for_status()
            body = bytearray()
            for chunk in response.iter_bytes():
                body.extend(chunk)
                if len(body) > 262144 or time.monotonic() > deadline:
                    raise ValueError("Provider account response exceeded its bounds")
        return json.loads(body)

    def refresh(self):
        previous = _read(self.path)
        now = int(self.clock())
        if type(previous.get("next_at")) is int and now < previous["next_at"]:
            return 0
        deadline = time.monotonic() + 10
        try:
            wallet, summary = self._get("/wallet", deadline), self._get("/usage/summary", deadline)
            if (wallet["currency"] != "NGN" or summary["currency"] != "NGN"
                    or summary["excluded_other_currency"] != 0):
                raise ValueError("Provider summaries must use NGN")
            start, end = _period(summary["range"])
            snapshot = {"spendable_minor": _counter(wallet["wallet"]["spendable_minor"]),
                        "charged_minor": _counter(summary["totals"]["charged_minor"]),
                        "requests": _counter(summary["totals"]["requests"]),
                        "period_start": start, "period_end": end, "observed_at": int(self.clock()),
                        "next_at": int(self.clock()) + 900, "failures": 0}
        except (httpx.HTTPError, KeyError, TypeError, ValueError):
            prior_failures = previous.get("failures")
            failures = min(prior_failures + 1, 5) if type(prior_failures) is int and prior_failures >= 0 else 1
            snapshot = {**previous, "failures": failures,
                        "next_at": int(self.clock()) + min(900, 60 * 2 ** (failures - 1))}
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(snapshot), encoding="utf-8")
        temporary.replace(self.path)
        return int(snapshot["failures"] == 0)
