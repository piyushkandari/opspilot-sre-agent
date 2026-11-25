# Runbook: PostgreSQL Too Many Clients / Connection Pool Exhausted
- **ID:** RB-003

## Symptom
API requests fail with HTTP 500 and logs show `FATAL: sorry, too many clients already` or `remaining connection slots are reserved`.

## Common Causes
1. Application opens a new DB connection per HTTP request without closing it.
2. Connection pool `max_size` across multiple workers exceeds Postgres `max_connections`.

## Verification Commands
- `psql -c "SELECT state, count(*) FROM pg_stat_activity GROUP BY state;"`
- `psql -c "SHOW max_connections;"`

## Fix
Terminate stuck idle-in-transaction sessions, enforce connection pooling (`psycopg_pool` or PgBouncer), and ensure total app pool size stays below 80 percent of `max_connections`.