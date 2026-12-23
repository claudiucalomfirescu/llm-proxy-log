# Specification · llm-proxy-log

> Source of truth. If a behaviour is not here, a rebuild may drop it.
> Version: 1.2 · Contracts provided: K-agent-headers@1, K-log-schema@1 · Contracts used: K-openai-chat@1

## 1. Glossary
| Term | Meaning |
|---|---|
| Provider | The real LLM API (OpenRouter by default; any OpenAI-compatible API). |
| Agent | A program that calls the LLM: a support bot, a coding assistant. Identified by `X-Agent-Id`. |
| User | The person (or persona) an agent works for. Identified by `X-Agent-User`. The unit the dashboard and console group by. |
| Session | One conversation or task: every LLM call that shares the same message history. Identified by `X-Session-Id`. |
| Call | One HTTP request through the proxy and its answer: one row in `calls`. |
| Turn | One chat completion inside a session. A session with tool use has several turns. |
| Gateway | The proxy's traffic and money rules: free-model list, rate limit, spend cap, replay cache. |
| Free model | A model whose id ends in `:free`, or `openrouter/free`. Everything else counts as paid. |
| Budget | How many calls, tokens or dollars one user may use per UTC day. |
| Real key | The provider API key. Only the proxy process holds it. |
| Client key | Whatever key the agent sends (often a dummy). Never forwarded; only its hash is logged. |
| Demo team | Four made-up agents at "Brightleaf Software" used to generate demo traffic. |

## 2. Components
| Id | Component | Responsibility | Inputs | Outputs |
|---|---|---|---|---|
| C-01 | proxy (`proxy/proxy.py`) | Forward every request to the provider with the real key; record it | HTTP from agents | HTTP to provider; rows in `calls` |
| C-02 | log store (`proxy/logstore.py`) | Create/upgrade the SQLite file; write rows without ever raising | rows | `logs/proxy.db` |
| C-03 | gateway (`proxy/gateway.py`, `proxy/sse.py`) | Choose a model, rate limit, cap spend, cache replies for chat completions; pass streams on | chat requests | provider calls; `logs/gateway.db` |
| C-07 | budgets (`proxy/budget.py`) | Refuse a user who is over a daily limit | `PROXY_BUDGETS`, `calls` | refusals; `GET /v1/budgets` |
| C-04 | dashboard (`dashboard/`) | Read the log read-only; show KPIs, calls per day per user, users, sessions, a transcript | `logs/proxy.db` | web page + JSON API on :8091 |
| C-05 | client helper (`demo/client.py`) | The demo agents' chat call with the identity headers | agent name, user, dept | headers on every call |
| C-06 | demo (`demo/`) | A four-agent team with tools over a made-up company; offline fake LLM; recorded data | scenarios | traffic; `demo/data/` |

## 3. Contracts

### K-openai-chat@1 (used)
`POST /v1/chat/completions` with the OpenAI request/response shape, including `tools`,
`tool_calls` and `usage`. Every other path under `/v1` (for example `GET /v1/models`) is passed
through unchanged. Both plain answers and streams (`"stream": true`, server-sent events ending in
`data: [DONE]`) are supported.

### K-agent-headers@1 (provided) · who is calling
Sent by clients, read and logged by the proxy, **removed before forwarding**.

| Header | Required | Meaning | Logged as |
|---|---|---|---|
| `X-Agent-User` | recommended | The person or persona the traffic belongs to (`omar`, `tom-becker`) | `calls.user` |
| `X-Agent-Id` | optional | The agent program (`support-bot`). Defaults to the user. | `calls.agent` |
| `X-Session-Id` | optional | Conversation id. If absent, derived (below). | `calls.session` |
| `X-Agent-Dept` | optional | Department or team | `calls.dept` |
| `X-Agent-<Anything>` | optional | Free labels | `calls.labels` JSON, key = the part after `X-Agent-`, lower-cased (`X-Agent-Sim-Time` → `sim-time`) |
| `Authorization` | optional | The client's own key. Never forwarded. | `calls.key_id` = first 8 hex chars of SHA-256 of the bearer token |

