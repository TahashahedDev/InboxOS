# Rate Limiting

## In simple words

Rate limiting caps how many times a single IP address can hit a sensitive
endpoint in a given time window — it's a speed bump against brute-force
abuse of login and token endpoints.

## Why InboxOS uses it

OAuth initiation and token-refresh endpoints are attractive targets for
abuse (credential stuffing, token-guessing, or simple denial-of-service via
request flooding). Limiting request volume per IP makes those attacks
noticeably more expensive without affecting normal usage.

## How it works here

*Verified in code (`backend/app/core/middleware.py`).*

`RequestIDMiddleware` checks a fixed table of path-prefix rules before
processing any request:

| Path prefix | Limit |
|---|---|
| `/api/v1/auth/google` | 10 requests / 60s per IP |
| `/api/v1/auth/outlook` | 10 requests / 60s per IP |
| `/api/v1/auth/callback` | 10 requests / 60s per IP |
| `/auth/outlook/callback` | 10 requests / 60s per IP |
| `/api/v1/auth/refresh` | 20 requests / 60s per IP |
| `/api/v1/auth/logout` | 20 requests / 60s per IP |

The implementation is an **in-memory sliding window**: a plain Python `dict`
keyed by `(ip, path_prefix)` holding a list of request timestamps, pruned on
every check. Requests over the limit get an HTTP 429 with
`{"error": {"code": "RATE_LIMITED", ...}}`.

**This is a single-process design.** It works correctly as long as InboxOS
runs as one uvicorn process. Running multiple worker processes (e.g.
`gunicorn -w 4`) would give each process its own independent counter, so the
effective limit becomes `configured_limit × worker_count` — the isolation
the design assumes would be lost. **Not currently implemented**: a shared
store (Redis) that would make the limit correct across multiple processes.

## Example

Someone scripts 15 rapid `POST /api/v1/auth/refresh` calls from one IP. The
first 20 within the 60-second window succeed (or fail on their own merits);
attempt 21+ within that same window gets a 429 immediately, without ever
reaching the token-lookup logic.

## Interview question

**Your rate limiter is in-memory. What breaks if you deploy two web
processes behind a load balancer?**

## Short answer

Each process keeps its own counter, so a client bouncing between processes
effectively gets `limit × process_count` requests before being blocked
anywhere — the protection weakens proportionally to the number of processes.
The fix is a shared counter store, typically Redis with `INCR` + `EXPIRE` or
a sliding-window sorted set, so all processes check and update the same
state.

## Further reading

- [OWASP — REST Security Cheat Sheet (rate limiting)](https://cheatsheetseries.owasp.org/cheatsheets/REST_Security_Cheat_Sheet.html)
