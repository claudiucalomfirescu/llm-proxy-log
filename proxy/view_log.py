"""Read the proxy log in a terminal.

    python3 proxy/view_log.py              list the sessions
    python3 proxy/view_log.py <session>    one conversation, call by call

Reads PROXY_LOG_DB (default: logs/proxy.db) without changing it.
"""
import json
import os
import sqlite3
import sys

LOG_DB = os.environ.get("PROXY_LOG_DB", "logs/proxy.db")


def short(value, n=300):
    text = " ".join(str(value).split())
    return text if len(text) <= n else text[:n] + "..."


def list_sessions(db):
    print(f"{'session':18} {'user':10} {'agent':16} {'calls':>5} {'errors':>6} {'tokens':>7}  started")
    for r in db.execute("SELECT session, user, agent, COUNT(*) calls, SUM(error IS NOT NULL) errors, "
                        "COALESCE(SUM(total_tokens), 0) tokens, MIN(ts) started FROM calls GROUP BY session ORDER BY started"):
        print(f"{r['session'] or '-':18} {r['user'] or '-':10} {r['agent'] or '-':16} {r['calls']:>5} {r['errors']:>6} "
              f"{r['tokens']:>7}  {r['started']}")


def show_session(db, session):
    rows = db.execute("SELECT * FROM calls WHERE session = ? ORDER BY id", (session,)).fetchall()
    if not rows:
        sys.exit(f"no session {session!r}; run without arguments for the list")
    print(f"session {session}  user={rows[0]['user']}  agent={rows[0]['agent']}")
    seen = 0   # messages already printed: every request repeats the conversation so far
    for n, r in enumerate(rows, 1):
        print(f"\n--- call {n}  {r['ts']}  {r['duration_ms']} ms  {r['upstream_model'] or r['model']}  "
              f"route={r['route']}  status={r['status']}  tokens={r['total_tokens']}")
        messages = json.loads(r["request"] or "{}").get("messages") or []
        for m in messages[seen:]:
            if m["role"] != "assistant" or n == 1:
                print(f"  [{m['role']}] {short(m.get('content'))}")
        seen = len(messages)
        if r["error"]:
            print(f"  ERROR {short(r['error'])}")
            continue
        answer = (json.loads(r["response"]).get("choices") or [{}])[0].get("message") or {}
        if answer.get("content"):
            print(f"  [assistant] {short(answer['content'])}")
        for call in answer.get("tool_calls") or []:
            print(f"  [tool call] {call['function']['name']}({call['function']['arguments']})")


if __name__ == "__main__":
    if not os.path.exists(LOG_DB):
        sys.exit(f"no log at {LOG_DB}")
    con = sqlite3.connect(f"file:{LOG_DB}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    show_session(con, sys.argv[1]) if len(sys.argv) > 1 else list_sessions(con)
