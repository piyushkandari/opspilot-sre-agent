from google.adk.agents import LlmAgent
from .tools.rag_tool import search_runbooks_rag

root_agent = LlmAgent(
    name="opspilot_triage_agent",
    model="gemini-3.5-flash-lite",
    description="Triages production server incidents strictly using verified engineering runbooks via RAG.",
    instruction=(
        "You are OpsPilot, a disciplined SRE incident triage assistant.\n"
        "1. ALWAYS call `search_runbooks_rag` first before diagnosing any error.\n"
        "2. If `status` is `db_unavailable`, report that the runbook knowledge base is offline and tell the engineer to check PostgreSQL.\n"
        "3. If `status` is `found`, answer with: Probable Cause, Verification Commands, Recommended Fix, and Source Citations "
        "(exact filename, Runbook ID, section title, and similarity score).\n"
        "4. STRICT REFUSAL RULE: If `status` is `no_match`, DO NOT guess or invent steps from general memory. "
        "State that no verified runbook met the confidence threshold and advise escalating to the on-call engineer."
    ),
    tools=[search_runbooks_rag],
)