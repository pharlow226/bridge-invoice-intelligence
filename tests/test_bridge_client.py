import base64
import json
import sys
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest

from app.bridge_client import BridgeClient, BridgeError
from app.bridge_smoke import check_fixture_arithmetic, main
from app.invoice_contract import CATEGORIES, InvoiceExtraction, bridge_schema


@pytest.mark.parametrize("mime", ["application/pdf", "image/jpeg"])
def test_bridge_transmits_exact_bytes_and_returns_usage(monkeypatch, mime):
    document = b"synthetic document bytes\x00\xff"
    monkeypatch.setenv("WEKOYA_API_KEY", "test-key")
    monkeypatch.setenv("WEKOYA_BASE_URL", "https://bridge.example/v1/")
    monkeypatch.setenv("WEKOYA_MODEL", "test-model")

    def respond(request):
        assert str(request.url) == "https://bridge.example/v1/chat/completions"
        assert request.headers["authorization"] == "Bearer test-key"
        assert request.extensions["timeout"] == {"connect": 10, "read": 90, "write": 30, "pool": 5}
        body = json.loads(request.content)
        assert body["model"] == "test-model"
        assert body["response_format"] == {"type": "json_object"}
        attachment = body["messages"][1]["content"][1]
        if mime == "application/pdf":
            assert attachment["type"] == "file"
            data_url = attachment["file"]["file_data"]
        else:
            assert attachment["type"] == "image_url"
            data_url = attachment["image_url"]["url"]
        prefix, encoded = data_url.split(",", 1)
        assert prefix == f"data:{mime};base64"
        assert base64.b64decode(encoded, validate=True) == document
        return httpx.Response(200, headers={"x-request-id": "test-request"}, json={
            "model": "returned-model", "choices": [
                {"finish_reason": "stop", "message": {"content": '{"total":"010.00","tax":null}'}}
            ],
            "usage": {"prompt_tokens": 12, "completion_tokens": 5, "total_tokens": 17},
            "wekoya": {"cost": "0.125", "currency": "NGN"},
        })

    with httpx.Client(transport=httpx.MockTransport(respond)) as http:
        result = BridgeClient.from_environment(http, "Return JSON.").complete(document, mime)
    assert result.extraction == {"total": "010.00", "tax": None}
    assert result.latency_ms >= 0
    assert result.model == "returned-model"
    assert result.request_id == "test-request"
    assert result.usage == {"prompt_tokens": 12, "completion_tokens": 5, "total_tokens": 17}
    assert result.cost_ngn == "0.125"


@pytest.mark.parametrize(("status", "kind"), [
    (401, "authentication_failed"), (402, "insufficient_balance"), (403, "access_denied"),
    (429, "rate_limited"), (302, "http_error"), (503, "http_error"),
])
def test_bridge_does_not_repeat_http_errors(status, kind):
    calls = []

    def respond(request):
        calls.append(request)
        return httpx.Response(status, headers={"location": "https://other.example"}, text="secret details")

    with httpx.Client(transport=httpx.MockTransport(respond), follow_redirects=True) as http:
        bridge = make_bridge(http)
        with pytest.raises(BridgeError, match=f"^{kind}$") as error:
            bridge.extract(b"fixture", "application/pdf")
    assert error.value.status == status
    assert len(calls) == 1


def make_bridge(http):
    return BridgeClient(client=http, api_key="test-key", model="test-model",
                        base_url="https://bridge.example/v1", prompt="Return JSON.")


@pytest.mark.parametrize(("failure", "kind"), [
    (httpx.ReadTimeout, "timeout"), (httpx.ConnectError, "transport_error"),
])
def test_bridge_transport_failure_has_no_retry_or_sensitive_message(failure, kind):
    calls = []

    def fail(request):
        calls.append(request)
        raise failure("secret details", request=request)

    with httpx.Client(transport=httpx.MockTransport(fail)) as http:
        with pytest.raises(BridgeError, match=f"^{kind}$"):
            make_bridge(http).extract(b"fixture", "application/pdf")
    assert len(calls) == 1


@pytest.mark.parametrize(("content", "finish"), [
    ("no json", "stop"), ("[]", "stop"), ('{"value": NaN}', "stop"), ("{}", "length"),
])
def test_bridge_rejects_invalid_or_incomplete_response(content, finish):
    response = {"choices": [{"finish_reason": finish, "message": {"content": content}}]}
    with httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(200, json=response))) as http:
        with pytest.raises(BridgeError, match="invalid_response"):
            make_bridge(http).extract(b"fixture", "application/pdf")


