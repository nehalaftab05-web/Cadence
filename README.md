# Cadence: Academic Co-Pilot & Calendar Strategist

Cadence is an intelligent academic calendar assistant built with **Google ADK (Agent Development Kit)** and **Google GenAI**. It connects your academic universe—Google Classroom coursework, academic Gmail threads, and Google Calendar—to forecast workload, detect crunch conflicts, and proactively schedule focused study sprints.

---

## Key Features

1. **Academic Visibility**:
   - **Google Classroom**: Reads enrolled courses, assignments, due dates, point weights, and teacher announcements.
   - **Academic Gmail**: Scans email threads for syllabus updates, exam dates, assignment details, and professor notices.
   - **Google Calendar**: Inspects existing commitments, lectures, and free study blocks.

2. **Workload & Effort Estimation**:
   - Analyzes assignment scope, complexity, and point values to estimate required hours and recommend phased study sprints (breakdown into research, drafting, problem solving, and verification).

3. **Crunch & Burnout Conflict Detection**:
   - Identifies imminent deadlines (< 48 hours).
   - Detects clustered deadlines across multiple subjects.
   - Identifies days preceding deadlines that are already saturated with calendar events (> 4h).

4. **Human-in-the-Loop Safety Guardrail**:
   - **Strict Approval Policy**: Cadence *never* schedules or alters Google Calendar events without explicit, unambiguous user confirmation.
   - Proposes date, time, and syllabus topic clearly, only executing when the user clicks **Approve Plan** or confirms in chat/CLI.

5. **Clean Web Dashboard**:
   - Rich interactive single-page dashboard displaying live metrics, conflict badges, coursework cards with effort breakdown, and proposed study sprints with one-click approval buttons and live chat drawer.

---

## Project Structure

```
Cadence/
├── .secrets/
│   ├── client_secret.json      # OAuth 2.0 Client credentials
│   └── token.json              # Cached OAuth tokens
├── cadence/
│   ├── __init__.py
│   ├── auth.py                 # Multi-service OAuth manager (Calendar, Gmail, Classroom)
│   ├── agent.py                # Google ADK agent definition & system instructions
│   ├── planner.py              # Effort estimation, conflict detection & sprint generator
│   ├── tools/
│   │   ├── __init__.py
│   │   ├── calendar_tools.py   # Read events & schedule sprints with approval guardrail
│   │   ├── classroom_tools.py  # Courses, coursework, and announcements
│   │   └── gmail_tools.py      # Academic email search
│   └── web/
│       └── index.html          # Clean Web Dashboard UI
├── web_server.py               # Local Web Dashboard server & REST API
├── agent.py                    # Root agent entrypoint for Google ADK CLI (adk web / adk run)
├── main.py                     # Unified runner (web, audit, plan, chat)
├── test_cal.py                 # Standalone Calendar OAuth test script
├── .env                        # Local environment variables (GEMINI_API_KEY, etc.)
├── .env.example                # Example environment template
└── README.md
```

---

## Quickstart Guide

### 1. Prerequisites & Dependencies

Install the required packages:
```bash
pip install google-genai google-adk google-api-python-client google-auth-oauthlib python-dotenv
```

### 2. Configure Environment

Edit your [`.env`](.env) file:
```env
GEMINI_API_KEY=your_gemini_api_key_here
CADENCE_MODEL=gemini-2.5-flash
```

### 3. Google API Credentials

Place your Google Cloud OAuth 2.0 Client Credentials file at:
```
.secrets/client_secret.json
```

Ensure the following Google Cloud APIs are enabled in your Google Cloud Project:
- **Google Calendar API**
- **Gmail API**
- **Google Classroom API**

On the first run, Cadence will launch a local browser window to grant consent, caching your token in `.secrets/token.json`.

---

## Running Cadence

### Option 1: Web Dashboard (Recommended)

Launch the modern web dashboard:
```bash
python main.py web
# or:
python web_server.py --port 8000
```
Then navigate to **`http://localhost:8000`** in your browser. 
- Displays active coursework, effort estimates, and crunch warnings.
- Review proposed study sprints and click **Approve Plan** (or approve individual sprints) to book them on Google Calendar.
- Includes an embedded chat drawer to converse with Cadence directly.

### Option 2: Google ADK Web UI

Cadence is fully configured for Google ADK tooling:
```bash
adk web .
```
This loads `root_agent` from `agent.py` and provides the native ADK developer UI with interactive tool inspection.

### Option 3: Terminal CLI

```bash
# 1. Run full Academic & Crunch Conflict Audit
python main.py audit

# 2. Review and interactively approve proposed Study Sprints to Google Calendar
python main.py plan

# 3. Start a multi-turn chat with the Cadence Agent
python main.py chat
```
