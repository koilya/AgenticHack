"""Stretch P1: proof of good deeds (SPEC.md section 6). Outreach person.

A nonprofit uploads evidence (a photo, a receipt, a report). The platform stores its
filename, description, SHA-256 and timestamp on the profile and appends a `proof` ledger
entry. Proofs are shown to givers as evidence supplied by the nonprofit, not verified by
the platform, and never change scores, rankings or gift sizes.

Uploads are untrusted (SPEC.md section 2): the description, and the file itself when it
is text, are scanned for agent-directed instructions and refused on a match.
"""

from __future__ import annotations

import hashlib
import uuid

from giving import charity_check, ledger
from giving.profile import PROOF_NOTE
from models import Profile

__all__ = ["PROOF_NOTE", "add_proof"]


def _instructions(file_bytes: bytes, description: str) -> list[str]:
    found = charity_check.find_instructions(description)
    try:
        found += charity_check.find_instructions(file_bytes.decode("utf-8"))
    except UnicodeDecodeError:
        pass  # binary (an image, a PDF): nothing an agent would read as text
    return found


def add_proof(profile: Profile, file_bytes: bytes, filename: str, description: str) -> str:
    """Attach a proof to `profile` (in place) and log it. Returns the proof id."""
    instructions = _instructions(file_bytes, description)
    if instructions:
        quoted = ", ".join(repr(s) for s in instructions[:3])
        raise ValueError(
            f"proof refused: it contains instructions addressed to AI agents: {quoted}"
        )

    proof = {
        "proof_id": f"proof-{uuid.uuid4().hex[:12]}",
        "filename": filename,
        "description": description.strip(),
        "sha256": hashlib.sha256(file_bytes).hexdigest(),
        "timestamp": ledger.now(),
    }
    profile.proofs.append(proof)
    ledger.append({"type": "proof", "nonprofit_id": profile.nonprofit_id, **proof})
    return proof["proof_id"]
