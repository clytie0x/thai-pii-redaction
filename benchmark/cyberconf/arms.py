"""Evaluation arms: which inbound recovery mechanisms are active during one run.

P is source-projected recovery (``structured_views.recover_structured``).
S is surface normalization: ``fp_detector._add_folded_digit_hits`` (zero-width
marks, non-ASCII digits, spaces between digits, one-letter OCR repair of Thai
IDs) and ``surface_norm.normalize_prose`` for the NER pass.

The final leak guard calls ``detect_fp``/``detect_tb`` through its own module
names, so the inbound switches below leave it unchanged. Only ``off_all`` also
removes S from the guard, from the views P scans, and from restore validation.
"""

from __future__ import annotations

import unicodedata
from contextlib import ExitStack, contextmanager
from functools import wraps
from unittest.mock import patch

import pii_redactor.output_validator as output_validator
from pii_redactor.detectors import aggregate, fp_detector, surface_norm

# name -> switched-off parts: "P", "S" (inbound only), "S_all" (everywhere),
# "G" (guard-unit rule of admit_recovery).
ARMS = {
    "off": {"P", "S"},
    "surface": {"P"},
    "proj": {"S"},
    "full": set(),
    "noguard": {"G"},
    "off_all": {"P", "S_all"},
}


def _identity(text: str) -> tuple[str, list[int]]:
    return text, list(range(len(text)))


@contextmanager
def _surface_disabled():
    with (
        patch.object(fp_detector, "_add_folded_digit_hits", lambda text, candidates: None),
        patch.object(surface_norm, "normalize_prose", lambda text: (text, None)),
    ):
        yield


def _without_surface(detector):
    @wraps(detector)
    def run(*args, **kwargs):
        with _surface_disabled():
            return detector(*args, **kwargs)

    return run


@contextmanager
def arm(name: str):
    off = ARMS[name]
    with ExitStack() as stack:
        if "P" in off:
            stack.enter_context(patch.object(aggregate, "recover_structured", lambda text: []))
        if "S" in off:
            # detect_all reaches the detectors through these two names only.
            for detector in ("detect_fp", "detect_tb"):
                wrapped = _without_surface(getattr(aggregate, detector))
                stack.enter_context(patch.object(aggregate, detector, wrapped))
        if "S_all" in off:
            stack.enter_context(_surface_disabled())
            stack.enter_context(patch.object(output_validator, "normalize_surface", _identity))
        if "G" in off:
            # admit_recovery then runs with required=(): its other rules stay.
            stack.enter_context(patch.object(aggregate, "original_guard_entities", lambda text: []))
        yield


def naive_normalize(text: str) -> str:
    """Baseline that rewrites the text instead of projecting spans back.

    NFKC, drop format controls, fold every decimal digit to ASCII, collapse
    runs of spaces. The result is what gets sanitized and released.
    """
    folded = unicodedata.normalize("NFKC", text)
    chars = []
    for char in folded:
        if unicodedata.category(char) == "Cf":
            continue
        if char.isdecimal():
            char = str(unicodedata.decimal(char))
        if char == " " and chars and chars[-1] == " ":
            continue
        chars.append(char)
    return "".join(chars)
