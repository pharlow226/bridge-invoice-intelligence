from unittest.mock import MagicMock, Mock, patch

import pytest

from app.drive_client import DRIVE_SCOPE, FOLDER_MIME_TYPE, FOLDER_NAMES, DriveClient


@pytest.fixture
def client():
    service = MagicMock()
    drive = DriveClient(service, "test-root")
    return drive, service.files.return_value


@pytest.mark.parametrize(("mode", "variable", "loader"), [
    ("oauth", "GOOGLE_DRIVE_OAUTH_TOKEN_FILE", "google.oauth2.credentials.Credentials.from_authorized_user_file"),
    ("service_account", "GOOGLE_APPLICATION_CREDENTIALS",
     "google.oauth2.service_account.Credentials.from_service_account_file"),
])
def test_drive_selects_explicit_authentication(monkeypatch, mode, variable, loader):
    monkeypatch.setenv("GOOGLE_DRIVE_ROOT_ID", "test-root")
    monkeypatch.setenv("GOOGLE_DRIVE_AUTH_MODE", mode)
    monkeypatch.setenv(variable, "test-config.json")
    with patch(loader) as credentials, patch("googleapiclient.discovery.build") as build:
        drive = DriveClient.from_environment()
    credentials.assert_called_once_with("test-config.json", scopes=[DRIVE_SCOPE])
    build.assert_called_once_with("drive", "v3", credentials=credentials.return_value, cache_discovery=False)
    assert drive.root_id == "test-root"


def test_drive_rejects_account_root_without_contacting_google(monkeypatch):
    monkeypatch.setenv("GOOGLE_DRIVE_ROOT_ID", "root")
    with patch("googleapiclient.discovery.build") as build, pytest.raises(ValueError, match="dedicated"):
        DriveClient.from_environment()
    build.assert_not_called()


def test_drive_rejects_trashed_root(client):
    drive, files = client
    files.get.return_value.execute.return_value = {"mimeType": FOLDER_MIME_TYPE, "trashed": True}
    with pytest.raises(ValueError, match="active folder"):
        drive.resolve_root()
    assert files.get.call_args.kwargs["fileId"] == "test-root"


def test_drive_creates_only_missing_workflow_folder_and_reuses_it(client, tmp_path):
    drive, files = client
    state = tmp_path / "drive.json"
    files.get.return_value.execute.return_value = {
        "id": "test-root", "mimeType": FOLDER_MIME_TYPE, "driveId": "shared-drive",
        "name": "Bridge Invoice Intelligence",
    }
    folders = [{"id": f"folder-{index}", "name": name} for index, name in enumerate(FOLDER_NAMES)]
    files.list.return_value.execute.side_effect = [{"files": folders[:-1]}, {"files": folders}]
    files.generateIds.return_value.execute.return_value = {"ids": [folders[-1]["id"]]}
    files.create.return_value.execute.return_value = {
        **folders[-1], "mimeType": FOLDER_MIME_TYPE, "parents": ["test-root"],
    }
    assert drive.ensure_subfolders(state) == drive.ensure_subfolders(state)
    files.create.assert_called_once_with(
        body={"id": folders[-1]["id"], "name": FOLDER_NAMES[-1],
              "mimeType": FOLDER_MIME_TYPE, "parents": ["test-root"]},
        fields="id,name,mimeType,parents,driveId,trashed,size,md5Checksum,modifiedTime", supportsAllDrives=True,
    )
    assert files.list.call_args.kwargs["driveId"] == "shared-drive"


def test_drive_rejects_duplicate_folders_before_creation(client, tmp_path):
    drive, files = client
    files.get.return_value.execute.return_value = {
        "id": "test-root", "mimeType": FOLDER_MIME_TYPE, "name": "Bridge Invoice Intelligence",
    }
    files.list.return_value.execute.return_value = {"files": [
        {"id": "first", "name": FOLDER_NAMES[0]}, {"id": "second", "name": FOLDER_NAMES[0]},
    ]}
    with pytest.raises(ValueError, match="Duplicate"):
        drive.ensure_subfolders(tmp_path / "drive.json")
    files.create.assert_not_called()


def test_drive_restarts_with_same_reserved_id_after_timeout(client, tmp_path):
    from googleapiclient.errors import HttpError
    from httplib2 import Response

    drive, files = client
    state = tmp_path / "drive.json"
    root = {
        "id": "test-root", "mimeType": FOLDER_MIME_TYPE, "name": "Bridge Invoice Intelligence",
    }
    created = {"id": "reserved-id", "name": FOLDER_NAMES[-1],
               "mimeType": FOLDER_MIME_TYPE, "parents": ["test-root"]}
    files.get.return_value.execute.side_effect = [root, root, created]
    files.list.return_value.execute.return_value = {
        "files": [{"id": f"folder-{i}", "name": name} for i, name in enumerate(FOLDER_NAMES[:-1])],
    }
    files.generateIds.return_value.execute.return_value = {"ids": ["reserved-id"]}
    files.create.return_value.execute.side_effect = [
        TimeoutError, HttpError(Response({"status": "409"}), b'{"error":{"message":"Exists"}}'),
    ]
    with pytest.raises(TimeoutError):
        drive.ensure_subfolders(state)
    assert drive.ensure_subfolders(state)[FOLDER_NAMES[-1]] == "reserved-id"
    assert [call.kwargs["body"]["id"] for call in files.create.call_args_list] == ["reserved-id"] * 2
    files.generateIds.assert_called_once()


