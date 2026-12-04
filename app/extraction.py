from collections.abc import Mapping
from typing import Protocol


class DriveReader(Protocol):
    def download(self, file_id: str) -> bytes: ...


class BridgeExtractor(Protocol):
    def extract(self, document: bytes, media_type: str) -> Mapping[str, object]: ...


def extract_from_drive(
    drive: DriveReader,
    bridge: BridgeExtractor,
    file_id: str,
    media_type: str,
) -> Mapping[str, object]:
    """Hand the original document to the injected extractor and return its raw fields."""
    document = drive.download(file_id)
    return bridge.extract(document, media_type)
