import datetime
import re
from typing import Any, Optional
import zoneinfo

try:
    LOCAL_TZ = zoneinfo.ZoneInfo("Asia/Karachi")
except Exception:
    LOCAL_TZ = datetime.timezone(datetime.timedelta(hours=5))

from googleapiclient.errors import HttpError
from cadence.auth import get_classroom_service


def is_course_from_past_semester(course: dict[str, Any], current_year: int = 2026, current_month: int = 11) -> bool:
    """Detects if a course clearly belongs to an old/archived/previous academic year or semester.

    Filters out previous years (e.g. 2018-2025), past semester codes (e.g. SP24, FA23, Spring 2025),
    or inactive flags so only real current-semester active courses are presented.
    """
    text = f"{course.get('name', '')} {course.get('section', '')} {course.get('descriptionHeading', '')}".lower()

    # 1. Check for past years (e.g., 2018 through current_year - 1)
    for past_year in range(2018, current_year):
        if str(past_year) in text:
            return True

    # 2. Check for past two-digit semester patterns like sp24, fa23, spring 24, etc.
    if re.search(r"\b(sp|spring|fa|fall|sm|summer|wi|winter)\s*[-_/\']?\s*(1[89]|2[0-5])\b", text):
        return True

    # 3. If in Fall (months 8-12), Spring of current year (e.g., Spring 2026) is already past
    if current_month >= 8:
        if re.search(r"\b(sp|spring)\s*[-_/\']?\s*(2026|26)\b", text):
            return True

    # 4. Explicit markers for old or archived courses
    if any(k in text for k in ["archived", "old semester", "previous semester", "inactive", "alumni"]):
        return True

    return False


def list_classroom_courses() -> list[dict[str, Any]]:
    """Lists real active Google Classroom courses for the current semester.

    Fetches courses with courseStates=['ACTIVE'], page_size=50 with full pagination,
    and filters out any past-semester or archived courses left active in Classroom.

    Returns:
        List of verified current-semester active course dictionaries.
    """
    try:
        service = get_classroom_service(interactive=False)
        if not service:
            return [{"error": "Google Classroom authentication required"}]
    except Exception as e:
        return [{"error": f"Failed to authenticate Google Classroom: {str(e)}"}]

    courses: list[dict[str, Any]] = []
    page_token: Optional[str] = None

    try:
        while True:
            request = service.courses().list(
                courseStates=["ACTIVE"],
                studentId="me",
                pageSize=50,
                pageToken=page_token,
            )
            response = request.execute()
            items = response.get("courses", [])

            for c in items:
                course_dict = {
                    "id": c.get("id"),
                    "name": c.get("name"),
                    "section": c.get("section", ""),
                    "descriptionHeading": c.get("descriptionHeading", ""),
                    "courseState": c.get("courseState", "ACTIVE"),
                    "enrollmentCode": c.get("enrollmentCode", ""),
                    "alternateLink": c.get("alternateLink", ""),
                }
                courses.append(course_dict)

            page_token = response.get("nextPageToken")
            if not page_token:
                break

        # Filter out past-semester courses if more recent current-semester courses exist
        now = datetime.datetime.now(LOCAL_TZ)
        current_courses = [c for c in courses if not is_course_from_past_semester(c, now.year, now.month)]

        # If filtering left active courses, use them; otherwise keep all to avoid false empty
        return current_courses if len(current_courses) > 0 else courses

    except HttpError as error:
        return [{"error": f"Google Classroom API error: {str(error)}"}]
    except Exception as ex:
        return [{"error": f"Google Classroom error: {str(ex)}"}]


