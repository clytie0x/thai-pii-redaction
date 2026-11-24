from collections import Counter

import pytest

from benchmark import recovery_study
from benchmark.cyberconf.arms import ARMS, arm, naive_normalize
from benchmark.cyberconf.oracle import canonical, judge, run_document
from pii_redactor.detectors import aggregate, surface_norm

# Token mode, 300 visible development probes: (safe, unsafe, blocked).
# "off" equals the raw arm recorded at 50fe4d6, before surface_norm existed.
DEVELOPMENT_COUNTS = {
    "off": (64, 23, 213),
    "surface": (172, 10, 118),
    "proj": (252, 0, 48),
    "full": (252, 0, 48),
}


@pytest.mark.parametrize("name", sorted(DEVELOPMENT_COUNTS))
def test_arm_reproduces_development_study_counts(name):
    counts = Counter()
    with arm(name):
        for _family, _profile, text, start, end in recovery_study.cases(12):
            counts[run_document(text, [(start, end)], mode="token")["outcome"]] += 1
    assert (counts["safe"], counts["unsafe"], counts["blocked"]) == DEVELOPMENT_COUNTS[name]
    assert counts["error"] == 0


def test_arm_restores_every_patched_name():
    before = (
        aggregate.recover_structured,
        aggregate.original_guard_entities,
        surface_norm.normalize_surface,
        surface_norm.normalize_prose,
    )
    for name in ARMS:
        with arm(name):
            pass
    assert before == (
        aggregate.recover_structured,
        aggregate.original_guard_entities,
        surface_norm.normalize_surface,
        surface_norm.normalize_prose,
    )


TEXT = "โทร 081-234-5678 จบ"
SPAN = (4, 16)


def _judge(entities, released):
    return judge(TEXT, [SPAN], entities, released, TEXT)


def test_oracle_accepts_a_fully_covered_clean_release():
    row = _judge([{"start": 4, "end": 16}], "โทร [โทรศัพท์_1] จบ")
    assert row["outcome"] == "safe"
    assert (row["uncovered_chars"], row["leaked_values"], row["nonpii_masked_chars"]) == (0, 0, 0)


def test_oracle_counts_an_exposed_prefix():
    row = _judge([{"start": 7, "end": 16}], "โทร 081[โทรศัพท์_1] จบ")
    assert row["outcome"] == "unsafe"
    assert row["uncovered_chars"] == 3


@pytest.mark.parametrize(
    "released",
    [
        "โทร 081-234-5678 จบ",
        "โทร 0812345678 จบ",
        "โทร 081​234 5678 จบ",
        "โทร ０８１２３４５６７８ จบ",
        "โทร ๐๘๑๒๓๔๕๖๗๘ จบ",
    ],
)
def test_oracle_finds_the_value_in_released_text_despite_reported_coverage(released):
    row = _judge([{"start": 4, "end": 16}], released)
    assert row["outcome"] == "unsafe"
    assert row["leaked_values"] == 1


def test_oracle_counts_masking_outside_the_annotation():
    assert _judge([{"start": 0, "end": 16}], "[x] จบ")["nonpii_masked_chars"] == 4


def test_canonical_and_naive_normalization_fold_the_registered_forms():
    obscured = "０８１​-๒๓๔  5678"
    assert canonical(obscured) == "0812345678"
    assert naive_normalize(obscured) == "081-234 5678"
