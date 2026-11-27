import datetime
from typing import Any, Optional
import zoneinfo

try:
    LOCAL_TZ = zoneinfo.ZoneInfo("Asia/Karachi")
except Exception:
    LOCAL_TZ = datetime.timezone(datetime.timedelta(hours=5))

from googleapiclient.errors import HttpError
from cadence.auth import get_calendar_service


def get_calendar_events(
    start_iso: Optional[str] = None,
    end_iso: Optional[str] = None,
    max_results: int = 50,
) -> list[dict[str, Any]]:
    """Retrieves upcoming events from the user's primary Google Calendar using Asia/Karachi timezone.

    Args:
        start_iso: Filter events starting at or after this ISO-8601 timestamp.
                   Defaults to current local time in Asia/Karachi.
        end_iso: Filter events starting at or before this ISO-8601 timestamp.
                 Defaults to 14 days from start.
        max_results: Maximum number of events to return (default 50).

    Returns:
        List of event dictionaries containing id, summary, start, end, description, and location.
    """
    try:
        service = get_calendar_service(interactive=False)
        if not service:
            return [{"error": "Google Calendar authentication required"}]
    except Exception as e:
        return [{"error": f"Failed to authenticate Google Calendar: {str(e)}"}]

    now_local = datetime.datetime.now(LOCAL_TZ)
    if not start_iso:
        # Default to beginning of today in Asia/Karachi
        start_today = datetime.datetime(
            now_local.year, now_local.month, now_local.day, 0, 0, 0, tzinfo=LOCAL_TZ
        )
        start_iso = start_today.isoformat()
    if not end_iso:
        two_weeks = now_local + datetime.timedelta(days=14)
        end_iso = two_weeks.isoformat()

    try:
        events_result = (
            service.events()
            .list(
                calendarId="primary",
                timeMin=start_iso,
                timeMax=end_iso,
                maxResults=max_results,
                singleEvents=True,
                orderBy="startTime",
                timeZone="Asia/Karachi",
            )
            .execute()
        )
        items = events_result.get("items", [])
        events = []
        for item in items:
            start = item.get("start", {}).get("dateTime", item.get("start", {}).get("date"))
            end = item.get("end", {}).get("dateTime", item.get("end", {}).get("date"))
            events.append(
                {
                    "id": item.get("id"),
                    "summary": item.get("summary", "(No Title)"),
                    "start": start,
                    "end": end,
                    "description": item.get("description", ""),
                    "location": item.get("location", ""),
                    "status": item.get("status"),
                }
            )
        return events
    except HttpError as error:
        return [{"error": f"Google Calendar API error: {str(error)}"}]
    except Exception as ex:
        return [{"error": f"Google Calendar error: {str(ex)}"}]


def schedule_calendar_event(
    summary: str,
    start_time_iso: str,
    end_time_iso: str,
    description: str = "",
    confirmed: bool = False,
) -> dict[str, Any]:
    """Schedules a new event or study sprint on the user's primary Google Calendar.

    CRITICAL SAFETY GUARD (STRICT HUMAN-IN-THE-LOOP):
    This tool WILL NEVER mutate, create, or alter anything on Google Calendar
    unless `confirmed` is explicitly True.
    When `confirmed` is False, it returns a pending approval proposal detailing the event
    so the user can review and explicitly approve it.

    Timezone:
    Always assigns Asia/Karachi (+05:00) and ensures the event is not in the past.

    Args:
        summary: Title of the event (e.g. 'Study Sprint: CS-301 Algorithm Design').
        start_time_iso: ISO-8601 start timestamp in Asia/Karachi.
        end_time_iso: ISO-8601 end timestamp in Asia/Karachi.
        description: Detailed notes, objectives, or assignment links for the session.
        confirmed: Explicit boolean user consent. MUST be True to perform actual mutation.

    Returns:
        Status dictionary either confirming insertion or requesting user approval.
    """
    if not confirmed:
        return {
            "status": "requires_approval",
            "mutation_performed": False,
            "message": (
                f"ACTION PENDING EXPLICIT USER APPROVAL:\n"
                f"- Event: {summary}\n"
                f"- Start Time: {start_time_iso} (Asia/Karachi)\n"
                f"- End Time: {end_time_iso} (Asia/Karachi)\n"
                f"- Description: {description or 'None provided'}\n\n"
                f"SAFETY GUARD: Mutation blocked until user explicitly approves."
            ),
            "proposal": {
                "summary": summary,
                "start": start_time_iso,
                "end": end_time_iso,
                "description": description,
            },
        }

    # Ensure start time is not in the past
    now_local = datetime.datetime.now(LOCAL_TZ)
    try:
        cleaned_start = start_time_iso.replace("Z", "+00:00")
        start_dt = datetime.datetime.fromisoformat(cleaned_start)
        if start_dt.tzinfo is None:
            start_dt = start_dt.replace(tzinfo=LOCAL_TZ)
        else:
            start_dt = start_dt.astimezone(LOCAL_TZ)

        if start_dt < now_local - datetime.timedelta(minutes=5):
            return {
                "status": "error",
                "mutation_performed": False,
                "error": f"Cannot schedule event in the past (Event: {start_dt.isoformat()} < Now: {now_local.isoformat()}).",
            }
    except Exception:
        pass

    try:
        service = get_calendar_service(interactive=False)
        if not service:
            return {
                "status": "error",
                "mutation_performed": False,
                "error": "Google Calendar authentication required. Please authorize first.",
            }
    except Exception as e:
        return {
            "status": "error",
            "mutation_performed": False,
            "error": f"Failed to authenticate Google Calendar: {str(e)}",
        }

    event_body = {
        "summary": summary,
        "description": description,
        "start": {
            "dateTime": start_time_iso,
            "timeZone": "Asia/Karachi",
        },
        "end": {
            "dateTime": end_time_iso,
            "timeZone": "Asia/Karachi",
        },
        "reminders": {
            "useDefault": False,
            "overrides": [
                {"method": "popup", "minutes": 15},
                {"method": "email", "minutes": 60},
            ],
        },
    }

    try:
        created_event = service.events().insert(calendarId="primary", body=event_body).execute()
        return {
            "status": "success",
            "mutation_performed": True,
            "event_id": created_event.get("id"),
            "summary": created_event.get("summary"),
            "start": created_event.get("start", {}).get("dateTime"),
            "end": created_event.get("end", {}).get("dateTime"),
            "html_link": created_event.get("htmlLink"),
            "message": f"Successfully scheduled '{summary}' on your Google Calendar in Asia/Karachi.",
        }
    except HttpError as error:
        return {
            "status": "error",
            "mutation_performed": False,
            "error": f"Failed to insert calendar event: {str(error)}",
        }
    except Exception as ex:
        return {
            "status": "error",
            "mutation_performed": False,
            "error": f"Failed to insert calendar event: {str(ex)}",
        }
