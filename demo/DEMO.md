# Demo · llm-proxy-log

## Recorded (no key, 1 minute)
```bash
python3 dashboard/server.py --demo        # then open http://127.0.0.1:8091
```
What you should see: 130 calls, 48 sessions, 4 users over 7 days (2026-11-07 to 2026-11-13), about
98k tokens, 1.7 s average latency, no errors, $0 of paid spend. The recording is three real runs of
the demo team on 2026-11-13 (01:37 to 01:46 UTC) through the live proxy against the free model
`nvidia/nemotron-3.5-super-vl:free`; every call has `route = primary`. The sessions were spread over
the week afterwards, keeping their time of day (label `redated: true`), so every call shows around 01:40.

## Offline traffic (no key, fake LLM)
```bash
python3 demo/run.py --offline             # starts a fake LLM and the proxy, runs 16 sessions
python3 dashboard/server.py               # reads logs/proxy.db
python3 proxy/view_log.py                 # the same log in the terminal
```

## Live traffic (proves R-044)
```bash
export OPENROUTER_API_KEY=sk-or-...
python3 demo/run.py --live                # free model, one call every 15 s
python3 demo/run.py --live --pace 4       # how the shipped recording was made (about 3 minutes a run)
```
Or run the proxy yourself and point any client at it:
```bash
python3 proxy/proxy.py &
curl -s http://127.0.0.1:8080/v1/chat/completions -H 'Content-Type: application/json' \
  -H 'X-Agent-User: me' -H 'X-Agent-Dept: research' \
  -d '{"model": "nvidia/nemotron-3.5-super-vl:free", "messages": [{"role": "user", "content": "Say hi"}]}'
```

## Budgets (offline, proves R-026 and R-035)
```bash
echo '{"*": {"tokens": 3000}, "omar": {"calls": 9}, "raj": {}}' > /tmp/budgets.json
export PROXY_BUDGETS=/tmp/budgets.json PROXY_LOG_DB=/tmp/budget-demo.db
python3 demo/run.py --offline             # omar's tenth call is refused; the others go on
python3 dashboard/server.py               # the users table shows how much of today's budget is used
```

## Streaming (live)
```bash
curl -sN http://127.0.0.1:8080/v1/chat/completions -H 'X-Agent-User: me' \
  -d '{"model": "openrouter/free", "stream": true, "messages": [{"role": "user", "content": "Name three trees."}]}'
```
The words arrive one by one, and the log holds one complete answer.

## Five-minute walkthrough
1. Open the dashboard. The tiles at the top count calls, sessions, users and tokens (R-030).
2. "Calls per day, by user": one colour per person; hover a bar for the count (R-033).
3. Click **omar** in the Users table: every panel now shows only Omar's support-bot traffic. Click
   him again to clear the filter (R-034).
4. Click a session with 3+ calls, for example omar's 4-call session on 11-12 ("Lumen Dental wants a
   refund"): the transcript shows Omar's message, the agent's `get_ticket` and `get_policy` calls, the
   tool results, `get_order`, the answer and the follow-up reply, with latency, model, route and
   tokens per call (R-031, R-034).
5. In a terminal: `python3 proxy/view_log.py` lists the same sessions; `python3 proxy/view_log.py
   <session>` prints one conversation.
6. Run `python3 demo/run.py --offline --only 4`, with the dashboard open on
   `logs/proxy.db`: the new sessions appear by themselves.

## The demo cast
Brightleaf Software sells Leafdesk, a help-desk app for small shops. Everything they know is in
`demo/company.json`.

| Person | Dept | Agent | Tools | Typical task |
|---|---|---|---|---|
| Maya Chen | engineering | dev-assistant | `read_file`, `run_tests` | "The export test suite is failing. Run it and tell me why." |
| Omar Haddad | support | support-bot | `get_ticket`, `get_order`, `get_policy` | "Lumen Dental wants a refund in T-322. Are they eligible?" |
| Lena Novak | sales | sales-assistant | `get_lead`, `get_prices` | "Price the Business plan for 120 seats, monthly and annual." |
| Raj Patel | ops | ops-helper | `get_metrics`, `get_incident` | "Give me a status update on INC-19 for the team channel." |
