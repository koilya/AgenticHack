"""Single LLM wrapper: llm.complete(prompt, tag) -> str (SPEC.md section 3).

LLM_MODE=mock (default) returns a canned response keyed by `tag`. The ask responses are
templates with {name}, {mission}, {campaign}, {amount} and {reasons}; giving/ask.py fills
them from the nonprofit's fields and the validated reasons only.

LLM_MODE=live calls the Anthropic SDK with LLM_MODEL. If the SDK is missing, the call
fails or the model declines, it logs a warning and returns the mock response, so the
demo never crashes. All provider code stays in this file.
"""

from __future__ import annotations

import logging
import os

log = logging.getLogger(__name__)

DEFAULT_MODEL = "claude-sonnet-5-5"
MAX_TOKENS = 4000

MOCK_RESPONSES = {
    "ask_prospect": (
        "Dear friend,\n\n"
        "I am writing from {name}. Our mission: {mission}. This season we are running "
        "our {campaign}, and we would be grateful for a gift of {amount} towards it.\n\n"
        "We thought of you because of your public record of support:\n"
        "{reasons}\n\n"
        "If our work matters to you too, we would love to tell you more.\n\n"
        "With thanks,\n{name}"
    ),
    "ask_giver": (
        "Hello,\n\n"
        "{name} is asking for {amount} for our {campaign}. Our mission: {mission}.\n\n"
        "Our receiver profile and charity check are available on the platform. "
        "Thank you for considering us.\n\n"
        "{name}"
    ),
    # giving/profile.py: empty, so profile.apply_document parses `Key: value` lines itself.
    "extract_fields": "",
    # giving/funders.py (stage S4): offline, no organisations are extracted.
    "extract_funders": "[]",
    # giving/events.py (stage S6): offline, no events are picked and no page is read.
    "pick_events": "[]",
    "event_details": "{}",
    # giving/profile.py (stage S5): offline, nothing is found for the sign-up form.
    "extract_profile": "{}",
    # giving/web_signals.py (stage S7): no usable verdict, so every warning still counts.
    "judge_web_warnings": "",
}


def _mock(tag: str) -> str:
    try:
        return MOCK_RESPONSES[tag]
    except KeyError:
        raise ValueError(f"no mock response for tag {tag!r}") from None


def _live(prompt: str) -> str:
    import anthropic  # optional extra: uv sync --extra llm

    client = anthropic.Anthropic()
    response = client.beta.messages.create(
        model=os.environ.get("LLM_MODEL") or DEFAULT_MODEL,
        max_tokens=MAX_TOKENS,
        betas=["server-side-fallback-2026-07-01"],
        extra_body={"fallbacks": "default"},  # rerun on a fallback model if declined
        messages=[{"role": "user", "content": prompt}],
    )
    if response.stop_reason == "refusal":
        raise RuntimeError("the model declined the request")
    text = "".join(block.text for block in response.content if block.type == "text").strip()
    if not text:
        raise RuntimeError("the model returned no text")
    return text


def complete(prompt: str, tag: str) -> str:
    if os.environ.get("LLM_MODE", "mock").strip().lower() == "live":
        try:
            return _live(prompt)
        except Exception as exc:  # noqa: BLE001 - any live failure falls back offline
            log.warning("LLM_MODE=live failed for tag %r, using the mock: %s", tag, exc)
    return _mock(tag)
