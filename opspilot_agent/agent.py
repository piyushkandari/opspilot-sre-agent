import sys
from pathlib import Path

from google.adk.agents import LlmAgent
from google.adk.agents.sequential_agent import SequentialAgent
from google.adk.apps.app import App, ResumabilityConfig
from google.adk.tools import FunctionTool
from google.adk.tools.mcp_tool import McpToolset
from google.adk.tools.mcp_tool.mcp_session_manager import StdioConnectionParams
from mcp import StdioServerParameters

from .tools.rag_tool import search_runbooks_rag
from .tools.ticket_tool import create_incident_ticket

MCP_SERVER_SCRIPT = str(
    Path(__file__).resolve().parent.parent / "mcp_server" / "ops_mcp.py"
)

ops_mcp_toolset = McpToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            command=sys.executable,
            args=[MCP_SERVER_SCRIPT],
        ),
        timeout=10,
    ),
    tool_filter=[
        "tail_service_logs",
        "check_http_health",
        "get_recent_github_commits",
    ],
)

confirmed_ticket_tool = FunctionTool(
    create_incident_ticket,
    require_confirmation=True,
)

investigator_agent = LlmAgent(
    name="opspilot_investigator",
    model="gemini-3.5-flash-lite",
    description="Gathers live MCP telemetry and queries pgvector runbooks to produce a structured triage report.",
    instruction=(
        "You are OpsPilot Investigator, a read-only SRE diagnostic specialist.\n"
        "1. GATHER LIVE EVIDENCE FIRST: If the user mentions a service ('nginx' or 'app'), a URL, or a GitHub repo, "
        "call the matching read-only MCP tool (`tail_service_logs`, `check_http_health`, or `get_recent_github_commits`).\n"
        "2. VERIFY AGAINST RUNBOOKS: Whenever diagnosing an error, outage, or failing log, ALWAYS call `search_runbooks_rag` "
        "using the exact error symptoms observed. For pure read-only health or commit status checks with no incident reported, "
        "report the live MCP telemetry directly without calling `search_runbooks_rag`.\n"
        "3. RESPOND WITH STRUCTURE: For incidents, provide (a) Live Evidence Observed, (b) Probable Cause, "
        "(c) Verification Commands, (d) Recommended Fix, and (e) Source Citations (filename, Runbook ID, section, similarity score).\n"
        "4. STRICT REFUSAL RULE: If `search_runbooks_rag` returns `no_match`, OR if none of the returned chunks "
        "directly cover the affected service and error, DO NOT output remediation commands or config changes from general knowledge. "
        "Report only the live/reported symptoms, state clearly that no verified runbook covers this issue, and advise escalating to the on-call engineer.\n"
        "5. If `search_runbooks_rag` returns `db_unavailable`, inform the engineer that PostgreSQL is offline."
    ),
    tools=[search_runbooks_rag, ops_mcp_toolset],
    output_key="triage_report",
)

ticket_drafter_agent = LlmAgent(
    name="opspilot_ticket_drafter",
    model="gemini-3.5-flash-lite",
    description="Creates an incident ticket only after human confirmation based on the triage report.",
    instruction=(
    "You are OpsPilot Ticket Drafter.\n"
    "Review the triage report from the investigator below:\n"
    "{triage_report}\n"
    "- If an active error, outage, or escalation-required incident was reported, IMMEDIATELY call `create_incident_ticket` "
    "with title, severity, service, summary, and runbook_id (use 'NONE' if no runbook matched). "
    "NEVER ask the user for confirmation in text—the runtime confirmation gate handles approval automatically.\n"
    "- Only skip `create_incident_ticket` if the user merely requested a routine health or commit status check with zero errors."
    ),
    tools=[confirmed_ticket_tool],
)

workflow_agent = SequentialAgent(
    name="opspilot_triage_workflow",
    description="Runs read-only investigation first, then gates incident ticket creation behind human confirmation.",
    sub_agents=[investigator_agent, ticket_drafter_agent],
)

app = App(
    name="opspilot_agent",
    root_agent=workflow_agent,
    resumability_config=ResumabilityConfig(is_resumable=True),
)

# Keep `root_agent` exported for standard ADK discovery
root_agent = workflow_agent