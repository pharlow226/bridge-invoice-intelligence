# Local credential setup

Install local dependencies with `python -m pip install -e ".[drive,evaluation,test]"`. If `.env` does not exist, copy `.env.example` to `.env`. Set actual values only in the ignored file or the current process environment. The smoke CLI loads the repository's `.env` and prefers variables already present in the process.

## Bridge

1. Create a dedicated Bridge key and keep it private. Put it in `WEKOYA_API_KEY` locally.
2. Set `WEKOYA_BASE_URL=https://wekoya-api.wekoya.tech/v1` and `WEKOYA_MODEL=gemini-3.5-flash-lite` after confirming the model, PDF support, rates and key entitlement.
3. Save the exact approved category list as a JSON array of unique strings in `credentials/bridge-categories.json`. The [console checklist](BRIDGE_CONSOLE_VERIFICATION_CHECKLIST.md) identifies the saved task values to inspect.
4. Confirm the amount you authorize for one request before following the [smoke test command](BRIDGE_API_IMPLEMENTATION_REPORT.md).

## Google Drive

For the authorized ingestion test, enable Drive API in the Google Cloud project and create one dedicated root folder. Copy the folder ID from its URL, after `/folders/`, into `GOOGLE_DRIVE_ROOT_ID`. Select one authentication mode based on the [Drive integration guide](GOOGLE_DRIVE_INTEGRATION_GUIDE.md).

- **My Drive OAuth.** Create a desktop OAuth client and configure the consent screen and test user as applicable. Store the desktop client file privately as `credentials/drive-oauth-client.json`. Set `GOOGLE_DRIVE_AUTH_MODE=oauth` and `GOOGLE_DRIVE_OAUTH_TOKEN_FILE=credentials/drive-oauth-token.json`. The second file must be the authorized-user credential produced by a consent flow, with a refresh token. After live Drive authorization, generate it once from the repository root with the command below. The Drive scope allows discovering files independently added to the inbox and moving them. It also grants access beyond the test folder, so use a dedicated test user where possible. [Google Drive scopes](https://developers.google.com/workspace/drive/api/guides/api-specific-auth), [Google Drive Python quickstart](https://developers.google.com/workspace/drive/api/quickstart/python)
- **Workspace shared drive.** If the organization permits it, add the service account to an approved shared drive with the least role that permits creation and moves within the test workflow. Store its credential file privately and set `GOOGLE_DRIVE_AUTH_MODE=service_account` and `GOOGLE_APPLICATION_CREDENTIALS=credentials/drive-service-account.json`. Confirm access and the needed role before requesting or creating a key. [Google shared drives overview](https://developers.google.com/workspace/drive/api/guides/about-shareddrives)

```powershell
@'
from pathlib import Path
from google_auth_oauthlib.flow import InstalledAppFlow
from app.drive_client import DRIVE_SCOPE

token = Path("credentials/drive-oauth-token.json")
if token.exists():
    raise SystemExit("An OAuth token file already exists.")
flow = InstalledAppFlow.from_client_secrets_file("credentials/drive-oauth-client.json", [DRIVE_SCOPE])
credentials = flow.run_local_server(port=0)
with token.open("x", encoding="utf-8") as output:
    output.write(credentials.to_json())
'@ | python -
```

Keep key material, tokens, private category files and smoke receipts under ignored paths. Share only redacted console evidence. No Google consent flow, file listing, creation or movement occurred during preparation.
