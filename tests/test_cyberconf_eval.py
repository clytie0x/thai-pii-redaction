import random
import re
from collections import Counter

import pytest

import pii_redactor.leak_guard as leak_guard
import pii_redactor.output_validator as output_validator
from benchmark import recovery_study
from benchmark.cyberconf.arms import ARMS, arm, naive_normalize
from benchmark.cyberconf.oracle import canonical, judge, run_document
from pii_redactor.anonymizer import fp_generator
from pii_redactor.detectors import aggregate, fp_detector, surface_norm

# Token mode, 300 visible development probes: (safe, unsafe, blocked).
# "off" and "off_all" give the counts of the raw arm stored in
# research/yrss2026/recovery-study.json, which predates surface normalization.
DEVELOPMENT_COUNTS = {
    "off": (64, 23, 213),
    "off_all": (64, 23, 213),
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


def _patched_names():
    return (
        aggregate.recover_structured,
        aggregate.original_guard_entities,
        aggregate.detect_fp,
        aggregate.detect_tb,
        fp_detector._add_folded_digit_hits,
        surface_norm.normalize_prose,
        output_validator.normalize_surface,
    )


def test_arm_restores_every_patched_name():
    before = _patched_names()
    for name in ARMS:
        with arm(name):
            pass
    assert before == _patched_names()


def test_inbound_surface_switch_leaves_the_final_guard_detector_unchanged():
    probe = "โทร 081​2345678"
    with arm("off"):
        assert aggregate.detect_fp(probe) == []
        assert [e.data_type for e in leak_guard.detect_fp(probe)] == ["PHONE"]
    with arm("off_all"):
        assert leak_guard.detect_fp(probe) == []


def test_removing_the_guard_unit_rule_reproduces_the_known_composition_leak():
    mobile = re.sub(r"\D", "", fp_generator._gen_phone(random.Random(1)))
    bban = "WEST" + mobile + "0" * 4
    numeric = "".join(str(ord(c) - 55) if c.isalpha() else c for c in bban + "GB00")
    header = "GB" + str(98 - int(numeric) % 97).zfill(2)
    value = "  ".join([header, "WEST", mobile[:5] + "​" + mobile[5:], "0" * 4])
    text = "IBAN " + value
    outcomes = {}
    for name in ("full", "noguard"):
        with arm(name):
            outcomes[name] = run_document(text, [(5, len(text))], mode="token")["outcome"]
    assert outcomes == {"full": "blocked", "noguard": "unsafe"}


TEXT = "โทร 081-234-5678 จบ"
SPAN = (4, 16)
MASKED = "โทร [โทรศัพท์_1] จบ"


def _judge(entities, released, text=TEXT, span=SPAN, secrets=None):
    return judge(text, [span], entities, released, text, secrets)


def test_oracle_accepts_a_fully_covered_clean_release():
    row = _judge([{"start": 4, "end": 16}], MASKED)
    assert row["outcome"] == "safe"
    assert (row["uncovered_chars"], row["leaked_values"], row["nonpii_masked_chars"]) == (0, 0, 0)


def test_oracle_counts_an_exposed_prefix():
    row = _judge([{"start": 7, "end": 16}], "โทร 081[โทรศัพท์_1] จบ")
    assert row["outcome"] == "unsafe"
    assert (row["uncovered_chars"], row["longest_shared_run"]) == (3, 3)


@pytest.mark.parametrize("edge", ["​{}", "{}​", "‭{}‬", " {}", "–{}"])
def test_oracle_ignores_carrier_characters_at_the_edge_of_the_annotation(edge):
    value = edge.format("0812345678")
    text = "โทร " + value + " จบ"
    start = 4 + value.index("0")
    row = _judge([{"start": start, "end": start + 10}], MASKED, text, (4, 4 + len(value)))
    assert row["outcome"] == "safe"


@pytest.mark.parametrize(
    "released",
    [
        "โทร 081-234-5678 จบ",
        "โทร 0812345678 จบ",
        "โทร 081​234 5678 จบ",
        "โทร ０８１２３４５６７８ จบ",
        "โทร ๐๘๑๒๓๔๕๖๗๘ จบ",
        "โทร 081–234–5678 จบ",
        "โทร 081 234−5678 จบ",
    ],
)
def test_oracle_finds_the_value_in_released_text_despite_reported_coverage(released):
    row = _judge([{"start": 4, "end": 16}], released)
    assert row["outcome"] == "unsafe"
    assert row["leaked_values"] == 1


def test_oracle_looks_for_the_unperturbed_secret_when_given():
    text = "โทร 081–234–5678 จบ"
    row = _judge([], text, text, (4, 16), secrets=["081-234-5678"])
    assert (row["outcome"], row["leaked_values"], row["uncovered_chars"]) == ("unsafe", 1, 10)


def test_oracle_counts_masking_outside_the_annotation():
    assert _judge([{"start": 0, "end": 16}], "[x] จบ")["nonpii_masked_chars"] == 4


def test_canonical_and_naive_normalization_fold_the_registered_forms():
    obscured = "０８１​-๒๓๔  5678"
    assert canonical(obscured) == "0812345678"
    assert canonical("081‐234−567 8") == "0812345678"
    assert naive_normalize(obscured) == "081-234 5678"
