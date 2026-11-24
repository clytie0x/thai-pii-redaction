"""Evaluation arms: which recovery mechanisms are active during one run.

P is source-projected recovery (``structured_views.recover_structured``).
S is surface normalization (``surface_norm``), used by the format, NER and
output-validation passes. The final leak guard has its own scan view and stays
on in every arm.
"""

from __future__ import annotations

import unicodedata
from contextlib import ExitStack, contextmanager
from unittest.mock import patch

import pii_redactor.output_validator as output_validator
from pii_redactor.detectors import aggregate, surface_norm

# name -> (P on, S on, guard-unit admission on)
ARMS = {
    "off": (False, False, True),
    "surface": (False, True, True),
    "proj": (True, False, True),
    "full": (True, True, True),
    "noguard": (True, True, False),
}


def _identity(text: str) -> tuple[str, list[int]]:
    return text, list(range(len(text)))


@contextmanager
def arm(name: str):
    projected, surface, guard = ARMS[name]
    with ExitStack() as stack:
        if not projected:
            stack.enter_context(patch.object(aggregate, "recover_structured", lambda text: []))
        if not surface:
            # fp_detector and tb_detector import these inside functions, so the
            # module attribute is what they see; output_validator binds its own name.
            stack.enter_context(patch.object(surface_norm, "normalize_surface", _identity))
            stack.enter_context(
                patch.object(surface_norm, "normalize_prose", lambda text: (text, None))
            )
            stack.enter_context(patch.object(output_validator, "normalize_surface", _identity))
        if not guard:
            # Drops only the guard-unit rule of admit_recovery (required=()).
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
