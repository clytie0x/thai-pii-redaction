"""Score one document: blocked, safe release or unsafe release.

Two independent checks decide "safe". The span check asks whether every
annotated content character lies inside an entity the system reported. The
output check ignores what the system reported and looks for each secret in the
released text.
"""

from __future__ import annotations

import unicodedata

from pii_redactor.stateless import (
    StatelessLeakError,
    StatelessProcessingError,
    restore_stateless,
    sanitize_stateless,
)

# Format controls, separators and dashes carry no part of the value. A hull
# span cannot cover one that sits at the edge, so they never count as exposed.
_CARRIER_CATEGORIES = frozenset({"Cf", "Cc", "Zs", "Zl", "Zp", "Pd"})
_MINUS = "−"


def _is_carrier(char: str) -> bool:
    return unicodedata.category(char) in _CARRIER_CATEGORIES or char == _MINUS or char.isspace()


def canonical(text: str) -> str:
    """Comparison form: widths and digits folded; carriers dropped; lower case."""
    out = []
    for char in unicodedata.normalize("NFKC", text):
        if _is_carrier(char):
            continue
        out.append(str(unicodedata.decimal(char)) if char.isdecimal() else char.lower())
    return "".join(out)


def _longest_shared_run(secret: str, released: str) -> int:
    best = 0
    previous = [0] * (len(released) + 1)
    for a in secret:
        current = [0]
        for index, b in enumerate(released, 1):
            current.append(previous[index - 1] + 1 if a == b else 0)
        best = max(best, max(current))
        previous = current
    return best


def judge(
    text: str, spans, entities, released_text: str, restored_text: str | None, secrets=None
) -> dict:
    """``spans`` are annotated (start, end) source offsets.

    ``secrets`` are the values before any perturbation; they default to the
    annotated text.
    """
    covered = {i for e in entities for i in range(e["start"], e["end"])}
    annotated = {i for start, end in spans for i in range(start, end)}
    uncovered = {i for i in annotated if not _is_carrier(text[i])} - covered
    released = canonical(released_text)
    wanted = [canonical(s) for s in (secrets or [text[start:end] for start, end in spans])]
    leaked_values = sum(secret in released for secret in wanted)
    safe = not uncovered and leaked_values == 0
    return {
        "outcome": "safe" if safe else "unsafe",
        "uncovered_chars": len(uncovered),
        "leaked_values": leaked_values,
        # Severity only: surrogates and tokens can share short runs by chance.
        "longest_shared_run": max((_longest_shared_run(s, released) for s in wanted), default=0),
        "nonpii_masked_chars": len(covered - annotated),
        "restore_exact": restored_text == text,
    }


def run_document(
    text: str, spans, *, mode: str, secrets=None, salt: str = "cyberconf-eval"
) -> dict:
    """Sanitize, restore and score one document under the currently active arm."""
    try:
        result = sanitize_stateless(text, mode=mode, salt=salt)
    except StatelessLeakError:
        return {"outcome": "blocked"}
    except StatelessProcessingError:
        return {"outcome": "error"}
    try:
        restored = restore_stateless(
            result.sanitized_text, mapping=result.mapping, mode=mode
        ).restored_text
    except (StatelessProcessingError, ValueError):
        restored = None
    return judge(text, spans, result.entities, result.sanitized_text, restored, secrets)
