"""Create a private authorized-user file after operator-approved Drive consent."""

import argparse
import logging
import os
from pathlib import Path

from dotenv import dotenv_values

from app.drive_client import DRIVE_SCOPE

ROOT = Path(__file__).resolve().parents[1]


def authorize(client_file: Path, token_file: Path, *, scope=DRIVE_SCOPE) -> None:
    from google_auth_oauthlib.flow import InstalledAppFlow

    if token_file.exists():
        raise FileExistsError("An OAuth token file already exists")
    flow = InstalledAppFlow.from_client_secrets_file(
        str(client_file), [scope], autogenerate_code_verifier=True,
    )
    credential = flow.run_local_server(
        host="127.0.0.1", port=0, timeout_seconds=300,
        authorization_prompt_message="", access_type="offline", prompt="consent",
    )
    if not credential.refresh_token or not credential.has_scopes([scope]):
        raise ValueError("Google did not provide the required scope and refresh token")
    payload = credential.to_json()
    descriptor = os.open(token_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write(payload)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--approve-full-drive", action="store_true")
    parser.add_argument("--reviewer", action="store_true", help="Use the dedicated reviewer account and credential files.")
    args = parser.parse_args()
    if not args.approve_full_drive:
        parser.error("Review the full Drive scope before explicitly approving the local consent flow.")
    private = ROOT / "credentials"
    prefix = "reviewer-drive" if args.reviewer else "drive"
    client_file = private / f"{prefix}-oauth-client.json"
    token_file = private / f"{prefix}-oauth-token.json"
    config = dotenv_values(ROOT / ".env", encoding="utf-8-sig", interpolate=False)
    root_id = config.get("REVIEWER_DRIVE_ROOT_ID" if args.reviewer else "GOOGLE_DRIVE_ROOT_ID")
    token_key = "REVIEWER_DRIVE_OAUTH_TOKEN_FILE" if args.reviewer else "GOOGLE_DRIVE_OAUTH_TOKEN_FILE"
    if ((not args.reviewer and config.get("GOOGLE_DRIVE_AUTH_MODE") != "oauth")
            or root_id in (None, "", "root")
            or (args.reviewer and root_id == config.get("GOOGLE_DRIVE_ROOT_ID"))
            or config.get(token_key) != f"credentials/{prefix}-oauth-token.json"
            or not client_file.is_file()):
        parser.exit(2, "Local Drive OAuth configuration or Desktop client file is missing or invalid.\n")
    if token_file.exists():
        parser.exit(2, "An OAuth token file already exists. It was preserved.\n")
    # OAuth library debug messages can include callback URLs or token responses.
    logging.disable(logging.CRITICAL)
    try:
        authorize(client_file, token_file)
    except Exception:
        parser.exit(1, "Drive OAuth authorization did not complete. Check consent and local file permissions.\n")
    print("Drive OAuth refresh token saved in the ignored credentials directory.")


if __name__ == "__main__":
    main()
