"""Google ADK Root Agent Entrypoint for Cadence.

Used by ADK CLI tooling (e.g. `adk web`, `adk run`, `adk api_server`).
"""

from cadence.agent import root_agent

# Expose root_agent for the ADK runner
__all__ = ["root_agent"]
