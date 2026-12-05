"""Stage S3: build the cognee graph from public prospect records, once.

Run with: uv sync --extra graph && uv run --env-file .env python scripts/build_graph.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from giving import graph_memory
from giving.store import get_store


def main() -> int:
    count = graph_memory.build_graph(get_store().load_prospects())
    print(f"Ingested {count} public records into dataset {graph_memory.DATASET!r}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
