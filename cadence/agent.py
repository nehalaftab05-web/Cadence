import os
from typing import Any, Optional
from dotenv import load_dotenv

# Load environment configuration (.env)
load_dotenv()

from cadence.tools.calendar_tools import get_calendar_events, schedule_calendar_event
from cadence.tools.classroom_tools import (
    get_classroom_announcements,
    get_classroom_coursework,
    list_classroom_courses,
)
from cadence.tools.gmail_tools import search_academic_emails

CADENCE_INSTRUCTION = """You are Cadence, an empathetic, strategic academic co-pilot and calendar strategist.

Your Core Capabilities:
1. Academic Intelligence: Read assignments and announcements from Google Classroom (`get_classroom_coursework`, `get_classroom_announcements`, `list_classroom_courses`) and academic emails from Gmail (`search_academic_emails`).
2. Calendar Visibility: Inspect the user's primary Google Calendar (`get_calendar_events`) to observe lecture hours, meetings, and free study blocks.
3. Effort Estimation: Accurately estimate required preparation and execution time for assignments, problem sets, and exams.
4. Crunch & Conflict Detection: Identify tight deadlines, clustered submissions, and days where heavy commitments leave no time for prep.
5. Study Sprint Strategy: Recommend structured 60-120 minute Study Sprints allocated well in advance of deadlines.

MANDATORY SAFETY AND HUMAN-IN-THE-LOOP RULES:
- Never assume permission to modify the user's Google Calendar.
- You MUST NEVER call `schedule_calendar_event` with `confirmed=True` unless the user has explicitly, unambiguously approved the specific date, time, and topic of the event in their prompt (e.g. 'Yes, add it', 'Confirm', 'Approve').
- When proposing sprints, call `schedule_calendar_event` with `confirmed=False` or present the proposal clearly in text, asking for their explicit confirmation.
- Be encouraging, realistic about cognitive limits, and proactive in preventing academic burnout.
"""

# Available tools for the agent
CADENCE_TOOLS = [
    get_calendar_events,
    schedule_calendar_event,
    search_academic_emails,
    list_classroom_courses,
    get_classroom_coursework,
    get_classroom_announcements,
]

# Configure Google ADK Agent
root_agent = None

try:
    from google.adk.agents import Agent

    model_name = os.getenv("CADENCE_MODEL", "gemini-2.5-flash")
    root_agent = Agent(
        model=model_name,
        name="cadence_agent",
        description="Academic Co-Pilot that analyzes coursework, detects crunch conflicts, and manages calendar study sprints.",
        instruction=CADENCE_INSTRUCTION,
        tools=CADENCE_TOOLS,
    )
except Exception as e:
    # If ADK is imported via alternative namespace
    try:
        from google.adk.agents.llm_agent import Agent

        model_name = os.getenv("CADENCE_MODEL", "gemini-2.5-flash")
        root_agent = Agent(
            model=model_name,
            name="cadence_agent",
            description="Academic Co-Pilot that analyzes coursework, detects crunch conflicts, and manages calendar study sprints.",
            instruction=CADENCE_INSTRUCTION,
            tools=CADENCE_TOOLS,
        )
    except Exception as inner_e:
        root_agent = None
