"""Synchronous Bridge Chat Completions adapter."""

import base64
import json
import os
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from time import perf_counter
from urllib.parse import urlsplit

import httpx

DEFAULT_BASE_URL = "https://wekoya-api.wekoya.tech/v1"
DOCUMENT_TYPES = frozenset({"application/pdf", "image/jpeg"})


class BridgeError(RuntimeError):
    def __init__(self, kind: str, status: int | None = None, latency_ms: int | None = None, *, receipt=None):
        super().__init__(kind)
        self.kind = kind
        self.status = status
        self.latency_ms = latency_ms
        self.receipt = receipt


@dataclass(frozen=True)
class BridgeResult:
    extraction: dict
    latency_ms: int | None
    model: str | None
    request_id: str | None
    usage: dict[str, int]
    cost_ngn: str | None


def _cost_ngn(payload: dict, headers: httpx.Headers) -> str | None:
    billing = payload.get("wekoya")
    value = headers.get("X-Bridge-Cost")
    if isinstance(billing, dict):
        if billing.get("currency") not in (None, "NGN"):
            return None
        if billing.get("cost") is not None:
            value = billing["cost"]
    try:
        amount = Decimal(str(value))
    except InvalidOperation:
        return None
    return str(amount) if amount.is_finite() and amount >= 0 else None


def _reject_constant(value: str) -> None:
    raise ValueError("Non-JSON constant")


class BridgeClient:
    def __init__(self, *, client: httpx.Client, api_key: str, base_url: str, model: str, prompt: str):
        url = urlsplit(base_url)
        if url.scheme != "https" or not url.hostname or url.username or url.password or url.query or url.fragment:
            raise ValueError("WEKOYA_BASE_URL must be an HTTPS API base URL")
        if not api_key.strip() or not model.strip() or not prompt.strip():
            raise ValueError("Bridge API key, model and extraction prompt are required")
        self.client = client
        self.url = base_url.rstrip("/") + "/chat/completions"
        self.api_key = api_key.strip()
        self.model = model.strip()
        self.prompt = prompt

    @classmethod
    def from_environment(cls, client: httpx.Client, prompt: str) -> "BridgeClient":
        # Hosted Compose supplies the key through a worker-only read-only mount.
        key_file = os.getenv("WEKOYA_API_KEY_FILE")
        if key_file:
            from pathlib import Path
            try:
                api_key = Path(key_file).read_text(encoding="utf-8").strip()
            except OSError:
                raise ValueError("Worker Wekoya credential file is unavailable") from None
        else:
            api_key = os.getenv("WEKOYA_API_KEY", "")
        return cls(
            client=client,
            api_key=api_key,
            base_url=os.getenv("WEKOYA_BASE_URL") or DEFAULT_BASE_URL,
            model=os.getenv("WEKOYA_MODEL", ""),
            prompt=prompt,
        )

    def extract(self, document: bytes, media_type: str) -> dict:
        return self.complete(document, media_type).extraction

    def request_body(self, document: bytes, media_type: str, *, filename: str = "invoice.pdf") -> dict:
        if media_type not in DOCUMENT_TYPES or not document:
            raise BridgeError("unsupported_or_empty_document")
        data = f"data:{media_type};base64," + base64.b64encode(document).decode("ascii")
        attachment = (
            {"type": "file", "file": {"filename": filename, "file_data": data}}
            if media_type == "application/pdf"
            else {"type": "image_url", "image_url": {"url": data}}
        )
        return {
            "model": self.model,
            "messages": [
                {"role": "system", "content": self.prompt},
                {"role": "user", "content": [
                    {"type": "text", "text": "Extract this supplier invoice as JSON."}, attachment,
                ]},
            ],
            "response_format": {"type": "json_object"},
            "max_tokens": 1500,
        }
    def complete(self, document: bytes, media_type: str, *, filename: str = "invoice.pdf", on_prepared=None) -> BridgeResult:
        prepared = perf_counter()
        request = self.request_body(document, media_type, filename=filename)
        if on_prepared:
            on_prepared(round((perf_counter() - prepared) * 1000))
        start = perf_counter()
        try:
            response = self.client.post(
                self.url, headers={"Authorization": f"Bearer {self.api_key}"}, json=request,
                timeout=httpx.Timeout(connect=10, read=90, write=30, pool=5),
                follow_redirects=False,
            )
        except httpx.TimeoutException:
            raise BridgeError("timeout", latency_ms=round((perf_counter() - start) * 1000)) from None
        except httpx.RequestError:
            raise BridgeError("transport_error", latency_ms=round((perf_counter() - start) * 1000)) from None

        latency = round((perf_counter() - start) * 1000)
        if not response.is_success:
            kind = {
                401: "authentication_failed", 403: "access_denied",
                402: "insufficient_balance", 429: "rate_limited",
            }.get(response.status_code, "http_error")
            try:
                payload = response.json(parse_float=Decimal)
            except ValueError:
                payload = {}
            raise BridgeError(kind, response.status_code, latency,
                              receipt=completion_metadata(payload, response.headers, latency))
        try:
            payload = response.json(parse_float=Decimal)
        except ValueError:
            raise BridgeError("invalid_response", response.status_code, latency,
                              receipt=completion_metadata({}, response.headers, latency)) from None
        return parse_completion(payload, response.headers, latency)


def parse_completion(payload, headers, latency):
    try:
        choice = payload["choices"][0]
        if choice.get("finish_reason") != "stop":
            raise ValueError("Incomplete completion")
        extraction = json.loads(choice["message"]["content"], parse_constant=_reject_constant)
        if not isinstance(extraction, dict):
            raise ValueError("Expected a JSON object")
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        raise BridgeError("invalid_response", latency_ms=latency,
                          receipt=completion_metadata(payload, headers, latency)) from None

    return BridgeResult(extraction=extraction, **completion_metadata(payload, headers, latency))


def completion_metadata(payload, headers, latency):
    payload = payload if isinstance(payload, dict) else {}
    usage = payload.get("usage")
    model = payload.get("model")
    request_id = headers.get("x-request-id") or payload.get("id")
    return dict(
        latency_ms=latency,
        model=model if isinstance(model, str) else None,
        request_id=request_id if isinstance(request_id, str) else None,
        usage={key: usage[key] for key in ("prompt_tokens", "completion_tokens", "total_tokens")
               if isinstance(usage, dict) and type(usage.get(key)) is int and usage[key] >= 0},
        cost_ngn=_cost_ngn(payload, headers),
    )