def get_classroom_coursework(course_id: Optional[str] = None) -> list[dict[str, Any]]:
    """Fetches active coursework across real active courses.

    Includes:
    1. Timed upcoming deadlines (e.g., Dec 2, Dec 6, Dec 15 in Asia/Karachi +05:00).
    2. Daily or unscheduled tasks that have NO due date (marked as 'No Due Date / Daily Task').
    Filters out ONLY clearly expired or past-due tasks from earlier weeks/semesters.

    Returns:
        List of coursework items sorted chronologically (timed items first, then daily/unscheduled).
    """
    try:
        service = get_classroom_service(interactive=False)
        if not service:
            return [{"error": "Google Classroom authentication required"}]
    except Exception as e:
        return [{"error": f"Failed to authenticate Google Classroom: {str(e)}"}]

    now_local = datetime.datetime.now(LOCAL_TZ)

    courses_to_query = []
    if course_id:
        courses_to_query.append({"id": course_id, "name": f"Course {course_id}"})
    else:
        active_courses = list_classroom_courses()
        if active_courses and "error" in active_courses[0]:
            return active_courses
        courses_to_query = active_courses

    all_coursework: list[dict[str, Any]] = []

    for course in courses_to_query:
        c_id = course["id"]
        c_name = course.get("name", "Unknown Course")
        page_token: Optional[str] = None

        try:
            while True:
                req = (
                    service.courses()
                    .courseWork()
                    .list(
                        courseId=c_id,
                        courseWorkStates=["PUBLISHED"],
                        pageSize=50,
                        pageToken=page_token,
                    )
                )
                res = req.execute()
                items = res.get("courseWork", [])

                for item in items:
                    due_date_obj = item.get("dueDate")
                    due_time_obj = item.get("dueTime")
                    due_iso = None
                    dt_local = None

                    if due_date_obj:
                        year = due_date_obj.get("year", now_local.year)
                        month = due_date_obj.get("month", 1)
                        day = due_date_obj.get("day", 1)
                        hours_utc = due_time_obj.get("hours", 23) if due_time_obj else 23
                        minutes_utc = due_time_obj.get("minutes", 59) if due_time_obj else 59

                        dt_utc = datetime.datetime(
                            year, month, day, hours_utc, minutes_utc, tzinfo=datetime.timezone.utc
                        )
                        dt_local = dt_utc.astimezone(LOCAL_TZ)
                        due_iso = dt_local.isoformat()

                    # RULE: Filter out ONLY clearly expired tasks from past days/weeks/semesters
                    if dt_local and dt_local < now_local:
                        continue

                    # Determine display deadline label
                    if dt_local:
                        due_display = dt_local.strftime("%a, %b %d • %I:%M %p PKT")
                        is_daily = False
                    else:
                        due_display = "No Due Date / Daily Task"
                        is_daily = True

                    all_coursework.append(
                        {
                            "id": item.get("id"),
                            "course_id": c_id,
                            "course_name": c_name,
                            "title": item.get("title", "Untitled Coursework"),
                            "description": item.get("description", ""),
                            "due_date_iso": due_iso,
                            "due_display": due_display,
                            "is_daily_or_unscheduled": is_daily,
                            "max_points": item.get("maxPoints"),
                            "alternate_link": item.get("alternateLink"),
                            "state": item.get("state"),
                            "work_type": item.get("workType"),
                        }
                    )

                page_token = res.get("nextPageToken")
                if not page_token:
                    break

        except HttpError as error:
            all_coursework.append(
                {"course_id": c_id, "course_name": c_name, "error": f"Failed to retrieve coursework: {str(error)}"}
            )
        except Exception as ex:
            all_coursework.append(
                {"course_id": c_id, "course_name": c_name, "error": f"Error: {str(ex)}"}
            )

    # Sort: Timed upcoming deadlines first (chronologically), followed by unscheduled daily tasks
    def sort_key(item: dict[str, Any]) -> tuple[int, str]:
        if item.get("due_date_iso"):
            return (0, item["due_date_iso"])
        return (1, item.get("title", ""))

    all_coursework.sort(key=sort_key)
    return all_coursework


def get_classroom_announcements(
    course_id: Optional[str] = None, max_results: int = 10
) -> list[dict[str, Any]]:
    """Retrieves recent announcements from Google Classroom courses if permitted.

    Safely handles absence of announcements scope without raising 400 or 403 errors.
    """
    try:
        service = get_classroom_service(interactive=False)
        if not service:
            return []
    except Exception:
        return []

    courses_to_query = []
    if course_id:
        courses_to_query.append({"id": course_id, "name": f"Course {course_id}"})
    else:
        active_courses = list_classroom_courses()
        if not active_courses or (isinstance(active_courses, list) and "error" in active_courses[0]):
            return []
        courses_to_query = active_courses

    announcements: list[dict[str, Any]] = []

    for course in courses_to_query:
        c_id = course["id"]
        c_name = course.get("name", "Unknown Course")
        try:
            res = (
                service.courses()
                .announcements()
                .list(
                    courseId=c_id,
                    announcementStates=["PUBLISHED"],
                    pageSize=min(max_results, 50),
                )
                .execute()
            )
            items = res.get("announcements", [])
            for item in items:
                announcements.append(
                    {
                        "id": item.get("id"),
                        "course_id": c_id,
                        "course_name": c_name,
                        "text": item.get("text"),
                        "creation_time": item.get("creationTime"),
                        "update_time": item.get("updateTime"),
                        "alternate_link": item.get("alternateLink"),
                    }
                )
        except Exception:
            # Safely skip if scope is not authorized or course has announcements disabled
            pass

    return announcements
