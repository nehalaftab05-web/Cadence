#!/usr/bin/env python3
"""Cadence Web Server: Serves the Web Dashboard and REST API.

Provides endpoints for academic data sync, crunch conflict analysis,
study sprint proposals, and strict user-approved calendar mutations.
"""

import argparse
import http.server
import json
import os
import sys
from typing import Any, Optional
from urllib.parse import parse_qs, urlparse

from dotenv import load_dotenv

# Ensure environment variables are loaded
load_dotenv()

from cadence.agent import CADENCE_INSTRUCTION
from cadence.auth import DEFAULT_CLIENT_SECRET, DEFAULT_TOKEN_FILE
from cadence.planner import detect_crunch_conflicts, estimate_task_effort, propose_study_sprints
from cadence.tools.calendar_tools import get_calendar_events, schedule_calendar_event
from cadence.tools.classroom_tools import (
    get_classroom_announcements,
    get_classroom_coursework,
    list_classroom_courses,
)
from cadence.tools.gmail_tools import search_academic_emails

WEB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cadence", "web")
INDEX_HTML = os.path.join(WEB_DIR, "index.html")


class CadenceAPIHandler(http.server.BaseHTTPRequestHandler):
    """Handles HTTP requests for Cadence Dashboard and REST APIs."""

    def _set_headers(self, status: int = 200, content_type: str = "application/json"):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_OPTIONS(self):
        self._set_headers(200, "text/plain")

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if path in ["/", "/index.html"]:
            self._serve_dashboard_html()
        elif path == "/api/data":
            self._handle_get_data()
        elif path == "/api/auth/status":
            self._handle_auth_status()
        else:
            self._set_headers(404, "application/json")
            self.wfile.write(json.dumps({"error": "Endpoint not found"}).encode("utf-8"))

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path

        content_length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(content_length).decode("utf-8") if content_length > 0 else "{}"
        try:
            payload = json.loads(body)
        except Exception:
            payload = {}

        if path == "/api/approve_sprint":
            self._handle_approve_single_sprint(payload)
        elif path == "/api/approve_all_sprints":
            self._handle_approve_all_sprints(payload)
        elif path == "/api/chat":
            self._handle_chat(payload)
        else:
            self._set_headers(404, "application/json")
            self.wfile.write(json.dumps({"error": "Endpoint not found"}).encode("utf-8"))

    def _serve_dashboard_html(self):
        """Serves the dashboard HTML."""
        if not os.path.exists(INDEX_HTML):
            self._set_headers(500, "text/plain")
            self.wfile.write(b"Dashboard HTML file not found.")
            return

        with open(INDEX_HTML, "r", encoding="utf-8") as f:
            content = f.read()

        self._set_headers(200, "text/html; charset=utf-8")
        self.wfile.write(content.encode("utf-8"))

    def _handle_auth_status(self):
        """Returns non-blocking OAuth token and secret file availability."""
        status_info = {
            "has_token": os.path.exists(DEFAULT_TOKEN_FILE),
            "has_client_secret": os.path.exists(DEFAULT_CLIENT_SECRET),
        }
        self._set_headers(200, "application/json")
        self.wfile.write(json.dumps(status_info).encode("utf-8"))

    def _handle_get_data(self):
        """Compiles academic data, estimates, conflicts, and sprints. (100% Read-Only, Non-blocking)"""
        try:
            # 1. Google Calendar Events (Asia/Karachi)
            cal_events = get_calendar_events(max_results=50)
            clean_cal_events = [e for e in cal_events if isinstance(e, dict) and "error" not in e]

            # 2. Google Classroom Courses & Coursework (All active current-semester courses)
            courses = list_classroom_courses()
            clean_courses = [c for c in courses if isinstance(c, dict) and "error" not in c]

            coursework = get_classroom_coursework()
            clean_coursework = [cw for cw in coursework if isinstance(cw, dict) and "error" not in cw]

            # Enrich coursework with effort estimation
            for cw in clean_coursework:
                cw["effort_estimate"] = estimate_task_effort(
                    title=cw.get("title", ""),
                    description=cw.get("description", ""),
                    points=cw.get("max_points"),
                )

            # 3. Google Classroom Announcements (Safely returns [] if scope is not authorized)
            announcements = get_classroom_announcements(max_results=10)
            clean_announcements = [a for a in announcements if isinstance(a, dict) and "error" not in a]

            # 4. Gmail Academic Emails
            emails = search_academic_emails(max_results=6)
            clean_emails = [e for e in emails if isinstance(e, dict) and "error" not in e]

            # Check if all APIs failed due to authentication
            raw_items = cal_events + courses + coursework + emails
            has_auth_error = any(
                "auth" in str(item.get("error", "")).lower()
                for item in raw_items
                if isinstance(item, dict) and "error" in item
            )

            # If there's an auth error or if no live data is found at all, signal needs_auth so the frontend falls back cleanly to demo
            if has_auth_error or (not clean_courses and not clean_cal_events and not clean_coursework):
                self._set_headers(200, "application/json")
                self.wfile.write(
                    json.dumps(
                        {
                            "status": "needs_auth",
                            "message": "Google OAuth authorization required or credentials not yet initialized.",
                            "courses": [],
                            "coursework": [],
                            "calendar_events": [],
                            "sprints": [],
                            "conflicts": [],
                        }
                    ).encode("utf-8")
                )
                return

            # 5. Crunch & Conflict Analysis (Asia/Karachi timezone)
            conflicts = detect_crunch_conflicts(clean_cal_events, clean_coursework, clean_emails)

            # 6. Proposed Study Sprints (In-memory proposals only, NO calendar writes!)
            all_sprints = []
            for cw in clean_coursework:
                sprints = propose_study_sprints(cw, clean_cal_events)
                all_sprints.extend(sprints)

            response_data = {
                "status": "success",
                "timezone": "Asia/Karachi",
                "courses": clean_courses,
                "coursework": clean_coursework,
                "announcements": clean_announcements,
                "academic_emails": clean_emails,
                "calendar_events": clean_cal_events,
                "conflicts": conflicts,
                "sprints": all_sprints,
            }

            self._set_headers(200, "application/json")
            self.wfile.write(json.dumps(response_data, default=str).encode("utf-8"))

        except Exception as e:
            # Graceful error handling so UI can cleanly fallback to sandbox demo
            self._set_headers(200, "application/json")
            self.wfile.write(
                json.dumps(
                    {
                        "status": "needs_auth",
                        "error": str(e),
                        "courses": [],
                        "coursework": [],
                        "calendar_events": [],
                        "sprints": [],
                        "conflicts": [],
                    }
                ).encode("utf-8")
            )

    def _handle_approve_single_sprint(self, payload: dict[str, Any]):
        """Executes explicit user approval to schedule a single sprint to Google Calendar."""
        summary = payload.get("summary")
        start_time_iso = payload.get("start_time_iso")
        end_time_iso = payload.get("end_time_iso")
        description = payload.get("description", "")

        if not summary or not start_time_iso or not end_time_iso:
            self._set_headers(400, "application/json")
            self.wfile.write(
                json.dumps({"status": "error", "message": "Missing required sprint fields"}).encode("utf-8")
            )
            return

        # CALL CALENDAR MUTATION WITH confirmed=True (HITL approved)
        result = schedule_calendar_event(
            summary=summary,
            start_time_iso=start_time_iso,
            end_time_iso=end_time_iso,
            description=description,
            confirmed=True,
        )

        self._set_headers(200, "application/json")
        self.wfile.write(json.dumps(result, default=str).encode("utf-8"))

    def _handle_approve_all_sprints(self, payload: dict[str, Any]):
        """Executes explicit user approval for a batch of sprints."""
        sprints = payload.get("sprints", [])
        results = []
        scheduled_count = 0

        for sp in sprints:
            summary = sp.get("summary")
            start_time_iso = sp.get("start_time_iso")
            end_time_iso = sp.get("end_time_iso")
            description = sp.get("description", "")

            if summary and start_time_iso and end_time_iso:
                res = schedule_calendar_event(
                    summary=summary,
                    start_time_iso=start_time_iso,
                    end_time_iso=end_time_iso,
                    description=description,
                    confirmed=True,
                )
                results.append(res)
                if res.get("status") == "success":
                    scheduled_count += 1

        self._set_headers(200, "application/json")
        self.wfile.write(
            json.dumps({"status": "success", "scheduled_count": scheduled_count, "results": results}).encode(
                "utf-8"
            )
        )

    def _handle_chat(self, payload: dict[str, Any]):
        """Handles conversational queries from the dashboard chat drawer."""
        user_message = payload.get("message", "").strip()
        if not user_message:
            self._set_headers(400, "application/json")
            self.wfile.write(json.dumps({"reply": "Empty message."}).encode("utf-8"))
            return

        reply_text = ""
        # Try google-genai
        try:
            from google import genai
            from google.genai import types

            api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
            client = genai.Client(api_key=api_key) if api_key else genai.Client()
            model_name = os.getenv("CADENCE_MODEL", "gemini-2.5-flash")

            response = client.models.generate_content(
                model=model_name,
                contents=user_message,
                config=types.GenerateContentConfig(
                    system_instruction=CADENCE_INSTRUCTION,
                    temperature=0.3,
                ),
            )
            reply_text = response.text
        except Exception as e:
            # Fallback smart planner reply
            reply_text = (
                f"I received your request: '{user_message}'.\n\n"
                "I am actively monitoring your Classroom assignments, Gmail alerts, and Calendar. "
                "Any proposed study sprints will be displayed in your dashboard cards. "
                "Remember, I will only book sessions to your Google Calendar when you click 'Approve'."
            )

        self._set_headers(200, "application/json")
        self.wfile.write(json.dumps({"reply": reply_text}).encode("utf-8"))


def run_web_server(port: int = 8000, host: str = "127.0.0.1"):
    """Starts the Cadence Dashboard HTTP Server."""
    server_address = (host, port)
    httpd = http.server.ThreadingHTTPServer(server_address, CadenceAPIHandler)
    url = f"http://{host}:{port}"
    print("\n" + "=" * 65)
    print("   CADENCE WEB DASHBOARD SERVER")
    print("=" * 65)
    print(f"Server running at: {url}")
    print("Open this URL in your web browser to explore your academic dashboard.")
    print("Press Ctrl+C to stop the server.\n")

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping Cadence Web Server.")
        httpd.server_close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Cadence Web Dashboard Server")
    parser.add_argument("--port", type=int, default=8000, help="Port to bind the server to (default 8000)")
    parser.add_argument("--host", type=str, default="127.0.0.1", help="Host address (default 127.0.0.1)")
    args = parser.parse_args()

    run_web_server(port=args.port, host=args.host)