Fallbacks, applied in this order:
- `user` = `X-Agent-User`, else `key:<key_id>` if the client sent a key, else `anonymous`.
- `agent` = `X-Agent-Id`, else `user`.
- `session` = `X-Session-Id`, else `auto-` + first 12 hex of SHA-256 of `agent + "\0" + JSON(first user message content)`
  (so every turn of one conversation gets the same id), else NULL for requests without messages. JSON here is
  the format of Python's `json.dumps(value, sort_keys=True)`: non-ASCII characters as `\uXXXX` escapes, `", "`
  and `": "` as separators.

Example:
```http
POST /v1/chat/completions
Authorization: Bearer dummy
X-Agent-User: omar
X-Agent-Dept: support
X-Agent-Id: support-bot
X-Session-Id: 4f1c2a9e7b10
X-Agent-Org: brightleaf
```

### K-log-schema@1 (provided) · `logs/proxy.db`
One SQLite file (path `PROXY_LOG_DB`, default `logs/proxy.db`), table `calls`, one row per call.
Consumers MUST tolerate extra columns and extra tables. Older files are upgraded in place by adding
missing columns.

| Column | Type | Meaning |
|---|---|---|
| `id` | INTEGER PK | insertion order |
| `ts` | TEXT | request start, UTC, `YYYY-MM-DDTHH:MM:SSZ` |
| `duration_ms` | INTEGER | until the whole answer had arrived |
| `user` | TEXT | K-agent-headers@1 user (never NULL for rows written by this proxy) |
| `agent` | TEXT | K-agent-headers@1 agent |
| `dept` | TEXT | nullable |
| `session` | TEXT | K-agent-headers@1 session |
| `key_id` | TEXT | 8 hex chars, nullable |
| `method`, `path` | TEXT | as received, e.g. `POST`, `/v1/chat/completions` |
| `status` | INTEGER | HTTP status returned to the client |
| `model` | TEXT | model the client asked for |
| `upstream_model` | TEXT | model that actually answered, as named in the answer; the model last tried if there was none |
| `finish_reason` | TEXT | of the first choice |
| `usage` | TEXT (JSON) | the provider's `usage` object |
| `prompt_tokens`, `completion_tokens`, `total_tokens` | INTEGER | copied from `usage`, nullable |
| `cost_usd` | REAL | paid-model cost when known, nullable |
| `route` | TEXT | how a chat completion was answered: `primary` (the free model asked for), `fallback` (another model), `direct` (the paid model asked for), `cache`, `refused` (by the proxy itself), `passthrough` (not a valid request, sent on as is). NULL for other endpoints and with the gateway off |
| `attempts` | INTEGER | upstream attempts the gateway made |
| `error` | TEXT (JSON) | provider or proxy error object, NULL on success |
| `request` | TEXT (JSON) | body as sent by the client, secrets redacted |
| `response` | TEXT (JSON) | body as returned to the client, secrets redacted; a stream is stored as the one `chat.completion` it adds up to |
| `labels` | TEXT (JSON) | other `X-Agent-*` headers, NULL if none |
| `firewall_level` | TEXT | always NULL here; filled by llm-proxy-firewall (K-log-schema@2) |

Indexes on `session`, `user`, `ts`.

### Proxy HTTP surface
| Route | Behaviour |
|---|---|
| `GET, POST, PUT, PATCH, DELETE /v1/...` | forwarded to `UPSTREAM_BASE_URL` + path, logged |
| `GET /healthz` | `{"ok": true, "logging": bool, "gateway": bool}`; not forwarded, not logged |
| `GET /v1/gateway/status` | gateway state (fields below); not forwarded, not logged |
| `GET /v1/budgets` | `{user: {"used": {"calls", "tokens", "usd"}, "limit": {…}}}` for today; not forwarded, not logged |

