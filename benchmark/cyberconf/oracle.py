"""Score one document: blocked, safe release or unsafe release.

Two independent checks decide "safe". The span check asks whether every
annotated non-space character lies inside an entity the system reported. The
output check ignores what the system reported and looks for each annotated
value in the released text.
"""

from __future__ import annotations

import unicodedata

from pii_redactor.stateless import (
    StatelessLeakError,
    StatelessProcessingError,
    restore_stateless,
    sanitize_stateless,
)


def canonical(text: str) -> str:
    """Comparison form: widths and digits folded; controls, spaces, hyphens dropped."""
    out = []
    for char in unicodedata.normalize("NFKC", text):
        if unicodedata.category(char) == "Cf" or char.isspace() or char == "-":
            continue
        out.append(str(unicodedata.decimal(char)) if char.isdecimal() else char.lower())
    return "".join(out)


def judge(text: str, spans, entities, released_text: str, restored_text: str | None) -> dict:
    """``spans`` are annotated (start, end) pairs in source offsets."""
    covered = {i for e in entities for i in range(e["start"], e["end"])}
    annotated = {i for start, end in spans for i in range(start, end)}
    uncovered = {i for i in annotated if not text[i].isspace()} - covered
    released = canonical(released_text)
    leaked_values = sum(canonical(text[start:end]) in released for start, end in spans)
    safe = not uncovered and leaked_values == 0
    return {
        "outcome": "safe" if safe else "unsafe",
        "uncovered_chars": len(uncovered),
        "leaked_values": leaked_values,
        "nonpii_masked_chars": len(covered - annotated),
        "restore_exact": restored_text == text,
    }


def run_document(text: str, spans, *, mode: str, salt: str = "cyberconf-eval") -> dict:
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
    return judge(text, spans, result.entities, result.sanitized_text, restored)
