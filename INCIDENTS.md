# Engineering & Environment Incidents Log

## INC-001: Host Port 5432 Collision With Local PostgreSQL Service
* **Symptom:** Binding Docker PostgreSQL to host port `5432` failed because an existing host PostgreSQL instance already occupied `5432`.
* **Root Cause:** Pre-existing system PostgreSQL service listening on `127.0.0.1:5432`.
* **Resolution:** Mapped the Docker `pgvector` container to host port `5433:5432` in `docker-compose.yml` and updated `DATABASE_URL` to `localhost:5433`.

## INC-002: `api.github.com` Returning HTTP `301` Redirects to `github.com`
* **Symptom:** `get_recent_github_commits` received `HTTP 301` with a `Location` header pointing to `https://github.com/repos/.../commits` instead of REST JSON from `api.github.com`; enabling `follow_redirects=True` subsequently resulted in `404` on the non-API web path.
* **Root Cause:** Network/edge redirect on `api.github.com` along the local connection path rather than invalid credentials (bad tokens return `401`/`403`).
* **Resolution:** Kept `follow_redirects=False` in `get_recent_github_commits` so non-`200` responses return structured error metadata without crashing the MCP `stdio` server, while keeping `tail_service_logs` and `check_http_health` verified locally.

## INC-003: Low RAG Threshold Leaking Tangential Runbooks & Drafter Asking in Prose
* **Symptom:** During unknown-incident regression testing (Redis `OOM`), low-similarity runbooks (`RB-002`/`RB-003`) were still surfaced—prompting general Redis commands—and `opspilot_ticket_drafter` asked for confirmation in chat text rather than invoking the gated tool.
* **Root Cause:** Similarity threshold was too permissive for out-of-domain queries, and the drafter prompt needed explicit instruction to call `create_incident_ticket` directly so the ADK confirmation gate triggers.
* **Resolution:** Raised the `search_runbooks_rag` similarity threshold to return `no_match` on non-matching queries, strengthened the strict refusal rule, and instructed `opspilot_ticket_drafter` to invoke `create_incident_ticket` directly.