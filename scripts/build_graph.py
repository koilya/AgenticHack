"""Stage S3: build the cognee graph from public prospect records, once.

Run:  uv run --env-file .env python scripts/build_graph.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from giving import graph_memory, store

if __name__ == "__main__":
    n = graph_memory.build_graph(store.get_store().load_prospects())
    print(f"ingested {n} public records into cognee dataset {graph_memory.DATASET!r}")
