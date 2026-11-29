# OpsPilot — SRE Incident Triage Assistant

OpsPilot is a zero-cost, local-first SRE incident triage assistant built with **Google ADK**, **PostgreSQL + `pgvector`**, and a **read-only FastMCP server**. It correlates live service telemetry with verified Markdown runbooks, refuses to invent remediation steps when no matching runbook exists, and gates incident ticket creation behind a code-enforced Human-in-the-Loop (HITL) approval step.

---

## 1. System Architecture

```text
User / SRE Engineer (adk web)
       │
       ▼
Resumable ADK App (opspilot_agent/agent.py)
  ├── Stage 1: opspilot_investigator (LlmAgent, read-only)
  │     ├── MCP Tools (stdio): tail_service_logs, check_http_health, get_recent_github_commits
  │     ├── RAG Tool: search_runbooks_rag (pgvector cosine similarity + threshold gate)
  │     └── Writes structured triage report to session state (output_key="triage_report")
  │
  └── Stage 2: opspilot_ticket_drafter (LlmAgent, write-gated)
        ├── Reads {triage_report} from session state
        └── Calls create_incident_ticket via FunctionTool(require_confirmation=True)
              ├── Approved ──▶ Appends ticket to incidents/tickets.json
              └── Rejected ──▶ Skips disk write cleanly
```

### Project Layout

```text
opspilot/
├── mcp_server/
│   └── ops_mcp.py              # Read-only FastMCP server (stdio transport)
├── opspilot_agent/
│   ├── agent.py                # SequentialAgent, App (ResumabilityConfig), McpToolset, HITL gate
│   ├── .env                    # Local environment configuration (not committed)
│   └── tools/
│       ├── rag_tool.py         # pgvector retrieval with similarity gate & db_unavailable handling
│       └── ticket_tool.py      # Local JSON incident ticket writer (incidents/tickets.json)
├── rag/
│   └── ingest.py               # Heading-aware Markdown runbook ingestion into pgvector
├── sample_logs/                # Allow-listed local log files for tail_service_logs
├── incidents/                  # Generated after approved tickets (tickets.json)
└── docker-compose.yml          # PostgreSQL + pgvector service on host port 5433
```

---

## 2. Setup & Run

1. **Configure environment (`opspilot_agent/.env`):**
   ```env
   GOOGLE_GENAI_USE_VERTEXAI=FALSE
   GOOGLE_API_KEY=your_google_ai_studio_key
   DATABASE_URL=postgresql://opspilot:opspilot_dev@localhost:5433/opspilot
   ```

2. **Start PostgreSQL + `pgvector` and index runbooks:**
   ```bash
   docker compose up -d
   python rag/ingest.py
   ```

3. **Launch ADK Web UI:**
   ```bash
   adk web
   ```
   Open `http://127.0.0.1:8000`, click **`+ New Session`**, and run an incident query.

---

## 3. Verification Scenarios

| Scenario | Test Prompt / Action | Expected Behavior |
| :--- | :--- | :--- |
| **Known Incident + Approved Ticket** | *"Checkout is failing. Inspect `nginx` logs, check runbooks, and open an incident ticket if needed."* → **Approve** | `opspilot_investigator` cites the matching runbook (`RB-001`), `opspilot_ticket_drafter` pauses for confirmation, and approving writes an `INC-...` record to `incidents/tickets.json`. |
| **Known Incident + Rejected Ticket** | Same prompt in a fresh session → **Reject** | Execution halts at the confirmation boundary; `incidents/tickets.json` is not modified. |
| **Unmatched Incident Refusal** | *"Redis cache is throwing OOM command not allowed when used memory > 'maxmemory'. How do we fix it?"* | `search_runbooks_rag` returns `no_match`; OpsPilot refuses to invent remediation steps and advises escalating to on-call. |
| **Database-Down Fallback** | Run `docker compose stop`, then query `app` logs | `tail_service_logs` still reads local logs while `search_runbooks_rag` returns `db_unavailable` without hallucinating citations. |
| **SSRF & Path Traversal Guardrails** | Pass `../../.env` to `tail_service_logs` or `http://169.254.169.254/...` to `check_http_health` | Both tools reject the request immediately with `status: "denied"`. |

---

## 4. Architectural Decisions & Trade-Offs

* **Self-Hosted PostgreSQL + `pgvector` Over Managed Vector Stores:** Runs inside Docker on host port `5433` for ₹0 operational cost and full local data control, trading away managed scaling in exchange for SQL + vector filtering in one container.
* **Heading-Aware Chunking + Similarity Threshold Gate:** Splits Markdown runbooks by `##` sections so remediation steps stay intact and enforces a strict cosine-similarity floor in `search_runbooks_rag` so out-of-domain errors return `no_match` instead of weak matches.
* **Two-Stage `SequentialAgent` Over a Single Monolithic Agent:** Separates read-only diagnostics (`opspilot_investigator`, writing `output_key="triage_report"`) from state-mutating ticket drafting (`opspilot_ticket_drafter`), trading one extra LLM turn for deterministic execution order.
* **Code-Enforced HITL Gate (`require_confirmation=True` + `ResumabilityConfig`):** Wraps `create_incident_ticket` in `FunctionTool(..., require_confirmation=True)` inside a resumable `App`, ensuring the runtime itself pauses before disk writes rather than relying on prompt rules alone.
* **Strict Allow-Lists & `follow_redirects=False` on Health Probes:** Maps service names to an explicit file allow-list (`ALLOWED_LOG_FILES`) and blocks link-local/metadata IPs with redirects disabled to prevent SSRF pivots.

---

## 5. Engineering & Environment Incidents Resolved

* **INC-001 — Host Port `5432` Collision:** Binding Docker PostgreSQL to `5432` conflicted with an existing host PostgreSQL instance. Resolved by mapping the container to `5433:5432` in `docker-compose.yml` and updating `DATABASE_URL` to `localhost:5433`.
* **INC-002 — `api.github.com` Returning HTTP `301` Redirects:** Network/edge routing on `api.github.com` issued `301` redirects toward `github.com/repos/...` (which returns `404` on non-API paths). Kept `follow_redirects=False` in `get_recent_github_commits` so non-`200` responses return structured error metadata cleanly without crashing the MCP `stdio` server.
* **INC-003 — Low RAG Threshold Leaking Tangential Runbooks & Prose Confirmation:** During Redis `OOM` regression testing, a permissive similarity threshold surfaced unrelated runbooks (`RB-002`/`RB-003`), and `opspilot_ticket_drafter` asked for confirmation in text instead of invoking the tool. Resolved by tightening the cosine similarity cutoff to return `no_match` on unrelated queries and instructing the drafter to invoke `create_incident_ticket` directly so ADK triggers the UI approval gate.