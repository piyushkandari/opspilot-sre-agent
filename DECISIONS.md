# Architectural Decisions

## 1. Self-Hosted PostgreSQL + `pgvector` Over Hosted Vector Databases
* **Decision:** Run `pgvector` inside Docker on host port `5433` rather than using a paid or external managed vector store.
* **Trade-off:** Requires local container lifecycle management (`docker compose up -d` / `stop`), but keeps total cost at ₹0, keeps runbook data local, and allows joining/filtering relational metadata alongside cosine similarity queries.

## 2. Heading-Aware Chunking + Similarity Threshold Gate
* **Decision:** Chunk runbooks by Markdown section headings (`##`) and enforce a minimum cosine similarity threshold in `search_runbooks_rag`.
* **Trade-off:** Larger or uneven sections can reduce retrieval granularity compared to fixed token windows, but preserving section structure keeps troubleshooting steps intact and returning `no_match` below threshold prevents weak/unrelated runbooks from masquerading as ground truth.

## 3. Two-Stage `SequentialAgent` Over a Single Monolithic Agent
* **Decision:** Split triage into `opspilot_investigator` (read-only evidence + RAG) and `opspilot_ticket_drafter` (state-driven ticket proposal) using `output_key="triage_report"`.
* **Trade-off:** Adds an extra LLM turn per incident and increases latency on free-tier quotas, but enforces clean separation between diagnostic reasoning and side-effecting ticket actions.

## 4. Code-Enforced HITL Gate (`require_confirmation=True` + `ResumabilityConfig`)
* **Decision:** Wrap `create_incident_ticket` in `FunctionTool(create_incident_ticket, require_confirmation=True)` inside an `App` with `ResumabilityConfig(is_resumable=True)` instead of relying on prompt wording alone.
* **Trade-off:** Requires session resumability support in the runtime and UI, but guarantees no ticket is written to `incidents/tickets.json` unless explicitly confirmed.

## 5. Strict Allow-Lists & `follow_redirects=False` on Health Probes
* **Decision:** Allow-list approved log keys in `tail_service_logs` and block metadata/link-local targets with `follow_redirects=False` in `check_http_health`.
* **Trade-off:** Disabling redirects means endpoints that legitimately return `301`/`302` report redirect status codes rather than following chains, but prevents open-redirect or internal SSRF pivot behavior.