Environment: `OPENROUTER_API_KEY` (required), `UPSTREAM_BASE_URL` (default
`https://openrouter.ai/api/v1`), `PROXY_HOST`/`PROXY_PORT` (127.0.0.1:8080), `PROXY_LOGGING`
(on), `PROXY_LOG_DB` (logs/proxy.db), `PROXY_GATEWAY` (on), `PROXY_BUDGETS` (none) and:

| Setting | Default | Meaning |
|---|---|---|
| `GATEWAY_FREE_MODELS` | five ids, last `openrouter/free` | comma-separated free models, tried in this order after the one asked for |
| `GATEWAY_PAID_MODEL` | empty = never pay | used for free-model requests once the free daily allowance is gone |
| `GATEWAY_SPEND_CAP_USD` | 1.0 | most that paid calls may cost per UTC day |
| `GATEWAY_PRICE_IN`, `GATEWAY_PRICE_OUT` | 0 = unknown | $ per 1M tokens, for providers whose `usage` has no `cost` |
| `GATEWAY_FREE_RPM`, `GATEWAY_PAID_RPM` | 16, 30 | requests in any 60 s |
| `GATEWAY_FREE_RESERVE` | 0 | free requests per day to leave unused |
| `GATEWAY_FREE_TIMEOUT_S` | 60 | how long a free model may take to answer, or to send its first stream event |
| `GATEWAY_ATTEMPTS` | 6 | most requests sent for one call, over all models |
| `GATEWAY_BACKOFF_S` | 3 | wait once every model has failed, doubled each time, at most 60 s |
| `GATEWAY_REST_S` | 60 | how long a failing model stays at the end of the queue |
| `GATEWAY_MAX_WAIT_S` | 300 | longest wait for a rate-limit slot |
| `GATEWAY_KEY_REFRESH_S` | 60 | how often `GET /key` is re-read |
| `GATEWAY_CACHE` | record | `off`, `record`, `replay` or `strict` |
| `GATEWAY_DB` | logs/gateway.db | cache and spend ledger |

`GET /v1/gateway/status`:
```json
{"free": {"models": ["…"], "daily": {"used": 5, "limit": 1000, "remaining": 995}, "sent_since_last_read": 2,
          "exhausted": false, "rpm_limit": 16, "in_last_minute": 2, "resting": {"some/model:free": 41}},
 "paid": {"model": null, "rpm_limit": 30, "in_last_minute": 0, "spent_today_usd": 0.0, "cap_usd": 1.0},
 "cache": {"mode": "record", "entries": 12}}
```
`daily` is null when the provider does not report an allowance; `resting` gives the seconds left.

Refusals by the proxy itself are HTTP errors shaped like the provider's, with the reason in
`error.metadata.gateway`: `rate_limit`, `daily_cap`, `spend_cap`, `user_budget` (all 429) or `cache_miss` (504).
A provider that hangs gives 504 `timeout`, one that cannot be reached 502 `unreachable`.

`PROXY_BUDGETS` names a JSON file `{user: {"calls": n, "tokens": n, "usd": n}}`. Every limit is optional, `"*"`
stands for every user who is not listed, `{}` means no limit.

### Dashboard HTTP surface (port `DASHBOARD_PORT`, default 8091)
| Route | Returns |
|---|---|
| `GET /` | the dashboard page |
| `GET /api/calls` | every call, ordered by `ts, id`, without `request`/`response`/`usage`; JSON columns decoded |
| `GET /api/session/<id>` | every call of one session, all columns, JSON decoded |
| `GET /api/budgets` | the content of `PROXY_BUDGETS`; `{}` without one or with `--demo` |

`python3 dashboard/server.py --demo` reads `demo/data/demo.db` instead of `PROXY_LOG_DB`.

