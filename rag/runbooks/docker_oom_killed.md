# Runbook: Docker Container OOMKilled (Exit Code 137)
- **ID:** RB-002

## Symptom
A backend service container restarts repeatedly and `docker inspect` shows `OOMKilled: true` with Exit Code 137.

## Common Causes
1. Container memory limit (`mem_limit`) is lower than peak app memory usage.
2. Unbounded in-memory caching or loading large files completely into RAM.

## Verification Commands
- `docker inspect <container_id> --format '{{.State.OOMKilled}} {{.State.ExitCode}}'`
- `docker stats --no-stream`
- `dmesg -T | grep -i -E "killed process|oom"`

## Fix
Identify the memory-heavy endpoint, cap batch sizes or stream large payloads, and raise the container memory limit in `docker-compose.yml` before redeploying.