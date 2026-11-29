import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
TICKETS_FILE = ROOT_DIR / "incidents" / "tickets.json"


def create_incident_ticket(
    title: str,
    severity: str,
    service: str,
    summary: str,
    runbook_id: str = "NONE",
) -> dict:
    """Create an incident triage ticket after explicit human confirmation.

    Args:
        title: Concise incident title.
        severity: Incident severity (e.g., 'SEV-1', 'SEV-2', 'SEV-3').
        service: Affected service name ('nginx', 'app', or other).
        summary: Concise evidence, root cause, and recommended next step.
        runbook_id: Matching runbook ID (e.g., 'RB-001') or 'NONE'.
    """
    TICKETS_FILE.parent.mkdir(parents=True, exist_ok=True)

    if TICKETS_FILE.exists():
        try:
            existing = json.loads(TICKETS_FILE.read_text(encoding="utf-8"))
            if not isinstance(existing, list):
                existing = []
        except json.JSONDecodeError:
            existing = []
    else:
        existing = []

    ticket_id = f"INC-{uuid.uuid4().hex[:8].upper()}"
    ticket = {
        "ticket_id": ticket_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "status": "OPEN",
        "title": title.strip(),
        "severity": severity.strip().upper(),
        "service": service.strip(),
        "runbook_id": runbook_id.strip(),
        "summary": summary.strip(),
    }

    existing.append(ticket)
    TICKETS_FILE.write_text(json.dumps(existing, indent=2), encoding="utf-8")

    return {
        "status": "created",
        "ticket_id": ticket_id,
        "file": str(TICKETS_FILE.relative_to(ROOT_DIR)),
        "ticket": ticket,
    }