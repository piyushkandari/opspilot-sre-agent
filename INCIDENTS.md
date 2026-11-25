printf '%s\n' '# OpsPilot Incident & Debugging Log

## INC-001: Local PostgreSQL Port 5432 Conflict
- **Symptom:** `python rag/ingest.py` failed with `FATAL: role "opspilot" does not exist` on both `127.0.0.1:5432` and `[::1]:5432`.
- **Diagnosis Command:** `ss -tulpn | grep 5432` confirmed a host system PostgreSQL service already occupied port 5432.
- **Fix:** Remapped the `pgvector` Docker container to `127.0.0.1:5433:5432` in `docker-compose.yml` and updated `DATABASE_URL`.

## INC-002: Empty Markdown File Crashed Embedding Pipeline
- **Symptom:** `gemini-embedding-001` returned `400 INVALID_ARGUMENT: EmbedContentRequest.content contains an empty Part.`
- **Diagnosis Command:** `wc -c rag/runbooks/*.md` revealed a 0-byte runbook file.
- **Fix:** Populated the missing file and added an empty-file guard inside `chunk_runbook()` so malformed files are skipped instead of aborting ingestion.' > INCIDENTS.md