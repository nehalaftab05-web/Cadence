import os
import os.path
from typing import Optional

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import Resource, build

# Strictly the 4 valid Google API scopes for Cadence
SCOPES = [
    "https://www.googleapis.com/auth/calendar",
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/classroom.courses.readonly",
    "https://www.googleapis.com/auth/classroom.coursework.me.readonly",
]

DEFAULT_CLIENT_SECRET = os.path.join(".secrets", "client_secret.json")
DEFAULT_TOKEN_FILE = os.path.join(".secrets", "token.json")


def get_credentials(
    client_secret_path: str = DEFAULT_CLIENT_SECRET,
    token_path: str = DEFAULT_TOKEN_FILE,
    scopes: Optional[list[str]] = None,
    interactive: bool = False,
    interactive_port: int = 8080,
) -> Optional[Credentials]:
    """Loads or creates user OAuth2 credentials with the required scopes.

    In server/non-interactive mode (interactive=False), it will NEVER spawn a local web
    server or block waiting for user browser consent. If credentials are valid or can be
    silently refreshed, it returns them. Otherwise it returns None, allowing clean fallback.
    """
    target_scopes = scopes or SCOPES
    creds: Optional[Credentials] = None

    if os.path.exists(token_path):
        try:
            creds = Credentials.from_authorized_user_file(token_path, target_scopes)
        except Exception as e:
            # Fallback to reading without scope enforcement if scope list changed
            try:
                creds = Credentials.from_authorized_user_file(token_path)
            except Exception:
                creds = None

    if creds and not creds.valid:
        if creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
                os.makedirs(os.path.dirname(os.path.abspath(token_path)), exist_ok=True)
                with open(token_path, "w", encoding="utf-8") as token_file:
                    token_file.write(creds.to_json())
            except Exception as e:
                print(f"[Cadence Auth] Silent token refresh failed: {e}")
                creds = None

    # If credentials are valid, return them
    if creds and creds.valid:
        return creds

    # In non-interactive mode, do NOT block on run_local_server
    if not interactive:
        return None

    # Interactive authorization flow (only when explicitly requested from CLI/auth script)
    if not os.path.exists(client_secret_path):
        raise FileNotFoundError(
            f"OAuth client secret file not found at '{client_secret_path}'. "
            "Please download your OAuth 2.0 Client Credentials JSON from Google Cloud Console "
            f"and place it at '{client_secret_path}'."
        )

    print("[Cadence Auth] Initiating interactive OAuth consent flow...")
    flow = InstalledAppFlow.from_client_secrets_file(client_secret_path, target_scopes)
    creds = flow.run_local_server(port=interactive_port)

    # Persist updated credentials
    os.makedirs(os.path.dirname(os.path.abspath(token_path)), exist_ok=True)
    with open(token_path, "w", encoding="utf-8") as token_file:
        token_file.write(creds.to_json())
    print(f"[Cadence Auth] Successfully saved credentials to '{token_path}'.")

    return creds


def get_calendar_service(credentials: Optional[Credentials] = None, interactive: bool = False) -> Optional[Resource]:
    """Builds and returns the Google Calendar v3 service client."""
    creds = credentials or get_credentials(interactive=interactive)
    if not creds:
        return None
    return build("calendar", "v3", credentials=creds)


def get_gmail_service(credentials: Optional[Credentials] = None, interactive: bool = False) -> Optional[Resource]:
    """Builds and returns the Gmail v1 service client."""
    creds = credentials or get_credentials(interactive=interactive)
    if not creds:
        return None
    return build("gmail", "v1", credentials=creds)


def get_classroom_service(credentials: Optional[Credentials] = None, interactive: bool = False) -> Optional[Resource]:
    """Builds and returns the Google Classroom v1 service client."""
    creds = credentials or get_credentials(interactive=interactive)
    if not creds:
        return None
    return build("classroom", "v1", credentials=creds)


if __name__ == "__main__":
    print("Testing interactive OAuth flow for Cadence...")
    c = get_credentials(interactive=True)
    if c and c.valid:
        print("OAuth credentials successfully authorized and stored.")
    else:
        print("Failed to acquire valid credentials.")
