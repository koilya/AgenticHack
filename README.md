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

**Giver tab.** Choose giver **Marisol Varga-Lind**. Then, in *Incoming ask (demo)*, send an ask from each nonprofit below:

| Case | Nonprofit | What you should see |
|---|---|---|
| A | Coastal Wildfire Relief Fund | Paid by your agent, marked *autonomous* |
| B | Tri-County Food Bank Network | Needs you, *slightly over*; click **Approve and pay** |
| B2 | Harbor Flood Response Alliance | Declined quietly (only the count goes up) |
| C | Coastal Wildfire Releif Fund (fake) | Blocked, with the charity check findings |
| D | Riverside Youth Orchestra | Declined quietly |
| D2 | Open Door Housing Trust | Needs you, *new interest* |

**Nonprofit tab.** Choose a nonprofit to see its top public prospects. Each reason shows its source record. Click **Draft outreach text** for a letter.

**Ledger tab.** Every decision, approval and payment is listed here. Click **Verify chain** to check that no entry was edited.

## Tests and checks

```sh
uv run ruff format .
uv run ruff check .
uv run pytest
```

The tests need no network. `tests/test_app.py` clicks through cases A to D2 in the real app.

## Optional integrations

These are off by default. Each one has a switch in `.env` and falls back to the offline path if it fails:

| Setting | Purpose | Install |
|---|---|---|
| `LLM_MODE=live` | Outreach letters from Claude (needs `ANTHROPIC_API_KEY`) | `uv sync --extra llm` |
| `LIVE_SEARCH=on` | Web scam warnings via You.com (stage S1) | `uv sync --extra search` |
| `STORE=mongo` | MongoDB instead of JSON files (stage S2) | `uv sync --extra mongo` |
| `PROSPECT_ENGINE=cognee` | Graph-based prospect matching (stage S3) | `uv sync --extra graph` |

Stages S1 to S3 are not built yet.
