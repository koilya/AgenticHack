"""The offline guard in tests/conftest.py holds even when the live .env is loaded."""

import os
from pathlib import Path

from giving import ledger, pay, store
from tests.conftest import OFFLINE, SECRETS

REAL_OUT = Path(__file__).resolve().parent.parent / "out"


def test_offline_defaults_are_forced():
    for name, value in OFFLINE.items():
        assert os.environ[name] == value
    for name in SECRETS:
        assert name not in os.environ


def test_store_is_json_and_writes_outside_the_repo():
    assert isinstance(store.get_store(), store.JsonStore)
    assert REAL_OUT not in Path(ledger.LEDGER_PATH).parents
    assert REAL_OUT not in Path(pay.RECEIPTS_DIR).parents


def test_a_ledger_write_lands_in_the_temp_folder():
    ledger.append({"type": "proof", "note": "guard check"})
    assert Path(ledger.LEDGER_PATH).exists()
    assert ledger.verify_chain()
