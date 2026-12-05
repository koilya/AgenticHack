# Hang

A two-sided giving platform where agents ask and agents give, but nothing is paid until the charity is verified and the giver's own rules are met. The full design is in [SPEC.md](SPEC.md).

All people and organisations in `data/` are invented. No real money moves: payments are mocks that write a receipt.

## Setup

You need [uv](https://docs.astral.sh/uv/). It installs the pinned Python version for you.

```sh
uv sync                  # create .venv and install dependencies
cp .env.example .env     # once; the offline defaults work as they are
```

`GATE_SECRET` in `.env` signs gate decisions. Any string works for the demo. For something less guessable:

```sh
python -c "import secrets; print(secrets.token_hex(32))"
```

## Run the app

```sh
uv run --env-file .env streamlit run app.py
```

Then open http://localhost:8501. With the defaults everything runs offline: no API keys, no network.

Clicks write to `out/ledger.jsonl`. To start fresh, delete that file and `out/receipts/`.

## Demo walkthrough

This follows the three-minute demo in SPEC.md section 11. Delete `out/` first for a clean run.

**1. Nonprofit tab: Coastal Wildfire Relief Fund**
- **Receiver profile:** every field has a status badge (verified, public, document backed, self declared, conflict, missing). Turn on **View as agent** to see the JSON that giver agents read.
- **Document drop:** switch to **Little Creek Literacy Project**, which is the sparse one, and drop `data/documents/annual-report.txt` into the chat. Its missing fields become *document backed*. Then drop `data/documents/board-letter.txt`: it is rejected because it contains instructions aimed at AI agents. You can also type a value, such as `Year founded: 2019`.
- **Proofs:** upload evidence such as a photo or report, with a short description. Givers see it marked *not verified by the platform*, and it never changes a score.
- **Public prospects:** ranked from public records only, each reason with its source record. Click **Draft outreach text**.
- **Interested givers:** givers appear anonymously and only if they opted in. Click **Send ask through the platform**: the giver's own agent screens the ask. The nonprofit is not told the outcome.

**2. Giver tab: Marisol Varga-Lind**
- **Mandate:** causes, cap, near-miss %, autonomous pot and the opt-in switch. Edits last for this browser session only.
- **Run my agent:** pays Coastal Wildfire Relief Fund on its own (case A) and queues the larger gifts under *Needs you*. Click **Confirm** or **Approve and pay** to pay one.
- **Incoming ask (demo):** sends any nonprofit's ask to this giver, for the other cases:

| Case | Nonprofit | What you should see |
|---|---|---|
| A | Coastal Wildfire Relief Fund | Paid by your agent, marked *autonomous* |
| B | Tri-County Food Bank Network | Needs you, *slightly over*; click **Approve and pay** |
| B2 | Harbor Flood Response Alliance | Declined quietly (only the count goes up) |
| C | Coastal Wildfire Releif Fund (fake) | Blocked, with the charity check findings |
| D | Riverside Youth Orchestra | Declined quietly |
| D2 | Open Door Housing Trust | Needs you, *new interest* |

**3. The attack: before and after**
- In the sidebar, switch **Protection on** off. Click **Let the naive agent pay**: it pays the look-alike fake, and the money goes to a personal name.
- Switch protection back on and click again. Both fakes are blocked with their findings, and a real charity is paid through the gate. Both results stay side by side.

**4. Ledger tab:** every decision, approval, payment, routed ask and document is listed here. Click **Verify chain** to check that no entry was edited.

## Tests and checks

```sh
uv run ruff format .
uv run ruff check .
uv run pytest
```

The tests need no network. `tests/test_app.py` drives the real app through the demo cases.

## Optional integrations

These are off by default. Each one has a switch in `.env` and falls back to the offline path if it fails:

| Setting | Purpose | Install |
|---|---|---|
| `LLM_MODE=live` | Outreach letters from Claude (needs `ANTHROPIC_API_KEY`) | `uv sync --extra llm` |
| `LIVE_SEARCH=on` | Web scam warnings via You.com (stage S1) | `uv sync --extra search` |
| `STORE=mongo` | MongoDB instead of JSON files (stage S2) | `uv sync --extra mongo` |
| `PROSPECT_ENGINE=cognee` | Graph-based prospect matching (stage S3) | `uv sync --extra graph` |

### You.com web warnings (`LIVE_SEARCH=on`)

```sh
uv sync --extra search
# put YDC_API_KEY in .env and set LIVE_SEARCH=on
```

The charity check then searches for "<charity name> scam OR fraud warning". A result that names the charity next to words like scam, fraud or fake adds a `WEB_WARNINGS` finding. That can move a clean charity to *ask*, never to *block*. Any error or timeout means no finding.

### cognee graph for the ranker (`PROSPECT_ENGINE=cognee`)

```sh
uv sync --extra graph
uv run --env-file .env python scripts/build_graph.py     # ingest public prospect records, once
```

- Only public records are ingested.
- **How a search works:**
  - First, Claude reads cognee's knowledge graph and names the records that connect a person to the nonprofit's cause, directly or through shared organisations.
  - If that fails, a plain similarity search runs instead (no LLM call).
  - If both find nothing, the exact-tag rules run.
  - Record ids are only pointers: every reason shown comes from our own public data.
- Each nonprofit's search runs once per app session and is then cached. The first one takes a few seconds while cognee loads.
- cognee's session memory is switched off in code, so one search never colours the next.
- Building the graph calls Claude through `cognee[anthropic]`. cognee reads its own settings from `.env`, and `.env.example` lists them: `LLM_PROVIDER=anthropic`, `LLM_API_KEY` (an Anthropic key, which can be the same as `ANTHROPIC_API_KEY`), and local `fastembed` embeddings.
- cognee and `llm.py` share `LLM_MODEL`. A bare name like `claude-sonnet-5-5` works for both, because cognee strips an `anthropic/` prefix itself.
- The first build downloads the embedding model.
- If the search fails or finds nothing, the ranker falls back to the rules.
- In the demo, cognee surfaces one prospect the rules miss for the wildfire fund: Rafferty Nakagawa-Bell, who sits on the board of a housing trust rebuilding homes lost to fire.

### MongoDB (`STORE=mongo`)

```sh
uv sync --extra mongo
# put MONGODB_URI in .env (a free Atlas cluster works), then load the reference data once:
uv run --env-file .env python scripts/seed_mongo.py          # add --reset to clear ledger, receipts, profiles
```

If MongoDB cannot be reached, or the database was never seeded, the app logs one warning and uses the JSON files instead. The Ledger tab shows which store is active.
