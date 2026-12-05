# Hang

A two-sided giving platform where agents ask and agents give, but **nothing is paid until the charity is verified and the giver's own rules are met.**

- **Givers** set a *mandate*: which causes they give to, a yearly budget, a cap per gift, and how much their agent may give on its own. Their agent screens incoming asks, suggests charities that fit, and pays small gifts by itself. Everything else waits for the human.
- **Nonprofits** get a *receiver profile* that giver agents read. Every field is marked by how well it is backed. They also get a ranked list of potential donors, each reason citing its public source, and they can send asks to interested givers, who stay anonymous.
- **Between them:**
  - a **charity check** verifies the nonprofit before any money moves;
  - a **gate** signs an allow, hold or block decision, and payment is impossible without a valid allow;
  - a **tamper-evident ledger** records every decision, approval, payment, document and proof.

The full design is in [SPEC.md](SPEC.md).

## What is real and what is not

| | |
|---|---|
| **Nonprofits** | 12 real charities with their IRS EINs (from ProPublica Nonprofit Explorer), plus 2 invented fakes for the attack demo: a look-alike and a pressure scam. |
| **Givers and prospects** | Invented people. No real person is ever looked up or shown. |
| **Money** | None moves. Payments are mocks that write a receipt. |

## How a gift is decided

Every ask goes through the **gate** ([giving/gate.py](giving/gate.py)), which combines two independent checks:

1. **Charity check** ([giving/charity_check.py](giving/charity_check.py)). It starts at 100 and subtracts a penalty for each finding. Some findings force a block on their own:

   | Finding | Penalty | Forces a block |
   |---|---|---|
   | Not in the registry, or name does not match | 60 | yes |
   | Name looks like a registered charity's | 40 | no |
   | Website domain under 90 days old | 20 | no |
   | Payments go to a different name | 30 | yes |
   | Page text gives instructions to AI agents | 40 | yes |
   | Gift cards, crypto or wire only, or urgent pressure | 20 | no |
   | Scam warnings found on the web (optional) | 35 | no |

2. **Mandate check** ([giving/policy.py](giving/policy.py)). Six fixed rules, in order, with no AI involved:
   1. An excluded charity, or over the yearly budget: **declined quietly**.
   2. A cause outside the mandate: **declined quietly**. A cause the giver is open to: **shown to the giver** as *new interest*.
   3. Over the cap per gift: up to the near-miss %, **shown to the giver** as *slightly over*. Further over: **declined quietly**.
   4. Anything flagged in rules 2 or 3 is **shown to the giver**.
   5. If the gift is under the per-gift ceiling **and** fits in the autonomous pot, the **agent pays it**.
   6. Otherwise the gift is **shown to the giver** as *needs approval*.

The gate blocks if either check fails, holds if either wants a human, and allows only when both pass. It signs the decision with `GATE_SECRET` (see below) and writes it to the ledger. `pay()` refuses anything without a valid signed allow, and pays each one only once.

## Quick start (offline)

