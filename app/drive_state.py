"""Local durable record for Drive operations on a single pilot host."""

import json
import os
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile

from filelock import FileLock


class DriveState:
    def __init__(self, path: Path, root_id: str):
        self.path = path
        self.root_id = root_id

    @contextmanager
    def locked(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with FileLock(str(self.path) + ".lock", timeout=90):
            if self.path.exists():
                self.values = json.loads(self.path.read_text(encoding="utf-8"))
            else:
                self.values = {"root_id": self.root_id, "folders": {}, "pending": {}}
            if self.values["root_id"] != self.root_id:
                raise ValueError("Local Drive state belongs to a different configured root")
            yield self.values

    def save(self):
        temporary = None
        try:
            with NamedTemporaryFile(
                "w", dir=self.path.parent, encoding="utf-8", delete=False,
            ) as handle:
                temporary = Path(handle.name)
                json.dump(self.values, handle, indent=2)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, self.path)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
