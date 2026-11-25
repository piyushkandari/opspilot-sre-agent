import math
import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from google import genai
from google.genai import types
from pgvector import Vector
from pgvector.psycopg import register_vector

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(ROOT_DIR / "opspilot_agent" / ".env")

EMBEDDING_MODEL = "gemini-embedding-001"
EMBEDDING_DIM = 768
SIMILARITY_THRESHOLD = 0.62  # Reject weak matches to prevent hallucinations


def _embed_query(query: str) -> list[float]:
    client = genai.Client(api_key=os.environ["GOOGLE_API_KEY"])
    response = client.models.embed_content(
        model=EMBEDDING_MODEL,
        contents=query,
        config=types.EmbedContentConfig(
            task_type="RETRIEVAL_QUERY",
            output_dimensionality=EMBEDDING_DIM,
        ),
    )
    values = response.embeddings[0].values
    norm = math.sqrt(sum(v * v for v in values))
    return [v / norm for v in values] if norm > 0 else values


def search_runbooks_rag(query: str, top_k: int = 4) -> dict:
    """Semantically search verified SRE runbooks in PostgreSQL pgvector.

    Args:
        query: Error log, symptom description, or incident summary.
        top_k: Maximum number of relevant runbook sections to return.

    Returns:
        Dictionary with status ('found', 'no_match', or 'db_unavailable') and matched chunks.
    """
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        return {"status": "db_unavailable", "matches": [], "message": "DATABASE_URL is not configured."}

    try:
        query_vec = Vector(_embed_query(query))
        with psycopg.connect(database_url, connect_timeout=5) as conn:
            register_vector(conn)
            rows = conn.execute(
                """
                SELECT filename, runbook_id, section_title, content,
                       1 - (embedding <=> %s) AS similarity
                FROM runbook_chunks
                ORDER BY embedding <=> %s
                LIMIT %s
                """,
                (query_vec, query_vec, top_k),
            ).fetchall()
    except psycopg.OperationalError as exc:
        return {
            "status": "db_unavailable",
            "matches": [],
            "message": f"Vector database unreachable: {exc}",
        }

    matches = [
        {
            "filename": r[0],
            "runbook_id": r[1],
            "section_title": r[2],
            "content": r[3],
            "similarity": round(float(r[4]), 3),
        }
        for r in rows
        if float(r[4]) >= SIMILARITY_THRESHOLD
    ]

    if not matches:
        return {
            "status": "no_match",
            "matches": [],
            "top_score": round(float(rows[0][4]), 3) if rows else 0.0,
        }

    return {"status": "found", "matches": matches}