### Demo data
- `demo/data/team-day.json`: list of `calls` rows (K-log-schema@1 columns, JSON columns decoded, no `id`).
- `demo/data/demo.db`: the same rows in a K-log-schema@1 file, sessions spread over the 7 days ending
  2026-11-13 (label `"redated": true`). This file is the fixture llm-session-console tests against.
  Recorded 2026-11-13: three runs of the 16 scenarios on the free model, 130 calls, 48 sessions.

### Contracts we depend on
| Contract | Owner | What we rely on |
|---|---|---|
| K-openai-chat@1 | external | request `model`, `messages`, `tools`; response `choices[0].message`, `finish_reason`, `usage` |

## 4. Requirements

### Proxy and log
| Id | Requirement | Acceptance check |
|---|---|---|
| R-001 | The proxy MUST forward every `/v1/...` request to the provider and return the provider's status and body unchanged. | `test_R001_*` |
| R-002 | The proxy MUST send the real key to the provider and never the client's key. | `test_R002_*` |
| R-003 | The proxy MUST remove `X-Agent-*` and `X-Session-Id` headers before forwarding. | `test_R003_*` |
| R-004 | With logging on, the proxy MUST write exactly one `calls` row per request, with every K-log-schema@1 column. | `test_R004_*` |
| R-005 | `user`, `dept`, `agent`, `session` MUST come from the K-agent-headers@1 headers. | `test_R005_*` |
| R-006 | Without `X-Agent-User`, `user` MUST be `key:<key_id>` or `anonymous`; without `X-Agent-Id`, `agent` MUST be the user. | `test_R006_*` |
| R-007 | Without `X-Session-Id`, every turn of one conversation MUST get the same derived `auto-…` session, and a new conversation a different one. | `test_R007_*` |
| R-008 | Every other `X-Agent-*` header MUST be stored in `labels` under its lower-cased suffix. | `test_R008_*` |
| R-009 | `prompt_tokens`, `completion_tokens`, `total_tokens` MUST be copied from the response's `usage`. | `test_R009_*` |
| R-010 | Provider errors MUST reach the client unchanged and be logged with `error`; an unreachable provider MUST give a JSON 502. | `test_R010_*` |
| R-011 | With `PROXY_LOGGING=off` the proxy MUST record nothing. | `test_R011_*` |
| R-012 | A failure to write the log MUST NOT change the reply. | `test_R012_*` |
| R-013 | The real key, the client key (if 12 characters or longer) and any `Bearer <token>` text MUST NOT appear in the log. | `test_R013_*` |
| R-014 | Opening a log written by an older version MUST add the missing columns and keep the old rows. | `test_R014_*` |
| R-015 | A stream MUST reach the client event by event, and MUST be logged, billed and cached as one complete answer (text, tool calls, usage), also when the client hangs up early. | `test_R015_*` |
| R-016 | Every spelling of the chat address (query string, doubled slashes, %-escapes, missing `/v1`) MUST go through the gateway and the budgets. | `test_R016_*` |

