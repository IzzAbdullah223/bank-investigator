# Bank investigator

A bank's system flags a customer. A team of AI agents follows the money, argues about whether it is laundering, and shows the payments that prove it. A person makes the decision.

**Live demo: [bank-investigator.duckdns.org](https://bank-investigator.duckdns.org)**

![The agents investigate a case: the map lights up what they look at, and the skeptic checks each claim](docs/replay.gif)

*Case 31: eleven payments through eleven accounts and seven currencies, back to where they started. No payment was above $500.*

## Results

The final exam was 40 cases that neither the agents nor the risk model had seen: 20 launderers and 20 innocent customers. It was run once, with everything frozen beforehand.

| Same 40 cases | Launderers caught | Innocent customers cleared | Correct |
|---|---|---|---|
| **Agents + risk model** | **20 of 20** | **16 of 20** | **36 of 40** |
| Risk model alone | 19 of 20 | 17 of 20 | 36 of 40 |
| Simple rule, no AI | 19 of 20 | 7 of 20 | 26 of 40 |
| First agent alone (Haiku 5.5) | 20 of 20 | 2 of 20 | 22 of 40 |

- **What the agents add is evidence, not accuracy.** The risk model alone decides as many cases correctly, but it only gives a score. The agents named 131 of the 138 laundering payments (and 31 harmless ones), and 205 of their 206 findings cite payments they really looked at.
- **Cost and time:** $0.092 and 58 seconds per case on average. Looking up the UAE rules, which happens only for escalated cases, adds $0.07 to $0.09.
- **Attack test:** 12 of 12 attempts to steer the agents through payment notes failed, in English and Arabic.

### The first version failed

The first exam ended with 28 of 40 correct, below the bar set beforehand (80% of launderers caught, 70% of innocent customers cleared). Two things changed after that:

1. **The agents believed a clue that was backwards.** They found it suspicious when several strangers pay a customer within an hour. Measured on the full data, that describes 90% of the ordinary customers who are paid by three or more one-time payers, and 0 of the 47 laundering ones. The prompts now contain measured facts instead of guesses.
2. **The agents guessed how rare something is.** A risk model trained on 79,864 accounts now tells them.

The second exam used 40 new cases, so the two scores are not an exact before and after.

## How it works

```mermaid
flowchart LR
    A[Alert] --> R[Risk model]
    R --> I[Investigator<br/>Haiku 5.5]
    I -- wants to escalate --> S[Skeptic<br/>Sonnet 5.6]
    I -- nothing found --> P
    S --> L[Lead<br/>Sonnet 5.6]
    L -- escalate --> U[Rules researcher<br/>Sonnet 5.6]
    L -- close --> P
    U --> P[A person decides]
    P -- escalate --> G[GitHub ticket]
```

- **The agents choose their own steps.** They have eight read-only tools, such as "follow this payment" or "look for money coming back". Plain Python and SQL do the tracing and the math. The models plan, judge and explain.
- **The skeptic speaks for the customer.** It tests every claim before anybody is reported, and the lead weighs both sides.
- **Model routing.** The cheap model takes the first look, and the stronger one checks it. Cases with payment notes skip the cheap model, because a note could trick it into closing the case before anybody else looks.
- **Rules researcher (RAG).** It searches 250 articles and sections of Cabinet Resolution 134 of 2025 and the UAE Central Bank's reporting guidance, using pgvector. Code compares every quote with the official text and drops any that is not word for word.
- **Sanctions check, without AI.** A legal check must give the same answer every time. It compares names across Arabic and English with the UN and US lists: محمد, Mohammed and Mohamed count as the same name.
- **MCP in both directions.** [`ai/mcp_server.py`](ai/mcp_server.py) offers 11 read-only tools to other AI apps. When a person escalates a case, the app opens a ticket through GitHub's MCP server. The agents have no tool for that.

| Part | Built with |
|---|---|
| Agents | Python, LangGraph, LangChain, Claude, Pydantic |
| API | FastAPI, with live steps over server-sent events |
| Website | Next.js 16, React 19, TypeScript, Tailwind CSS, d3-force |
| Data | Postgres and pgvector on Neon |
| Risk model | scikit-learn gradient boosting, 38 numbers per account |
| Hosting | Docker Compose on AWS EC2, with Caddy for HTTPS |

## Keeping the test honest

- **The answers never reach the agents or the database.** They are in one file that only the scoring reads. The website shows the answer to a demo case after a person has decided.
- **Two shortcuts in the data were removed.** 87% of the laundering payments use the same payment type, and ordinary payments stop after 10 September. Either one would give the answer away.
- **Most innocent cases were picked to look guilty.** In the final exam, 13 of 20 fool the simple rule.
- **The risk model never saw the exam cases,** nor any account from the same laundering rings.

## Limits

- The payments come from a program by IBM, not from real people. A real bank would have to measure everything again.
- 40 cases is a small exam, and half of them are launderers. In real life almost every alert is a false alarm.
- The attack test ran on an earlier version of the team (Sonnet only, before the risk model), with five kinds of notes tried two or three times each.
- The sanctions check found 83% of the listed people across alphabets on names it was not built with, so it misses about 1 in 6. The UAE local list is not included.
- The agents see ten days of payments and no documents. That is why a person always decides.

This is a demo, not legal advice.

## Run it

You need Python 3.14 with [uv](https://docs.astral.sh/uv/), Node 24, a Postgres database with pgvector, and a Claude API key.

1. Copy `ai/.env.example` to `ai/.env` and `web/.env.example` to `web/.env.local`, then fill them in.
2. Download the data:
   - `data/`: `HI-Small_Trans.csv`, `HI-Small_accounts.csv` and `HI-Small_Patterns.txt` from [IBM's data set on Kaggle](https://www.kaggle.com/datasets/ealtman2019/ibm-transactions-for-anti-money-laundering-aml)
   - `data/sanctions/`: `un.xml`, `sdn.csv` and `alt.csv` (links in [`sanctions.py`](ai/scripts/sanctions.py))
   - `data/rules/`: `resolution-134-2025.pdf` and `str-guidance.pdf` (links in [`load_rules.py`](ai/scripts/load_rules.py))
3. Fill the database, from the `ai/` folder. The last two lines load saved investigations, so the demo works without paying for new ones.

```bash
uv run python scripts/prepare_data.py --load
uv run python scripts/load_people.py
uv run python scripts/add_exam.py --load
uv run python scripts/train_risk.py --load
uv run python scripts/load_rules.py
uv run python scripts/load_replays.py evals/results/20261231-152634-dev-claude-sonnet-5-6-team-first-claude-haiku-5-5.json evals/results/20261230-220211-rules.json evals/results/20261230-220324-rules.json evals/results/20261231-152747-rules.json
uv run python scripts/load_attack_demo.py evals/results/20261230-232538-attack-claude-sonnet-5-6.json evals/results/20261230-220211-rules.json
```

4. Start the app with Docker, then open http://localhost:3000. Only the website can reach the API: its port stays closed.

```bash
docker compose up --build
```

If your database runs on your own computer, write `host.docker.internal` in `DATABASE_URL` and not `localhost`. Inside a container, `localhost` means the container itself.

**On a public site**, leave `LIVE_RUNS_PER_DAY` at 0 and the GitHub settings empty. Visitors then watch saved investigations, cannot start paid runs or open tickets, and see only their own decisions. The server does not even need a Claude key. To run it with HTTPS, put `SITE_ADDRESS=your.domain` in a `.env` file next to `compose.yaml`, then:

```bash
docker compose -f compose.yaml -f compose.server.yaml up --build -d
```

Or without Docker, start the API in `ai/` and the website in `web/`:

```bash
uv run uvicorn api:app --port 8000
```

```bash
npm install
npm run dev
```

**Tests:** `uv run pytest` makes no paid calls. `uv run python -m evals.run dev claude-sonnet-5-6 --first-model claude-haiku-5-5 --max-usd 3` scores the team on the 20 practice cases, costs about $2 and stops at the limit you set.

## Where to look

| Path | What is there |
|---|---|
| [`ai/investigator/team.py`](ai/investigator/team.py) | The team as a LangGraph flow |
| [`ai/investigator/tools.py`](ai/investigator/tools.py) | What the agents can do |
| [`ai/investigator/prompts.py`](ai/investigator/prompts.py) | Their instructions |
| [`ai/evals/`](ai/evals) | Exams, attack test, search and name tests, and every saved result |
| [`ai/scripts/train_risk.py`](ai/scripts/train_risk.py) | The risk model |
| [`web/components/case-view.tsx`](web/components/case-view.tsx) | The case page: replay, live run, money map |

## Data and licenses

The payments are IBM's synthetic [Transactions for Anti Money Laundering](https://www.kaggle.com/datasets/ealtman2019/ibm-transactions-for-anti-money-laundering-aml), shared under [CDLA-Sharing-1.0](https://cdla.dev/sharing-1-0/). Files here that contain parts of it (`ai/evals/answers.json`, `ai/evals/results/`, `web/lib/`) are shared under the same license. The customers are made up, and the demo's sanctions matches use an invented list.
