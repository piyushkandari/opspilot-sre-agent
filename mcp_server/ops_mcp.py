import ipaddress
import os
import sys
from pathlib import Path
from urllib.parse import urlparse

import httpx

try:
    from mcp.server.fastmcp import FastMCP
except ImportError:
    from fastmcp import FastMCP

mcp = FastMCP("opspilot-readonly-ops")

ROOT_DIR = Path(__file__).resolve().parent.parent
LOGS_DIR = (ROOT_DIR / "sample_logs").resolve()

ALLOWED_LOG_FILES = {
    "nginx": LOGS_DIR / "nginx_error.log",
    "app": LOGS_DIR / "app_error.log",
}

BLOCKED_HOSTS = {"169.254.169.254", "metadata.google.internal"}


@mcp.tool()
def tail_service_logs(service_name: str, lines: int = 20) -> dict:
    """Read the last N lines of a server log file for an approved service.
ALLOWED_LOG_FILES = {
    "nginx": LOGS_DIR / "nginx_error.log",
    "app": 
    Args:
        service_name: Service identifier ('nginx' or 'app').
        lines: Number of trailing lines to return (capped between 1 and 50).
    """
    key = service_name.strip().lower()
    if key not in ALLOWED_LOG_FILES:
        return {
            "status": "denied",
            "message": f"Unknown or unauthorized service '{service_name}'. Allowed: {list(ALLOWED_LOG_FILES.keys())}",
        }

    safe_lines = max(1, min(lines, 50))
    log_path = ALLOWED_LOG_FILES[key].resolve()

    if not str(log_path).startswith(str(LOGS_DIR)) or not log_path.exists():
        return {"status": "error", "message": f"Log file for '{key}' is missing."}

    all_lines = log_path.read_text(encoding="utf-8").splitlines()
    return {
        "status": "ok",
        "service": key,
        "file": log_path.name,
        "lines_returned": min(len(all_lines), safe_lines),
        "content": "\n".join(all_lines[-safe_lines:]),
    }


@mcp.tool()
def check_http_health(url: str) -> dict:
    """Perform a read-only HTTP GET health check against a target URL.

    Args:
        url: Full HTTP or HTTPS URL (e.g., 'http://127.0.0.1:8000' or 'https://example.com').
    """
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return {"status": "denied", "message": "Only valid http:// or https:// URLs are allowed."}

    host = parsed.hostname.lower()
    if host in BLOCKED_HOSTS:
        return {"status": "denied", "message": "Access to cloud metadata endpoints is blocked."}

    try:
        ip = ipaddress.ip_address(host)
        if ip.is_link_local:
            return {"status": "denied", "message": "Link-local IP addresses are blocked."}
    except ValueError:
        pass

    try:
        with httpx.Client(timeout=5.0, follow_redirects=False) as client:
            resp = client.get(url)
        return {
            "status": "ok",
            "url": url,
            "http_status": resp.status_code,
            "latency_ms": round(resp.elapsed.total_seconds() * 1000, 1),
        }
    except httpx.RequestError as exc:
        return {
            "status": "unreachable",
            "url": url,
            "error": str(exc),
        }


@mcp.tool()
def get_recent_github_commits(owner: str, repo: str, limit: int = 5) -> dict:
    """Fetch recent commit titles and SHAs from a public GitHub repository (read-only).

    Args:
        owner: GitHub username or organization name.
        repo: GitHub repository name.
        limit: Number of recent commits to return (1 to 10).
    """
    safe_limit = max(1, min(limit, 10))
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "OpsPilot-MCP"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"

    api_url = f"https://api.github.com/repos/{owner}/{repo}/commits?per_page={safe_limit}"
    try:
        with httpx.Client(timeout=10.0, follow_redirects=True) as client:
            resp = client.get(api_url, headers=headers)
        if resp.status_code != 200:
            return {
                "status": "error",
                "http_status": resp.status_code,
                "message": "Could not fetch commits (check owner/repo name or rate limit).",
            }
        commits = [
            {
                "sha": item["sha"][:7],
                "author": item["commit"]["author"]["name"],
                "date": item["commit"]["author"]["date"],
                "message": item["commit"]["message"].splitlines()[0],
            }
            for item in resp.json()
        ]
        return {"status": "ok", "repo": f"{owner}/{repo}", "commits": commits}
    except httpx.RequestError as exc:
        return {"status": "error", "message": str(exc)}


if __name__ == "__main__":
    print("Starting OpsPilot read-only MCP server (stdio)...", file=sys.stderr)
    mcp.run(transport="stdio")