def test_drive_lists_all_invoice_pages_and_downloads_original_bytes(client):
    drive, files = client
    files.get.return_value.execute.return_value = {
        "id": "incoming", "mimeType": FOLDER_MIME_TYPE, "parents": ["test-root"],
        "name": FOLDER_NAMES[0],
    }
    files.list.return_value.execute.side_effect = [
        {"files": [{"id": "pdf"}], "nextPageToken": "next"}, {"files": [{"id": "jpeg"}]},
    ]
    assert drive.discover_invoices("incoming") == [{"id": "pdf"}, {"id": "jpeg"}]
    request = files.list.call_args.kwargs
    assert request["pageToken"] == "next"
    assert all(term in request["q"] for term in ("'incoming' in parents", "application/pdf", "image/jpeg"))
    original = b"\xff\xd8synthetic jpeg"
    incoming = files.get.return_value.execute.return_value
    files.get.return_value.execute.side_effect = [
        {"mimeType": "image/jpeg", "parents": ["incoming"]}, incoming,
    ]
    files.get_media.return_value.execute.return_value = original
    assert drive.download("jpeg") == original
    files.get_media.assert_called_once_with(fileId="jpeg", supportsAllDrives=True)


def test_drive_moves_using_parent_patch_and_reconciles_repeat(client):
    drive, files = client
    source = {"mimeType": "application/pdf", "parents": ["from"]}
    destination = {"mimeType": "application/pdf", "parents": ["to"]}
    inside = {"mimeType": FOLDER_MIME_TYPE, "parents": ["test-root"], "name": FOLDER_NAMES[0]}
    files.get.return_value.execute.side_effect = [
        source, inside, inside, destination, inside,
        {"mimeType": "application/pdf", "parents": ["other"]}, inside,
    ]
    files.update.return_value.execute.return_value = destination
    assert drive.move("invoice", "from", "to") == destination
    assert drive.move("invoice", "from", "to") == destination
    with pytest.raises(ValueError, match="expected source"):
        drive.move("invoice", "from", "to")
    files.update.assert_called_once()
    assert files.update.call_args.kwargs["addParents"] == "to"
    assert files.update.call_args.kwargs["removeParents"] == "from"


def test_outside_folder_blocks_media_and_movement(client):
    drive, files = client
    document = {"mimeType": "application/pdf", "parents": ["from"]}
    inside = {"mimeType": FOLDER_MIME_TYPE, "parents": ["test-root"], "name": FOLDER_NAMES[0]}
    outside = {"mimeType": FOLDER_MIME_TYPE, "parents": ["unrelated-root"], "name": FOLDER_NAMES[1]}
    files.get.return_value.execute.side_effect = [document, outside, document, inside, outside]
    with pytest.raises(ValueError, match="outside"):
        drive.download("invoice")
    with pytest.raises(ValueError, match="outside"):
        drive.move("invoice", "from", "to")
    files.get_media.assert_not_called()
    files.update.assert_not_called()


def test_oauth_requests_offline_consent_and_preserves_existing_token(tmp_path):
    from app.drive_oauth import authorize

    client_file = tmp_path / "client.json"
    token_file = tmp_path / "token.json"
    identity = Mock(refresh_token="mock-token")
    identity.to_json.return_value = '{"refresh_token":"mock-token"}'
    with patch("google_auth_oauthlib.flow.InstalledAppFlow.from_client_secrets_file") as factory:
        flow = factory.return_value
        flow.run_local_server.return_value = identity
        authorize(client_file, token_file)
        with pytest.raises(FileExistsError):
            authorize(client_file, token_file)
    factory.assert_called_once_with(str(client_file), [DRIVE_SCOPE], autogenerate_code_verifier=True)
    assert flow.run_local_server.call_args.kwargs["host"] == "127.0.0.1"
    assert flow.run_local_server.call_args.kwargs["access_type"] == "offline"
    assert flow.run_local_server.call_args.kwargs["prompt"] == "consent"
    assert token_file.read_text() == identity.to_json.return_value


def test_oauth_does_not_save_response_without_refresh_token(tmp_path):
    from app.drive_oauth import authorize

    token = tmp_path / "token.json"
    with patch("google_auth_oauthlib.flow.InstalledAppFlow.from_client_secrets_file") as factory:
        factory.return_value.run_local_server.return_value = Mock(refresh_token=None)
        with pytest.raises(ValueError, match="refresh token"):
            authorize(tmp_path / "client.json", token)
    assert not token.exists()


@pytest.mark.parametrize("problem", ("none", "missing", "duplicate"))
def test_bind_existing_drive_folders_is_atomic_and_read_only(client, tmp_path, problem):
    drive, files = client
    state = tmp_path / "drive.json"
    root = {"id": "test-root", "name": drive.root_name, "mimeType": FOLDER_MIME_TYPE}
    folders = [{"id": f"folder-{index}", "name": name, "mimeType": FOLDER_MIME_TYPE,
                "parents": ["test-root"]} for index, name in enumerate(FOLDER_NAMES)]
    metadata = {item["id"]: item for item in [root, *folders]}
    files.get.side_effect = lambda *, fileId, **kwargs: Mock(execute=lambda: metadata[fileId])
    listing = folders[:-1] if problem == "missing" else folders
    if problem == "duplicate":
        listing = [*folders, {**folders[-1], "id": "duplicate"}]
    files.list.return_value.execute.return_value = {"files": listing}
    if problem == "none":
        assert drive.bind_existing_subfolders(state) == {item["name"]: item["id"] for item in folders}
        first = state.read_bytes()
        drive.bind_existing_subfolders(state)
        assert state.read_bytes() == first
    else:
        with pytest.raises(ValueError, match="Expected one existing"):
            drive.bind_existing_subfolders(state)
        assert not state.exists()
    files.generateIds.assert_not_called()
    files.create.assert_not_called()
