# llm-proxy-log

**See what your AI agents ask the LLM, who they ask it for, and what it costs.** Point your agents at this
small proxy instead of the provider, and every call becomes one row in a SQLite file.

<p align="center"><img src="explainers/readme-flow.svg" alt="Four agents call the LLM through one proxy. The proxy checks who is asking, their daily budget and which free model is up, adds the only real API key, and writes every call as one row: time, user, question, tokens, milliseconds, cost." width="100%"></p>

- **One line to change.** Agents keep their OpenAI-compatible SDK and get a new base URL. The provider key lives
  only in the proxy.
- **Every call, per person.** User, department, agent, session, full request and answer, tokens, latency, cost.
- **Free models first.** It works through a list of free models, skips the ones that are busy or hanging, and
  never pays unless you name a paid model.
- **Budgets per user.** Limit calls, tokens or dollars per day, so one runaway agent cannot use up everybody's share.
- **Streaming works.** Answers pass through as they arrive and are logged as one complete answer.
- **Nothing to install.** Python 3.10+ and its standard library, including the dashboard and the demo.

## Try it in 60 seconds, no API key

```bash
git clone https://github.com/claudiucalomfirescu/llm-proxy-log && cd llm-proxy-log
python3 dashboard/server.py --demo        # open http://127.0.0.1:8091
```

You get a recorded week of a four-person team: 130 real calls to a free model in 48 conversations. Click a person to
filter, or a session to read it turn by turn.

<p align="center"><img src="explainers/dashboard.png" alt="The dashboard: totals, calls per day by user, a table of users, a list of sessions, and the selected conversation with its tool calls." width="100%"></p>

To make fresh traffic, still without a key, let a small stand-in for the LLM answer the demo team:

```bash
python3 demo/run.py --offline
python3 dashboard/server.py               # reads logs/proxy.db
```

More: [guided demo](demo/DEMO.md) · [55-second video](explainers/proxy-log-explainer.mp4) ·
an animated explainer, `explainers/index.html`, to open in your browser

## Use it with your own agents

```bash
export OPENROUTER_API_KEY=sk-or-...       # another OpenAI-compatible provider: also set UPSTREAM_BASE_URL
python3 proxy/proxy.py                    # http://127.0.0.1:8080/v1
```

```python
from openai import OpenAI

client = OpenAI(base_url="http://127.0.0.1:8080/v1", api_key="dummy",
                default_headers={"X-Agent-User": "omar", "X-Agent-Dept": "support",
                                 "X-Agent-Id": "support-bot", "X-Session-Id": "ticket-311"})
```

Every header is optional. Without them, calls are grouped by a hash of the client's key and by conversation. The
proxy removes them before the request leaves your machine.

Then read the log with the dashboard, with `python3 proxy/view_log.py`, or with plain SQL:

```bash
sqlite3 logs/proxy.db "SELECT user, COUNT(*), SUM(total_tokens), SUM(cost_usd) FROM calls GROUP BY user"
```

### Choose the models, and whether to pay

```bash
export GATEWAY_FREE_MODELS="nvidia/nemotron-3.5-super-vl:free,openrouter/free"   # tried in this order
export GATEWAY_PAID_MODEL="z-ai/glm-5.3-flash"   # only after the free daily allowance is used up; default: none
export GATEWAY_SPEND_CAP_USD=1                   # most that paid calls may cost per day
```

The model your agent asks for is always tried first. If it is a paid one, the agent gets it, up to the spend cap.
All settings are listed at the top of [`proxy/gateway.py`](proxy/gateway.py), and
`GET /v1/gateway/status` shows the free allowance, spend and resting models.

### Set budgets per user

```bash
echo '{"*": {"tokens": 50000}, "omar": {"calls": 200, "usd": 0.25}, "raj": {}}' > budgets.json
PROXY_BUDGETS=budgets.json python3 proxy/proxy.py
PROXY_BUDGETS=budgets.json python3 dashboard/server.py    # shows how much of today's budget is used
```

`*` is everyone who is not listed, and `{}` means no limit. A user over budget gets a 429 that says so. Agents say
themselves whom they work for, so budgets stop accidents, not a determined cheat.

## How it works

| File | Job |
|---|---|
| [`proxy/proxy.py`](proxy/proxy.py) | receives each call, works out who is asking, swaps the key, writes the row |
| [`proxy/gateway.py`](proxy/gateway.py) | picks the model, keeps to the rate limit and spend cap, caches answers for replay |
| [`proxy/budget.py`](proxy/budget.py) | daily limits per user |
| [`proxy/sse.py`](proxy/sse.py) | turns a streamed answer into one complete answer, and back |
| [`proxy/logstore.py`](proxy/logstore.py) | the SQLite file |
| [`dashboard/`](dashboard/) | reads that file, never writes to it |

Real keys and bearer tokens are blanked out before anything is stored, but the log does hold your prompts and answers:
treat `logs/proxy.db` as private. The proxy listens only on your own machine unless you set
`PROXY_HOST`.

```bash
python3 -W ignore -m unittest discover -s tests     # about 10 seconds, no network
```

## Rebuild it from the blueprint

Code ages with the model that wrote it, so this repo also ships what the code was made from. [`blueprint/`](blueprint/)
holds the [goal](blueprint/GOAL.md), the [specification](blueprint/SPEC.md) with numbered requirements, the
[architecture](blueprint/ARCHITECTURE.md), the [decisions](blueprint/DECISIONS.md), the [roadmap](blueprint/ROADMAP.md)
and the [prompts](blueprint/PROMPTS.md) that built it. Give the folder and the P-REBUILD prompt to a coding model to get
the project again, in any language; the tests name the requirement they prove. The method is
[Prax Systems](https://github.com/claudiucalomfirescu/prax-systems).

## Related projects

- [llm-proxy-firewall](https://github.com/claudiucalomfirescu/llm-proxy-firewall): this proxy plus a firewall that can block a conversation.
- [llm-session-console](https://github.com/claudiucalomfirescu/llm-session-console): a richer viewer for the same log.
- [vxc-motors-sim](https://github.com/claudiucalomfirescu/vxc-motors-sim): a car dealership run by AI employees who all talk through this proxy.

Licence: [Apache 2.0](LICENSE).
