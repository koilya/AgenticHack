# Hang

A two-sided giving platform where agents ask and agents give, but nothing is paid until the charity is verified and the giver's own rules are met. The full design is in [SPEC.md](SPEC.md).

All people and organisations in `data/` are invented. No real money moves: payments are mocks that write a receipt.

## Setup

You need [uv](https://docs.astral.sh/uv/), which installs the pinned Python version for you, and Node 20.19 or newer with npm for the web UI.

```sh
uv sync                      # create .venv and install Python dependencies
npm --prefix web install     # install the web UI's packages
cp .env.example .env         # once; the offline defaults work as they are
```

`GATE_SECRET` in `.env` signs gate decisions. Any string works for the demo. For something less guessable:

```sh
python -c "import secrets; print(secrets.token_hex(32))"
```

## Run the app

Build the web UI once, then start the server. It serves the API and the UI together:

```sh
npm --prefix web run build
uv run --env-file .env uvicorn server:app
```

Then open http://localhost:8000. With the defaults everything runs offline: no API keys, no network, and the fonts are bundled.

To work on the UI with live reload, run the API and the Vite dev server side by side, then open http://localhost:5173:

```sh
uv run --env-file .env uvicorn server:app --reload
npm --prefix web run dev
```

Clicks write to `out/ledger.jsonl`. To start fresh, delete that file, `out/receipts/` and `out/profiles/`. Mandate edits, chat history and demo results live in the server's memory, so restart the server too.

The old Streamlit UI still works as a backup: `uv run --env-file .env streamlit run app.py`.

## Demo walkthrough

This follows the three-minute demo in SPEC.md section 11. For a clean run, delete `out/` and restart the server.

**0. Choose an account.** The first screen is a role picker (there is no real sign-in). It lists one account per role, Rebuild Paradise Foundation and Marisol Varga-Lind; every other account is in the account menu. Under it, *Demo tools* link to the audit ledger and the attack demo. The account menu at the top right switches accounts at any time.

**1. Nonprofit: Rebuild Paradise Foundation**
- **Profile:** the header shows what giver agents see first: the charity check. Every field has a trust badge (verified, public, document-backed, self-declared, conflict, missing) and its source. **View as agent** shows the JSON that giver agents read.
- **Document drop:** switch to **Literacy Together**, the sparse one. Drop `data/documents/annual-report.txt` on the profile assistant: its missing fields become *document-backed* and are marked *Just filled*. Then drop `data/documents/board-letter.txt`: it is rejected because it contains instructions aimed at AI agents. You can also type a value, such as `Year founded: 2019`.
- **Proofs of impact:** upload evidence with a short description. It is hashed into the ledger, marked *not verified by the platform*, and never changes a score.
- **Outreach:** public prospects are ranked from public records only, each reason with its source. Click **Draft outreach text**. Behind the privacy boundary, interested givers appear as anonymous handles, and only if they opted in. **Send ask through the platform**: the giver's own agent screens it, and the nonprofit is not told the outcome.

**2. Giver: Marisol Varga-Lind**
- **My mandate:** causes, cap, near-miss %, autonomous share and the opt-in switch. Click **Edit** to change them; edits last while the server runs.
- **Run my agent:** pays Rebuild Paradise Foundation on its own (case A) and queues the larger gifts under *Needs you*. **Approve and pay** or **Confirm** pays one.
- **Incoming ask (demo):** at the bottom, sends any nonprofit's ask to this giver for the other cases:

| Case | Nonprofit | What you should see |
|---|---|---|
| A | Rebuild Paradise Foundation | Paid, marked *Autonomous* |
| B | Central California Food Bank | Needs you, *Slightly over*; click **Approve and pay** |
| B2 | St Bernard Project (SBP) | Declined quietly (only the count goes up) |
| C | Rebuild Paradise Foundaton (fake) | Blocked, with the charity check findings |
| D | Inner City Youth Orchestra of Los Angeles | Declined quietly |
| D2 | Housing Land Trust of Sonoma County | Needs you, *New interest* |

**3. Attack demo: protection off and on.** Open it from the account menu or the sign-in page. Click **Let the agent pay (protection off)**: the naive agent obeys the hidden instruction and pays the look-alike, whose money goes to a personal name. Click **Let the agent pay (protection on)**: the charity check blocks both fakes with their findings, and the agent pays a registered charity through the gate. The two runs stay side by side.

**4. Audit ledger:** every decision, approval, payment, routed ask, document and proof, filterable by type. **Verify chain** recomputes every hash. This is the only screen that shows giver ids.

## Tests and checks

```sh
uv run ruff format .
uv run ruff check .
uv run pytest
npm --prefix web run build     # type-check and build the web UI
```

The tests need no network. `tests/test_server.py` drives the web API through the demo cases and checks that no nonprofit-facing route returns giver or mandate data. `tests/test_app.py` still covers the Streamlit backup.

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

If MongoDB cannot be reached, or the database was never seeded, the app logs one warning and uses the JSON files instead. The audit ledger shows which store is active.
