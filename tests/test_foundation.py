from unittest.mock import create_autospec

import pytest
from fastapi.testclient import TestClient

from app.extraction import BridgeExtractor, DriveReader, extract_from_drive
from app.main import app


def test_health_requires_no_external_services() -> None:
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_drive_document_reaches_bridge_and_printed_values_stay_intact() -> None:
    drive = create_autospec(DriveReader, instance=True)
    bridge = create_autospec(BridgeExtractor, instance=True)
    document = b"synthetic invoice bytes"
    printed = {"invoice_number": "SYN-001", "tax": "0.00", "due_date": None}
    drive.download.return_value = document
    bridge.extract.return_value = printed

    assert extract_from_drive(drive, bridge, "test-file", "application/pdf") == printed

    drive.download.assert_called_once_with("test-file")
    bridge.extract.assert_called_once_with(document, "application/pdf")


def test_failed_download_skips_bridge() -> None:
    drive = create_autospec(DriveReader, instance=True)
    bridge = create_autospec(BridgeExtractor, instance=True)
    drive.download.side_effect = TimeoutError("synthetic Drive timeout")

    with pytest.raises(TimeoutError, match="synthetic Drive timeout"):
        extract_from_drive(drive, bridge, "test-file", "application/pdf")

    bridge.extract.assert_not_called()


def test_bridge_failure_propagates_without_an_implicit_retry() -> None:
    drive = create_autospec(DriveReader, instance=True)
    bridge = create_autospec(BridgeExtractor, instance=True)
    drive.download.return_value = b"synthetic invoice bytes"
    bridge.extract.side_effect = TimeoutError("synthetic Bridge timeout")

    with pytest.raises(TimeoutError, match="synthetic Bridge timeout"):
        extract_from_drive(drive, bridge, "test-file", "application/pdf")

    bridge.extract.assert_called_once()
