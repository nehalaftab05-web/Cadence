import datetime
import re
from typing import Any, Optional
import zoneinfo

try:
    LOCAL_TZ = zoneinfo.ZoneInfo("Asia/Karachi")
except Exception:
    LOCAL_TZ = datetime.timezone(datetime.timedelta(hours=5))


def estimate_task_effort(
    title: str, description: str = "", points: Optional[float] = None
) -> dict[str, Any]:
    """Estimates realistic preparation and completion effort for academic coursework.

    Analyzes assignment text, keywords, and scope to forecast required hours and
    recommend Pomodoro/sprint breakdown.
    """
    text = f"{title} {description}".lower()
    total_hours = 3.0
    category = "general_assignment"
    sprint_duration = 90  # minutes

    # Heuristic matching based on academic workload
    if any(k in text for k in ["final exam", "midterm", "comprehensive exam", "final project"]):
        category = "major_milestone"
        total_hours = 12.0
    elif any(k in text for k in ["term paper", "capstone", "research paper", "thesis"]):
        category = "research_paper"
        total_hours = 14.0
    elif any(k in text for k in ["coding project", "programming assignment", "software", "implementation", "socket", "kernel"]):
        category = "software_project"
        total_hours = 8.0
    elif any(k in text for k in ["lab report", "experiment", "essay", "case study", "writeup"]):
        category = "lab_or_essay"
        total_hours = 5.0
    elif any(k in text for k in ["quiz", "test"]):
        category = "quiz_prep"
        total_hours = 3.0
    elif any(k in text for k in ["problem set", "homework", "hw", "pset"]):
        category = "problem_set"
        total_hours = 4.0
    elif any(k in text for k in ["reading", "discussion post", "reflection"]):
        category = "reading_discussion"
        total_hours = 2.0

    # Adjust if points indicate high-stakes
    if points and points >= 100:
        total_hours = max(total_hours, 8.0)
    elif points and points <= 10:
        total_hours = min(total_hours, 2.5)

    num_sprints = max(1, int(round((total_hours * 60) / sprint_duration)))

    # Generate phased study milestones
    phases = []
    if num_sprints == 1:
        phases.append("Sprint 1: Review requirements, execute core task, and verify submission.")
    elif num_sprints == 2:
        phases.append("Sprint 1: Initial research, problem setup, and initial draft/solution.")
        phases.append("Sprint 2: Refinement, edge-case testing, citations, and final polish.")
    else:
        phases.append("Sprint 1: Scope breakdown, conceptual review, and initial framework.")
        for i in range(2, num_sprints):
            phases.append(f"Sprint {i}: Core execution, deep problem solving, or section drafting.")
        phases.append(f"Sprint {num_sprints}: Verification, proofreading, test cases, and final submission.")

    return {
        "title": title,
        "category": category,
        "estimated_hours": total_hours,
        "sprint_duration_minutes": sprint_duration,
        "recommended_sprints_count": num_sprints,
        "phases": phases,
    }


def parse_iso_datetime(dt_str: Optional[str]) -> Optional[datetime.datetime]:
    """Safely parses standard ISO datetime strings and normalizes to Asia/Karachi datetime."""
    if not dt_str:
        return None
    try:
        cleaned = dt_str.replace("Z", "+00:00")
        dt = datetime.datetime.fromisoformat(cleaned)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=LOCAL_TZ)
        else:
            dt = dt.astimezone(LOCAL_TZ)
        return dt
    except Exception:
        return None


def detect_crunch_conflicts(
    calendar_events: list[dict[str, Any]],
    coursework_items: list[dict[str, Any]],
    academic_emails: Optional[list[dict[str, Any]]] = None,
) -> list[dict[str, Any]]:
    """Analyzes deadlines against calendar density in Asia/Karachi timezone to detect REAL crunch collisions.

    PRECISION CRUNCH RULE:
    Only flags a '48h Crunch' or collision alert when real upcoming deadlines/events actually
    overlap or cluster within 48 hours of each other, or when an imminent deadline collides with
    a calendar day that is heavily saturated with commitments (> 3.5h).
    If no actual collisions or clusters exist, returns an empty list [] so the UI shows a normal balanced status.
    """
    now = datetime.datetime.now(LOCAL_TZ)
    conflicts = []

    # Filter to valid upcoming coursework with timed deadlines
    timed_coursework = []
    for cw in coursework_items:
        due_iso = cw.get("due_date_iso")
        if due_iso:
            dt = parse_iso_datetime(due_iso)
            if dt and dt >= now:
                timed_coursework.append((dt, cw))

    timed_coursework.sort(key=lambda x: x[0])

    if not timed_coursework:
        return []

    # 1. Real deadline collision: Multiple submissions falling within 48 hours of each other
    clustered_groups = []
    for i in range(len(timed_coursework)):
        dt_i, cw_i = timed_coursework[i]
        clustered = [cw_i]
        for j in range(i + 1, len(timed_coursework)):
            dt_j, cw_j = timed_coursework[j]
            diff_hours = (dt_j - dt_i).total_seconds() / 3600.0
            if diff_hours <= 48:
                clustered.append(cw_j)

        if len(clustered) >= 2:
            titles = [c.get("title") for c in clustered]
            key = tuple(sorted(titles))
            if key not in clustered_groups:
                clustered_groups.append(key)
                conflicts.append(
                    {
                        "type": "DEADLINE_COLLISION",
                        "severity": "HIGH",
                        "tasks": titles,
                        "first_due": dt_i.isoformat(),
                        "summary": f"48h Collision: {len(clustered)} major deadlines fall within 48 hours: {', '.join(titles)}.",
                        "recommendation": "Distribute study sprints early to avoid an overlapping submission crunch.",
                    }
                )

    # 2. Imminent deadline (< 48h away) colliding with a saturated calendar period (> 3.5h commitments)
    for dt, cw in timed_coursework:
        hours_to_deadline = (dt - now).total_seconds() / 3600.0
        if 0 < hours_to_deadline <= 48:
            committed_minutes = 0
            for ev in calendar_events:
                ev_start = parse_iso_datetime(ev.get("start"))
                ev_end = parse_iso_datetime(ev.get("end"))
                if ev_start and ev_end and ev_start >= now and ev_start <= dt:
                    dur = (ev_end - ev_start).total_seconds() / 60.0
                    committed_minutes += max(0, dur)

            if committed_minutes >= 210:  # > 3.5 hours of commitments
                conflicts.append(
                    {
                        "type": "SCHEDULE_COLLISION",
                        "severity": "HIGH",
                        "task": cw.get("title"),
                        "due_date": dt.isoformat(),
                        "hours_remaining": round(hours_to_deadline, 1),
                        "committed_hours": round(committed_minutes / 60.0, 1),
                        "summary": (
                            f"48h Schedule Crunch: '{cw.get('title')}' is due in {round(hours_to_deadline, 1)}h, "
                            f"but {round(committed_minutes / 60.0, 1)}h of calendar commitments block study capacity."
                        ),
                        "recommendation": "Book dedicated study sprints in the remaining open daylight slots immediately.",
                    }
                )

    return conflicts


