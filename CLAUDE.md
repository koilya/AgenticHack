# CLAUDE.md

## SPEC.md is the source of truth

Build what [SPEC.md](SPEC.md) says: module names, function signatures, data schemas, scoring weights, decision rules, ledger format, UI layout, and the hard rules in section 2.

**Any departure from SPEC.md needs the user's explicit confirmation before you make it.** That includes:
- renaming or moving a file, function, field or dataclass;
- changing a signature, a weight, a threshold, a status or tag name, or the order of rules;
- adding a dependency, module or integration the spec does not list;
- skipping, reordering or merging stages, or building beyond the stage you were asked for;
- anything that touches the hard rules in section 2. Never relax these, even when asked to get a test passing.

When the spec is ambiguous or seems wrong, stop and ask. Say what the spec says, what you propose instead, and why. Do not pick an interpretation silently. Once a departure is confirmed, update SPEC.md in the same change so the spec stays true.

## How work is split

- Two people work in parallel on separate branches (SPEC.md section 12). Gate person: `charity_check, policy, gate, ledger, pay, naive_agent, giver_agent, web_signals, store`. Outreach person: `prospect, ask, llm, profile, matchmaker, proofs, graph_memory, funders, events`.
- `models.py` and `data/*.json` are a shared contract. If a change to either seems necessary, flag it to the user, and do not make it as a side effect of other work.
- Do one stage per request. Stop when that stage's "done when" condition is met and its tests pass.

## Definition of done

Before saying any code change is finished, run these and report the results:

```sh
uv run ruff format .
uv run ruff check .
uv run pytest
npm --prefix web run build                # once web/ exists (stage U2 on): type-check + build
```

If something fails, say so and show the output. Do not call the work done. A hook already runs `ruff format` on each Python file you edit, but still run the full set before finishing.

## Commands

Uses [uv](https://docs.astral.sh/uv/). Python version is pinned in `.python-version`.

```sh
uv sync                                   # create .venv and install core + dev deps
uv sync --extra mongo                     # add an optional integration (llm, search, mongo, graph)
cp .env.example .env                      # once; offline defaults work as-is
uv run pytest                             # all tests
uv run pytest tests/test_policy.py -q     # one file
uv run --env-file .env uvicorn server:app --reload   # web API (+ built UI at /), port 8000
npm --prefix web install                  # once
npm --prefix web run dev                  # UI dev server on :5173, proxies /api to :8000
npm --prefix web run build                # build web/dist, then the API serves it at /
uv run --env-file .env streamlit run app.py          # old UI, backup until stage U5
uv run ruff check . && uv run ruff format .
```

- Add dependencies with `uv add <pkg>` (or `uv add --optional <extra> <pkg>`), never by hand-editing and never with pip. Commit `uv.lock`.
- Tests must pass with the offline defaults and no network. Mock every external client.
- Add frontend packages with `npm --prefix web install <pkg>` and commit `web/package-lock.json`.
- Never commit `.env`, anything under `out/`, `web/node_modules/` or `web/dist/`.
