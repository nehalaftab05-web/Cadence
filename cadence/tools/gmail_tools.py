import base64
from typing import Any, Optional
from googleapiclient.errors import HttpError
from cadence.auth import get_gmail_service


def search_academic_emails(
    query: str = "assignment OR exam OR quiz OR test OR project OR syllabus OR homework OR deadline",
    max_results: int = 10,
) -> list[dict[str, Any]]:
    """Searches the user's Gmail for academic threads, deadline announcements, and exam notices.

    Args:
        query: Gmail search query string. Defaults to common academic keywords.
        max_results: Maximum number of relevant messages to fetch and parse (default 10).

    Returns:
        List of message summaries containing id, thread_id, subject, sender, date, and snippet.
    """
    try:
        service = get_gmail_service(interactive=False)
        if not service:
            return [{"error": "Gmail authentication required"}]
    except Exception as e:
        return [{"error": f"Failed to authenticate Gmail API: {str(e)}"}]

    try:
        results = service.users().messages().list(userId="me", q=query, maxResults=max_results).execute()
        messages = results.get("messages", [])
        if not messages:
            return []

        parsed_emails = []
        for msg_stub in messages:
            msg_id = msg_stub["id"]
            msg = (
                service.users()
                .messages()
                .get(userId="me", id=msg_id, format="metadata", metadataHeaders=["Subject", "From", "Date"])
                .execute()
            )

            headers = {h["name"]: h["value"] for h in msg.get("payload", {}).get("headers", [])}
            parsed_emails.append(
                {
                    "id": msg_id,
                    "thread_id": msg.get("threadId"),
                    "subject": headers.get("Subject", "(No Subject)"),
                    "from": headers.get("From", "Unknown Sender"),
                    "date": headers.get("Date", "Unknown Date"),
                    "snippet": msg.get("snippet", ""),
                }
            )

        return parsed_emails
    except HttpError as error:
        return [{"error": f"Gmail API error: {str(error)}"}]
    except Exception as ex:
        return [{"error": f"Gmail error: {str(ex)}"}]