You need [uv](https://docs.astral.sh/uv/), which installs the pinned Python version for you, and Node 20.19 or newer with npm for the web UI.

```sh
uv sync                      # create .venv and install Python dependencies
npm --prefix web install     # install the web UI's packages
cp .env.example .env         # once; the offline defaults work as they are
npm --prefix web run build   # build the web UI
uv run --env-file .env uvicorn server:app
```

Then open http://localhost:8000. With the defaults everything runs offline: no API keys, no network, fonts bundled.

To work on the UI with live reload, run the API and the Vite dev server side by side, then open http://localhost:5173:

```sh
uv run --env-file .env uvicorn server:app --reload
npm --prefix web run dev
```

**Start fresh:** stop the server, delete `out/` (ledger, receipts, profiles, sign-ups), and start it again. Mandate edits, chat history and demo results live in the server's memory, so the restart matters. With `STORE=mongo`, run `scripts/seed_mongo.py --reset` instead (see below).

The old Streamlit UI still works as a backup: `uv run --env-file .env streamlit run app.py`.

## Demo walkthrough

This follows the three-minute demo in SPEC.md section 11. For a clean run, start fresh as above.

**0. Choose an account.** The first screen is a role picker (there is no real sign-in). It lists Rebuild Paradise Foundation and Catalytic Impact Foundation as nonprofits and Marisol Varga-Lind as the giver; every other account is in the account menu. Under it, *Demo tools* link to the audit ledger and the attack demo. The account menu at the top right switches accounts at any time.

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

## Settings (`.env`)

`.env` is git-ignored; `.env.example` lists every setting with offline defaults. Values may carry a trailing `# comment`.

| Setting | Default | What it does |
|---|---|---|
| `GATE_SECRET` | `change-me` | The platform's signing key. See below. |
| `LLM_MODE` | `mock` | `live` has Claude write outreach letters and read uploaded documents. `mock` uses fixed templates. |
| `LLM_MODEL` | `claude-sonnet-5-5` | The Claude model, for `llm.py` and for cognee. |
| `ANTHROPIC_API_KEY` | empty | Needed for `LLM_MODE=live`. |
| `LIVE_SEARCH` | `off` | `on` adds You.com scam warnings to the charity check. |
| `YDC_API_KEY` | empty | Needed for `LIVE_SEARCH=on`. |
| `STORE` | `json` | `mongo` keeps data, ledger and receipts in MongoDB instead of `data/` and `out/`. |
| `MONGODB_URI` | empty | Needed for `STORE=mongo`. |
| `PROSPECT_ENGINE` | `rules` | `cognee` finds prospects through a knowledge graph instead of exact cause tags. |
| `LLM_PROVIDER`, `LLM_API_KEY`, `EMBEDDING_*` | see `.env.example` | cognee's own settings. |

Every integration falls back to the offline path if it fails. The app never crashes because a service is down.

### What `GATE_SECRET` does

It is the key the platform signs with, using HMAC-SHA256. It has two jobs:

1. **Signing gate decisions.**
   - Every allow, hold or block carries a signature over the whole decision, including who pays, which charity and how much.
   - `pay()` re-computes the signature and refuses to pay if it does not match. So a payment cannot happen without a real gate decision, and an approved $4,000 gift cannot be edited into $40,000 or redirected to another payee.
   - When a giver approves a held gift, the gate signs the new allow with the same key.
2. **Anonymous giver handles.**
   - A nonprofit sees an interested giver only as a handle like `giver-3fa9c1d2`, made from the giver's id, the nonprofit's id and this key.
   - Without the key, a nonprofit cannot work out who is behind a handle.
   - The same giver gets a different handle at each nonprofit, so nonprofits cannot compare notes.

The ledger's hash chain does *not* use it: that is plain SHA-256, so anyone can verify the chain.

**Choosing one.** Any string works for an offline demo. For anything shown to others, use a random one:

```sh
python -c "import secrets; print(secrets.token_hex(32))"
```

**What changes when you change it:**
- Gifts already waiting for approval can no longer be approved, because their signatures no longer match.
- Every anonymous handle changes.

So start fresh (delete `out/`, or `seed_mongo.py --reset`) when you change it. Anyone who knows the key could forge a gate decision, so never commit it.

## Live setup: Claude, You.com, MongoDB, cognee

Install every extra you use in **one** command. `uv sync --extra X` removes the extras you leave out:

```sh
uv sync --extra llm --extra search --extra mongo --extra graph
```

| Setting | Purpose | Install |
|---|---|---|
| `LLM_MODE=live` | Outreach letters and document reading by Claude (needs `ANTHROPIC_API_KEY`) | `--extra llm` |
| `LIVE_SEARCH=on` | Web scam warnings via You.com (stage S1) | `--extra search` |
| `STORE=mongo` | MongoDB instead of JSON files (stage S2) | `--extra mongo` |
| `PROSPECT_ENGINE=cognee` | Graph-based prospect matching (stage S3) | `--extra graph` |
| `LIVE_SEARCH=on` + `LLM_MODE=live` | *Find funders* on Outreach: real funding organisations from the web (stage S4) | all of the above |
| `LIVE_SEARCH=on` + `LLM_MODE=live` | *Find events* on the Events tab: events to attend, with their speakers (stage S6) | `--extra llm --extra search` |

### Claude (`LLM_MODE=live`)

Set `LLM_MODE=live` and `ANTHROPIC_API_KEY`. If a call fails or the model declines, the app logs a warning and uses the template instead. Mandate screening and the charity check never use an LLM: they are fixed rules.

### You.com web warnings (`LIVE_SEARCH=on`)

Set `LIVE_SEARCH=on` and `YDC_API_KEY`.
- The charity check then searches for `<charity name> scam OR fraud warning`. Only the charity's name goes into the query, never a person's.
- A result that names the charity next to words like scam, fraud or fake adds a web-warnings finding. That can move a clean charity to *ask*, never to *block*.
- Any error or timeout means no finding.

### MongoDB (`STORE=mongo`)

1. Put `MONGODB_URI` in `.env`. If you copy it from Atlas, replace the `<db_password>` placeholder with the database user's password. A "bad auth" error usually means the placeholder is still there.
2. Load the reference data, then set `STORE=mongo`:

   ```sh
   uv run --env-file .env python scripts/seed_mongo.py          # add --reset to also clear the ledger, receipts, profiles and sign-ups
   ```

**Re-run the seed script whenever `data/*.json` changes.** With `STORE=mongo` the app reads givers, prospects, nonprofits and the registry from MongoDB, not from the files. Plain reseeding keeps the ledger, receipts, profiles and sign-ups.

If MongoDB cannot be reached, or was never seeded, the app logs one warning and uses the JSON files. The audit ledger shows which store is active.

### cognee graph for the ranker (`PROSPECT_ENGINE=cognee`)

Build the graph once:

```sh
uv run --env-file .env python scripts/build_graph.py
```

- Only the prospects' **public** records are ingested; private records and givers never are.
- **Rebuild only when `data/prospects.json` changes.** Nonprofit changes do not need a rebuild.
- Building calls Claude through `cognee[anthropic]`, with local `fastembed` embeddings; the first build downloads a small model. cognee reads `LLM_PROVIDER`, `LLM_API_KEY` (an Anthropic key, which can be the same as `ANTHROPIC_API_KEY`) and `EMBEDDING_*` from `.env`. It shares `LLM_MODEL` with `llm.py`.

**How a search works:**
1. Claude reads cognee's knowledge graph and names the records that connect a person to the nonprofit's cause, directly or through shared organisations or related causes.
2. If that fails, a plain similarity search runs instead (no LLM call).
3. If both find nothing, the exact-tag rules run.

Record ids from cognee are only pointers. Every reason a nonprofit sees is rebuilt from our own public data, and an unknown or private id is dropped. cognee's session memory is switched off in code, so one search never colours the next.

**What it adds:**
- For Rebuild Paradise Foundation, the graph surfaces Rafferty Nakagawa-Bell, who sits on the board of a housing trust rebuilding homes lost to fire. The exact-tag rules miss him, because his record is tagged *housing*, not *disaster relief*.
- For St Bernard Project, whose mission says nothing about fires, the graph and the rules agree.

**Before the demo, open the Outreach screen once.** Each nonprofit's search runs once per server run and is then cached. The first search takes several seconds while cognee loads. If it runs past the 10-second limit, the ranker quietly falls back to the rules, and Rafferty does not appear.

### Funders found on the web (stage S4)

```sh
uv sync --extra llm --extra search --extra mongo --extra graph   # one sync with every extra you use
# .env: LIVE_SEARCH=on, YDC_API_KEY, LLM_MODE=live, ANTHROPIC_API_KEY, PROSPECT_ENGINE=cognee
```

`uv sync --extra X` removes extras you leave out, so list them all in one command.

On a nonprofit's Outreach screen, *Find funders* runs four steps and shows each as it goes:

1. **Search:** three You.com searches built only from the nonprofit's own name, cause and location (from its profile).
2. **Extract:** Claude reads the results as untrusted data and lists organisations that fund the cause. An entry is dropped unless its link is one of the results and its name reads as an organisation. People are never listed.
3. **Graph:** with `PROSPECT_ENGINE=cognee`, the organisations go into their own cognee dataset, `funders_<id>`, replacing the last run's.
4. **Rank:** graph first, then the rules, with the same weights and source checks as the invented prospects. The top 5 are shown, each reason linked to its page and marked "not verified".

Results stay in memory per nonprofit until *Search again* or a server restart. Turning `LIVE_SEARCH=on` also turns on the S1 scam check.

### Events to attend (stage S6)

Needs `LIVE_SEARCH=on` and `LLM_MODE=live`, the same keys as above. No cognee.

On a nonprofit's **Events** tab, pick **City**, **Country** or **Worldwide**. The place is filled in from the profile's location and can be edited. Then click *Find events*. Five steps show as they go:

1. **Search:** three You.com searches for that scope, built only from the cause, the place and this year and next (from September also the year after). They return pages updated in the last year, narrowed to the country when it is known.
2. **Pick:** Claude reads the results as untrusted data and lists upcoming events that fit the cause. Each must come from one of the results and must not have ended.
3. **Read:** You.com fetches each picked event's own page (up to 6).
4. **Details:** Claude reads each page for its organisations, named speakers, audience and why to attend. A speaker or organisation is kept only if its name is written on that page. Attendees are never listed.
5. **Rank:** 2 points for fitting the cause, 3 for each of your funders there (from *Find funders*, so run that first), 1 for each other funding organisation, 1 if it starts within six months. The top 5 are shown.

Claude spots your funders on each page under any name, so "CDP" counts as Center for Disaster Philanthropy. A match counts only if it is one of your funders and the name Claude saw is on the page.

Speakers' names are never searched for and never go into cognee or any index; they stay in server memory. One run costs 3 searches, up to 6 page reads and up to 7 Claude calls.

## Tests and checks

```sh
uv run ruff format .
uv run ruff check .
uv run pytest
npm --prefix web run build     # type-check and build the web UI
```

- **The tests always run offline.** [tests/conftest.py](tests/conftest.py) forces the offline defaults for every test, even when the live `.env` is loaded, so `uv run --env-file .env pytest` is safe:
  - `LLM_MODE=mock`, `LIVE_SEARCH=off`, `STORE=json`, `PROSPECT_ENGINE=rules`;
  - API keys removed;
  - ledger, receipts, profiles and sign-ups written to a temporary folder.
- **One exception:** when `MONGODB_URI` is set, `tests/test_store.py` also runs its contract tests against that MongoDB. It uses a separate `hang_test` database, which it deletes afterwards.
- **What the main tests cover:**
  - `tests/test_server.py` drives the web API through the demo cases, and checks that no nonprofit-facing route returns giver or mandate data.
  - `tests/test_app.py` covers the Streamlit backup.

## Project layout

```
server.py          FastAPI backend: the API and the built web UI
web/               React + TypeScript frontend (Vite)
app.py             Streamlit backup UI
llm.py             the only place that calls Claude (mock or live)
models.py          shared dataclasses
giving/            the platform: charity_check, policy, gate, pay, ledger, prospect, ask,
                   matchmaker, profile, proofs, giver_agent, naive_agent, store,
                   web_signals, graph_memory
data/              nonprofits, registry, invented givers and prospects, sample documents
scripts/           seed_mongo.py, build_graph.py
tests/             one test file per module, plus the web API and Streamlit app
out/               runtime data with STORE=json (git-ignored)
```
