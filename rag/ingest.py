import math
import os
import re
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from google import genai
from google.genai import types
from pgvector import Vector
from pgvector.psycopg import register_vector

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / "opspilot_agent" / ".env")

RUNBOOKS_DIR = ROOT_DIR / "rag" / "runbooks"
DATABASE_URL = os.environ["DATABASE_URL"]
EMBEDDING_MODEL = "gemini-embedding-001"
EMBEDDING_DIM = 768

client = genai.Client(api_key=os.environ["GOOGLE_API_KEY"])


def l2_normalize(values: list[float]) -> list[float]:
    """Normalize truncated MRL vectors (required for gemini-embedding-001 below 3072 dims)."""
    norm = math.sqrt(sum(v * v for v in values))
    return [v / norm for v in values] if norm > 0 else values


def embed_text(text: str, task_type: str = "RETRIEVAL_DOCUMENT") -> list[float]:
    response = client.models.embed_content(
        model=EMBEDDING_MODEL,
        contents=text,
        config=types.EmbedContentConfig(
            task_type=task_type,
            output_dimensionality=EMBEDDING_DIM,
        ),
    )
    return l2_normalize(response.embeddings[0].values)


def chunk_runbook(file_path: Path) -> list[dict]:
    """Split a Markdown runbook into heading-aware chunks while keeping title/ID context."""
    raw = file_path.read_text(encoding="utf-8").strip()
    if not raw:
        print(f"Skipping empty file: {file_path.name}")
        return []
    title_match = re.search(r"^#\s+(.+)$", raw, re.MULTILINE)
    id_match = re.search(r"\*\*ID:\*\*\s*([A-Z0-9-]+)", raw)

    doc_title = title_match.group(1).strip() if title_match else file_path.stem
    runbook_id = id_match.group(1).strip() if id_match else "UNKNOWN"

    # Split on ## headings; if none exist (like nginx_502.md), keep whole doc as one chunk
    sections = re.split(r"(?m)^##\s+", raw)
    chunks = []

    if len(sections) == 1:
        chunks.append({
            "filename": file_path.name,
            "runbook_id": runbook_id,
            "section_title": doc_title,
            "content": raw,
        })
    else:
        header_intro = sections[0].strip()
        for sec in sections[1:]:
            lines = sec.strip().splitlines()
            sec_title = lines[0].strip()
            sec_body = "\n".join(lines[1:]).strip()
            full_chunk = f"{doc_title} ({runbook_id}) - {sec_title}\n{sec_body}"
            chunks.append({
                "filename": file_path.name,
                "runbook_id": runbook_id,
                "section_title": sec_title,
                "content": full_chunk,
            })
        if header_intro and len(chunks) == 0:
            chunks.append({
                "filename": file_path.name,
                "runbook_id": runbook_id,
                "section_title": doc_title,
                "content": header_intro,
            })

    return chunks


def main() -> None:
    with psycopg.connect(DATABASE_URL) as conn:
        conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        conn.commit()
        register_vector(conn)

        conn.execute(
            f"""
            CREATE TABLE IF NOT EXISTS runbook_chunks (
                id SERIAL PRIMARY KEY,
                filename TEXT NOT NULL,
                runbook_id TEXT NOT NULL,
                section_title TEXT NOT NULL,
                content TEXT NOT NULL,
                embedding vector({EMBEDDING_DIM}) NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS runbook_chunks_embedding_idx
            ON runbook_chunks USING hnsw (embedding vector_cosine_ops)
            """
        )
        # Idempotent re-ingestion: clear old rows before re-indexing
        conn.execute("TRUNCATE TABLE runbook_chunks")

        total = 0
        for md_file in sorted(RUNBOOKS_DIR.glob("*.md")):
            for chunk in chunk_runbook(md_file):
                vec = Vector(embed_text(chunk["content"], task_type="RETRIEVAL_DOCUMENT"))
                conn.execute(
                    """
                    INSERT INTO runbook_chunks (filename, runbook_id, section_title, content, embedding)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (
                        chunk["filename"],
                        chunk["runbook_id"],
                        chunk["section_title"],
                        chunk["content"],
                        vec,
                    ),
                )
                total += 1
                print(f"Indexed: {chunk['filename']} -> {chunk['section_title']}")

        conn.commit()
        print(f"\nDone. Indexed {total} chunks into PostgreSQL pgvector.")


if __name__ == "__main__":
    main()