def propose_study_sprints(
    task: dict[str, Any],
    calendar_events: list[dict[str, Any]],
    sprint_duration_minutes: int = 90,
) -> list[dict[str, Any]]:
    """Generates structured study sprint proposals in real free calendar slots in Asia/Karachi timezone.

    RULES:
    1. NEVER schedules events in the past (must be strictly > now + 15 minutes).
    2. NEVER overlaps with existing Google Calendar events or previously proposed sprints.
    3. Handles both timed upcoming deadlines (e.g., Dec 2, Dec 6) and unscheduled daily tasks.
    4. Keeps proposals in pending state (status='pending_approval'); NEVER writes to Google Calendar.
    """
    now = datetime.datetime.now(LOCAL_TZ)
    due_iso = task.get("due_date_iso")
    due_dt = parse_iso_datetime(due_iso) if due_iso else None
    is_daily = task.get("is_daily_or_unscheduled", False) or (due_dt is None)

    effort = estimate_task_effort(task.get("title", "Study Task"), task.get("description", ""))
    num_sprints = 1 if is_daily else effort["recommended_sprints_count"]
    phases = effort["phases"]

    if not due_dt or due_dt <= now:
        # For daily tasks or unscheduled coursework, search over the next 4 days
        due_dt = now + datetime.timedelta(days=4)

    # Pre-parse calendar busy intervals in Asia/Karachi timezone
    busy_intervals = []
    for ev in calendar_events:
        s = parse_iso_datetime(ev.get("start"))
        e = parse_iso_datetime(ev.get("end"))
        if s and e:
            busy_intervals.append((s, e))

    proposals = []
    sprint_idx = 0

    current_search_day = now.date()
    max_search_days = 14
    days_checked = 0

    # Daylight study hours in Asia/Karachi (09:00 to 21:00)
    candidate_hours = [9, 11, 14, 16, 18, 20]

    while sprint_idx < num_sprints and days_checked <= max_search_days:
        for hour in candidate_hours:
            candidate_start = datetime.datetime(
                year=current_search_day.year,
                month=current_search_day.month,
                day=current_search_day.day,
                hour=hour,
                minute=0,
                tzinfo=LOCAL_TZ,
            )
            candidate_end = candidate_start + datetime.timedelta(minutes=sprint_duration_minutes)

            # Never schedule in the past
            if candidate_start <= now + datetime.timedelta(minutes=15):
                continue

            # Do not schedule past the deadline
            if candidate_end > due_dt:
                continue

            # Non-overlapping collision check
            has_conflict = False
            for b_start, b_end in busy_intervals:
                if not (candidate_end <= b_start or candidate_start >= b_end):
                    has_conflict = True
                    break

            if not has_conflict:
                if is_daily:
                    sprint_title = f"Study Sprint: {task.get('title')} (Daily Task)"
                    phase_desc = "Daily focus session: review materials and progress coursework"
                else:
                    sprint_title = f"Study Sprint: {task.get('title')} ({sprint_idx + 1}/{num_sprints})"
                    phase_desc = phases[sprint_idx] if sprint_idx < len(phases) else f"Sprint {sprint_idx + 1}: Deep work"

                proposals.append(
                    {
                        "summary": sprint_title,
                        "start_time_iso": candidate_start.isoformat(),
                        "end_time_iso": candidate_end.isoformat(),
                        "description": (
                            f"Automated Cadence Study Sprint for {task.get('title')} ({task.get('course_name', 'Coursework')}).\n"
                            f"Objective: {phase_desc}\n"
                            f"Due Date: {due_dt.strftime('%a, %b %d • %I:%M %p PKT') if task.get('due_date_iso') else 'No Due Date (Daily Task)'}\n"
                            f"Timezone: Asia/Karachi (+05:00)"
                        ),
                        "course": task.get("course_name"),
                        "phase": phase_desc,
                        "status": "pending_approval",
                    }
                )
                # Reserve slot
                busy_intervals.append((candidate_start, candidate_end))
                sprint_idx += 1
                if sprint_idx >= num_sprints:
                    break

        current_search_day += datetime.timedelta(days=1)
        days_checked += 1

    return proposals
