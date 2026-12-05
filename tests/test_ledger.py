"""Tests for giving/ledger.py (SPEC.md sections 6 and 9)."""

import hashlib
import json
from datetime import UTC, datetime

import pytest

from giving import ledger


@pytest.fixture(autouse=True)
def tmp_ledger(tmp_path, monkeypatch):
    path = tmp_path / "ledger.jsonl"
    monkeypatch.setattr(ledger, "LEDGER_PATH", path)
    return path


def payment(donor_id, amount, autonomous, timestamp=None):
    entry = {"type": "payment", "donor_id": donor_id, "amount": amount, "autonomous": autonomous}
    if timestamp:
        entry["timestamp"] = timestamp
    return entry


def test_empty_chain_verifies():
    assert ledger.entries() == []
    assert ledger.verify_chain()


def test_hashes_chain(tmp_ledger):
    h1 = ledger.append({"type": "decision", "ask_id": "a1"})
    h2 = ledger.append({"type": "approval", "ask_id": "a1"})
    lines = [json.loads(line) for line in tmp_ledger.read_text().splitlines()]
    assert [line["entry_hash"] for line in lines] == [h1, h2]
    assert lines[0]["prev_hash"] == ledger.GENESIS
    assert lines[1]["prev_hash"] == h1
    entry = {k: v for k, v in lines[1].items() if k not in ("prev_hash", "entry_hash")}
    expected = hashlib.sha256((h1 + ledger.canonical_json(entry)).encode()).hexdigest()
    assert h2 == expected
    assert ledger.verify_chain()


def test_every_entry_type_accepted_and_unknown_rejected():
    for kind in ("decision", "approval", "payment", "match_route", "document", "proof"):
        ledger.append({"type": kind})
    with pytest.raises(ValueError):
        ledger.append({"type": "gossip"})
    with pytest.raises(ValueError):
        ledger.append({"type": "payment", "entry_hash": "forged"})
    assert len(ledger.entries()) == 6


def fill():
    ledger.append(payment("d1", 4000, True))
    ledger.append(payment("d1", 110000, False))
    ledger.append({"type": "decision", "donor_id": "d1", "amount": 150000})


def test_editing_one_line_breaks_chain(tmp_ledger):
    fill()
    lines = tmp_ledger.read_text().splitlines()
    lines[1] = lines[1].replace("110000", "1000")
    tmp_ledger.write_text("\n".join(lines) + "\n")
    assert not ledger.verify_chain()


def test_deleting_or_reordering_breaks_chain(tmp_ledger):
    fill()
    lines = tmp_ledger.read_text().splitlines()
    tmp_ledger.write_text("\n".join([lines[0], lines[2]]) + "\n")
    assert not ledger.verify_chain()
    tmp_ledger.write_text("\n".join([lines[1], lines[0], lines[2]]) + "\n")
    assert not ledger.verify_chain()


def test_garbage_line_breaks_chain(tmp_ledger):
    fill()
    with tmp_ledger.open("a") as f:
        f.write("not json\n")
    assert not ledger.verify_chain()


def test_spend_helpers_add_up():
    last_year = f"{datetime.now(UTC).year - 1}-06-01T00:00:00+00:00"
    fill()
    ledger.append(payment("d1", 2000, True))
    ledger.append(payment("d2", 9000, False))
    ledger.append(payment("d1", 70000, True, timestamp=last_year))
    assert ledger.spent_this_year("d1") == 4000 + 110000 + 2000
    assert ledger.autonomous_spent_this_year("d1") == 4000 + 2000
    assert ledger.spent_this_year("d2") == 9000
    assert ledger.autonomous_spent_this_year("d2") == 0
    assert ledger.spent_this_year("d3") == 0
    assert ledger.verify_chain()