### Gateway
| Id | Requirement | Acceptance check |
|---|---|---|
| R-020 | Free-model calls MUST wait for a slot in a sliding 60 s window (`GATEWAY_FREE_RPM`), giving up after `GATEWAY_MAX_WAIT_S`. | `test_R020_*` |
| R-021 | A free-model request MUST try the model asked for, then `GATEWAY_FREE_MODELS` in order. A model that is busy (429, 5xx), hangs or no longer exists MUST be skipped at once and rest at the end of the queue. The account's own per-minute 429 MUST be waited out on the same model, and a request the provider rejects (other 4xx) MUST be returned, not retried. At most `GATEWAY_ATTEMPTS` requests per call. | `test_R021_*` |
| R-022 | The gateway MUST NOT pay for a free-model request unless `GATEWAY_PAID_MODEL` is set. Once the free daily allowance is gone (a per-day 429, or `GET /key` shows none left) such requests MUST move to that model, or be refused with `daily_cap`, until 00:00 UTC. | `test_R022_*` |
| R-023 | Paid calls MUST be refused with `spend_cap` once today's recorded cost reaches `GATEWAY_SPEND_CAP_USD`; streamed calls count like any other. | `test_R023_*` |
| R-024 | Successful replies MUST be cached by request hash; `GATEWAY_CACHE=replay` serves hits, `strict` refuses misses. A hit MUST come back as a stream or a plain answer, whichever this caller asked for. | `test_R024_*` |
| R-025 | `GET /v1/gateway/status` MUST report models, free allowance, spend and cache, and calls MUST record their `route`. | `test_R025_*` |
| R-026 | A user who has reached a daily limit in `PROXY_BUDGETS` MUST be refused with `user_budget`; other users MUST NOT be affected. Usage is counted from `calls`, refusals excluded. | `test_R026_*` |

### Dashboard
| Id | Requirement | Acceptance check |
|---|---|---|
| R-030 | `GET /api/calls` MUST list every call in time order without request/response bodies. | `test_R030_*` |
| R-031 | `GET /api/session/<id>` MUST return that session's calls with bodies decoded. | `test_R031_*` |
| R-032 | The dashboard MUST open the log read-only and show an empty list when there is no log. | `test_R032_*` |
| R-033 | `GET /` MUST serve one page with KPIs, a calls-per-day-by-user chart, a users table, a sessions list and a transcript panel, and nothing outside `dashboard/static/`. | `test_R033_*` |
| R-035 | With a budgets file, the users table MUST show how much of today's budget each user has used; without one it MUST NOT mention budgets. | `test_R035_*` |
| R-034 | Clicking a user filters every panel to that user; clicking a session shows its conversation turn by turn (user, tool calls, tool results, answers). | manual: demo/DEMO.md step 3–4 |

### Demo
| Id | Requirement | Acceptance check |
|---|---|---|
| R-040 | `python3 demo/run.py --offline` MUST run the demo team through the proxy with no API key (fake LLM), producing sessions with tool calls for several users. It MUST start its own proxy on a free port and never use one that is already running, which may forward to the real provider. | `test_R040_*` |
| R-041 | `python3 demo/recording.py load` MUST load the recorded calls into a log once (re-running adds nothing) and `--redate-days N` MUST move whole sessions into the N days ending at `--anchor`, marking them `redated`. | `test_R041_*` |
| R-042 | `demo/data/demo.db` MUST follow K-log-schema@1, cover the four demo users, at least 12 sessions over at least 3 days, with no NULL user or session and no provider key. | `test_R042_*` |
| R-043 | The live generator MUST be able to space LLM calls (`--pace` seconds) to respect a shared rate limit. | `test_R043_*` |
| R-044 | `python3 demo/run.py --live` MUST run the same team against the real provider with `OPENROUTER_API_KEY`. | manual: demo/DEMO.md "Live traffic" |

## 5. Quality bars
| Id | Bar | Check |
|---|---|---|
| R-100 | Everything (proxy, dashboard, demo, tests) MUST run on the Python 3.10+ standard library alone. | `test_R100_*` |
| R-101 | The repo MUST be self-contained: nothing imported from outside its folder. | `test_R100_R101_*` |
| R-102 | Logging adds well under 50 ms per call on a laptop (one SQLite insert under a lock). | manual: compare `duration_ms` with the fake LLM's fixed latency in an offline run |
| R-103 | The proxy listens on 127.0.0.1 by default; exposing it is an explicit choice (`PROXY_HOST`). | manual: `proxy/proxy.py` defaults |

## 6. Out of scope
- Content inspection, blocking, admin actions (llm-proxy-firewall).
- Drill-down console, per-user timelines, 3D views (llm-session-console).
- Authentication of clients; multi-provider routing; log retention policies.
