#!/usr/bin/env python3
"""Cadence CLI: Academic Co-Pilot & Calendar Strategist."""

import argparse
import os
import sys
from dotenv import load_dotenv

# Ensure .env is loaded
load_dotenv()

from cadence.agent import CADENCE_INSTRUCTION, CADENCE_TOOLS, root_agent
from cadence.planner import detect_crunch_conflicts, estimate_task_effort, propose_study_sprints
from cadence.tools.calendar_tools import get_calendar_events, schedule_calendar_event
from cadence.tools.classroom_tools import get_classroom_coursework, list_classroom_courses
from cadence.tools.gmail_tools import search_academic_emails
from web_server import run_web_server


def run_academic_audit():
    """Runs a complete academic sync & crunch audit across Classroom, Gmail, and Calendar."""
    print("\n" + "=" * 65)
    print("   CADENCE: ACADEMIC CALENDAR & CRUNCH AUDIT")
    print("=" * 65 + "\n")

    print("[1/3] Querying Google Calendar for upcoming commitments...")
    events = get_calendar_events(max_results=20)
    if events and "error" in events[0]:
        print(f"  (!) Calendar Notice: {events[0]['error']}")
        calendar_events = []
    else:
        calendar_events = events
        print(f"  ✓ Found {len(calendar_events)} scheduled calendar events.")

    print("\n[2/3] Checking Google Classroom for active coursework & deadlines...")
    coursework = get_classroom_coursework()
    if coursework and "error" in coursework[0]:
        print(f"  (!) Classroom Notice: {coursework[0]['error']}")
        coursework_items = []
    else:
        coursework_items = coursework
        print(f"  ✓ Found {len(coursework_items)} active coursework assignments.")

    print("\n[3/3] Scanning Gmail for academic threads and exam alerts...")
    emails = search_academic_emails(max_results=5)
    if emails and "error" in emails[0]:
        print(f"  (!) Gmail Notice: {emails[0]['error']}")
        academic_emails = []
    else:
        academic_emails = emails
        print(f"  ✓ Found {len(academic_emails)} relevant academic email threads.")

    # Detect conflicts and crunch periods
    print("\n" + "-" * 65)
    print("CRUNCH & SCHEDULE CONFLICT ANALYSIS")
    print("-" * 65)
    conflicts = detect_crunch_conflicts(calendar_events, coursework_items, academic_emails)

    if not conflicts:
        print("  ✓ No critical crunch conflicts detected in the immediate window.")
    else:
        for c in conflicts:
            sev = c.get("severity")
            print(f"  [{sev}] {c.get('type')}: {c.get('summary')}")
            print(f"        Recommendation: {c.get('recommendation')}\n")

    # Propose Study Sprints
    print("-" * 65)
    print("PROPOSED STUDY SPRINTS (Pending Approval)")
    print("-" * 65)
    all_sprints = []
    for cw in coursework_items:
        sprints = propose_study_sprints(cw, calendar_events)
        for s in sprints:
            all_sprints.append(s)
            print(f"  • {s['summary']}")
            print(f"    Slot: {s['start_time_iso']} to {s['end_time_iso']}")
            print(f"    Phase: {s.get('phase', '')}\n")

    if not all_sprints:
        print("  (No pending sprints generated. Use 'cadence chat' to manually plan a study session.)")

    return all_sprints


def run_interactive_plan():
    """Generates study sprints and prompts user for explicit approval before calendar insertion."""
    sprints = run_academic_audit()
    if not sprints:
        print("\nNo sprints available to schedule.")
        return

    print("\n" + "=" * 65)
    print("STUDY SPRINT SCHEDULER (Explicit Approval Required)")
    print("=" * 65)
    print("Cadence requires your explicit confirmation before adding each session to Google Calendar.\n")

    scheduled_count = 0
    for s in sprints:
        print(f"\nTarget Session: {s['summary']}")
        print(f"Time: {s['start_time_iso']} -> {s['end_time_iso']}")
        print(f"Description: {s['description']}")

        choice = input("Approve and book to your Google Calendar? [y/N]: ").strip().lower()
        if choice in ["y", "yes"]:
            result = schedule_calendar_event(
                summary=s["summary"],
                start_time_iso=s["start_time_iso"],
                end_time_iso=s["end_time_iso"],
                description=s["description"],
                confirmed=True,
            )
            if result.get("status") == "success":
                print(f"  ✓ Scheduled! Event ID: {result.get('event_id')}")
                scheduled_count += 1
            else:
                print(f"  (!) Failed: {result.get('error')}")
        else:
            print("  - Skipped.")

    print(f"\nDone! Successfully added {scheduled_count} study sprint(s) to your Google Calendar.")


def run_chat():
    """Runs a conversational interactive session using Google GenAI / ADK."""
    print("\n" + "=" * 65)
    print("   CADENCE: CONVERSATIONAL ACADEMIC CO-PILOT")
    print("=" * 65)
    print("Type your message (or 'exit' / 'quit' to end):\n")

    # Attempt to initialize google-genai client
    try:
        from google import genai
        from google.genai import types

        api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        client = genai.Client(api_key=api_key) if api_key else genai.Client()
        model_name = os.getenv("CADENCE_MODEL", "gemini-2.5-flash")

        chat = client.chats.create(
            model=model_name,
            config=types.GenerateContentConfig(
                system_instruction=CADENCE_INSTRUCTION,
                tools=CADENCE_TOOLS,
                temperature=0.3,
            ),
        )

        while True:
            try:
                user_input = input("You > ").strip()
                if not user_input:
                    continue
                if user_input.lower() in ["exit", "quit", "q"]:
                    print("Goodbye!")
                    break

                response = chat.send_message(user_input)
                print(f"\nCadence > {response.text}\n")
            except (KeyboardInterrupt, EOFError):
                print("\nSession ended.")
                break
            except Exception as e:
                print(f"\n[Cadence Error]: {e}\n")

    except Exception as e:
        print(f"Notice: Google GenAI Client initialization: {e}")
        print("Falling back to local rule-based assistant mode:")
        run_academic_audit()


def main():
    parser = argparse.ArgumentParser(description="Cadence: Academic Co-Pilot & Calendar Strategist")
    subparsers = parser.add_subparsers(dest="command", help="Cadence commands")

    subparsers.add_parser("audit", help="Run full coursework, email, and crunch conflict audit")
    subparsers.add_parser("plan", help="Generate and interactively approve study sprints")
    subparsers.add_parser("chat", help="Launch interactive chat with Cadence agent")
    web_parser = subparsers.add_parser("web", help="Launch the clean Cadence Web Dashboard")
    web_parser.add_argument("--port", type=int, default=8000, help="Port to bind dashboard server to (default 8000)")

    args = parser.parse_args()

    if args.command == "audit":
        run_academic_audit()
    elif args.command == "plan":
        run_interactive_plan()
    elif args.command == "chat":
        run_chat()
    elif args.command == "web":
        run_web_server(port=args.port)
    else:
        # Default interactive menu
        print("\nWelcome to Cadence: Academic Calendar Co-Pilot")
        print("1. Launch Web Dashboard (web)")
        print("2. Run Academic & Crunch Conflict Audit (audit)")
        print("3. Plan & Approve Study Sprints (plan)")
        print("4. Start Chat with Cadence (chat)")
        print("5. Exit")
        choice = input("\nSelect an option [1-5]: ").strip()
        if choice == "1":
            run_web_server()
        elif choice == "2":
            run_academic_audit()
        elif choice == "3":
            run_interactive_plan()
        elif choice == "4":
            run_chat()
        else:
            print("Exiting.")


if __name__ == "__main__":
    main()