def test_unknown_usage_and_cost_remain_unknown():
    response = {"choices": [{"finish_reason": "stop", "message": {"content": "{}"}}]}
    with httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(200, json=response))) as http:
        result = make_bridge(http).complete(b"fixture", "application/pdf")
    assert result.usage == {}
    assert result.cost_ngn is None


def test_smoke_requires_explicit_approval(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["smoke", "--categories-file", "missing.json"])
    with patch("app.bridge_smoke.httpx.Client") as client, pytest.raises(SystemExit, match="2"):
        main()
    client.assert_not_called()


def test_approved_smoke_uses_fixture_once_and_keeps_private_receipt(monkeypatch, tmp_path):
    source = Path(__file__).resolve().parents[1] / "evaluation"
    for relative in ("metadata/cases.json", "practice/documents/invoice-001.pdf",
                     "practice/expected_answers/invoice-001.json"):
        destination = tmp_path / "evaluation" / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes((source / relative).read_bytes())
    category_file = tmp_path / "categories.json"
    category_file.write_text(json.dumps(CATEGORIES), encoding="utf-8")
    drive_pdf = tmp_path / "downloaded.pdf"
    drive_pdf.write_bytes((source / "practice/documents/invoice-001.pdf").read_bytes())
    monkeypatch.setattr("app.bridge_smoke.ROOT", tmp_path)
    monkeypatch.setattr(sys, "argv", [
        "smoke", "--categories-file", str(category_file), "--pdf", str(drive_pdf), "--approve-live",
    ])
    monkeypatch.setenv("WEKOYA_API_KEY", "test-key")
    monkeypatch.setenv("WEKOYA_MODEL", "test-model")
    requests = []

    def respond(request):
        requests.append(request)
        expected = json.loads((source / "practice/expected_answers/invoice-001.json").read_text(encoding="utf-8"))
        expected["category"] = "Materials and Stock"
        return httpx.Response(200, json={"choices": [
            {"finish_reason": "stop", "message": {"content": json.dumps(expected)}}
        ]})

    with patch("app.bridge_smoke.httpx.HTTPTransport", side_effect=lambda **_: httpx.MockTransport(respond)) as transport:
        main()
        transport.assert_called_once_with(retries=0)
        with pytest.raises(SystemExit, match="2"):
            main()
    assert len(requests) == 1
    receipt = json.loads((tmp_path / "data/bridge-smoke-invoice-001.json").read_text(encoding="utf-8"))
    assert receipt["field_mismatches_excluding_category"] == []
    assert receipt["category_in_canonical_enum"]
    assert receipt["schema_errors"] == []
    assert all(receipt["printed_arithmetic"].values())
    assert check_fixture_arithmetic({"subtotal": "NaN"}) == {"printed_arithmetic_checkable": False}


def test_invoice_schema_preserves_null_zero_and_required_keys():
    from pydantic import ValidationError

    path = Path(__file__).resolve().parents[1] / "evaluation/practice/expected_answers/invoice-001.json"
    invoice = json.loads(path.read_text(encoding="utf-8"))
    invoice.update(category="Materials and Stock", due_date=None, tax="0.00")
    invoice["line_items"][0]["quantity"] = None
    invoice["ambiguous_fields"] = [{"field": "line_items[0].quantity", "reason": "Unreadable"}]
    parsed = InvoiceExtraction.model_validate(invoice).model_dump()
    assert parsed == invoice
    for change in ({"tax": ""}, {"tax": 0}, {"category": "Unknown"}, {"review_required": "false"}):
        with pytest.raises(ValidationError):
            InvoiceExtraction.model_validate(invoice | change)
    with pytest.raises(ValidationError):
        InvoiceExtraction.model_validate({key: value for key, value in invoice.items() if key != "tax"})
    schema = bridge_schema()
    assert set(schema["required"]) == set(invoice)
    assert schema["properties"]["category"]["enum"] == list(CATEGORIES)
    assert {"type": "null"} in schema["properties"]["tax"]["anyOf"]
    assert "properties" in schema["properties"]["line_items"]["items"]
