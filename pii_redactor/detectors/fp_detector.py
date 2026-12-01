"""Format-preserving (FP) PII detector using regex + checksum validation."""

from __future__ import annotations

import dataclasses
import re
import uuid

from pii_redactor.detectors.surface_norm import reads_ascii_separators
from pii_redactor.detectors.thai_id import is_valid_thai_id
from pii_redactor.models import Entity

# ---------------------------------------------------------------------------
# Checksum helpers
# ---------------------------------------------------------------------------


def _luhn_check(digits: str) -> bool:
    """Return True if digits pass the Luhn algorithm."""
    if not digits:
        return False
    try:
        total = 0
        for i, ch in enumerate(reversed(digits)):
            n = int(ch)
            if i % 2 == 1:
                n *= 2
                if n > 9:
                    n -= 9
            total += n
        return total % 10 == 0
    except Exception:
        return False


def _iban_check(iban: str) -> bool:
    """Return True if the IBAN passes the mod-97 check."""
    try:
        # Move first 4 chars to end
        rearranged = iban[4:] + iban[:4]
        # Replace letters with digits: A=10, B=11, ... Z=35
        digits = ""
        for ch in rearranged:
            if ch.isalpha():
                digits += str(ord(ch.upper()) - ord("A") + 10)
            else:
                digits += ch
        return int(digits) % 97 == 1
    except Exception:
        return False


def _date_sanity(day: int, month: int) -> bool:
    """Return True if day is 1-31 and month is 1-12."""
    return 1 <= day <= 31 and 1 <= month <= 12


def is_valid_juristic_id(value: str) -> bool:
    """Validate a 0-leading registration number with the shared mod-11 check."""
    raw = _SEP_RE.sub("", value)
    return raw.startswith("0") and is_valid_thai_id(raw)


# ---------------------------------------------------------------------------
# Entity factory
# ---------------------------------------------------------------------------


def _make_entity(data_type: str, match: re.Match, text: str, score: float = 1.0) -> Entity:
    start, end = match.start(1), match.end(1)
    return _entity_at(data_type, text, start, end, score)


def _entity_at(data_type: str, text: str, start: int, end: int, score: float = 1.0) -> Entity:
    return Entity(
        entity_id=str(uuid.uuid4()),
        redact_type="FP",
        data_type=data_type,
        span=(start, end),
        score=score,
        original_text=text[start:end],
    )


# ---------------------------------------------------------------------------
# Deduplication
# ---------------------------------------------------------------------------


def _deduplicate(
    entities: list[Entity], single_char_ok: frozenset[tuple[int, int]] = frozenset()
) -> list[Entity]:
    """Remove overlapping spans; prefer higher score, then first occurrence.

    Score is the PRIMARY key (DET-2). The old code sorted by (start, -score),
    i.e. earliest-start-wins, which contradicted this docstring and let a
    low-score VEHICLE_PLATE ("ปชช 1", 0.9) that started before a checksum-valid
    THAI_ID/PHONE/BANK/CREDIT_CARD (1.0) evict the real number via the greedy
    keep — leaking it entirely. A separator after the plate's first digit group
    (the normal way Thai IDs/phones are written) made this the common case, not
    an edge one. Sorting score-first keeps the checksum-backed number; ties fall
    back to earliest start so same-score ordering is unchanged.

    `single_char_ok` exempts specific spans from the 2-char floor: a 1-digit
    house/moo number anchored by its own label and a sibling address fragment
    (see step 11) is real address structure, not a stray NER character."""
    sorted_ents = sorted(entities, key=lambda e: (-e.score, e.span[0]))
    kept: list[Entity] = []
    for ent in sorted_ents:
        if (ent.span[1] - ent.span[0]) < 2 and ent.span not in single_char_ok:
            continue
        overlaps = any(not (ent.span[1] <= k.span[0] or ent.span[0] >= k.span[1]) for k in kept)
        if not overlaps:
            kept.append(ent)
    return sorted(kept, key=lambda e: e.span[0])


# ---------------------------------------------------------------------------
# BANK vs PHONE context disambiguation
# ---------------------------------------------------------------------------


def _rightmost_cue(pattern: re.Pattern, ctx: str) -> int:
    """End offset of the cue nearest the number (rightmost match in ctx), or -1."""
    end = -1
    for m in pattern.finditer(ctx):
        end = m.end()
    return end


def _disambiguate_bank_phone(text: str, candidates: list[Entity]) -> list[Entity]:
    """Resolve spans that are ambiguously PHONE and BANK_ACCOUNT.

    A 10-digit number starting 06-09 matches both the mobile PHONE and the
    BANK_ACCOUNT patterns and, on a score tie, PHONE wins deduplication. When
    both candidates share a span, the cue nearest the number in the preceding
    ~30 chars decides: a bank cue keeps BANK, a phone cue keeps PHONE, a tie
    favours BANK, and no cue at all leaves the default (PHONE) untouched.
    """
    types_by_span: dict[tuple[int, int], set[str]] = {}
    for e in candidates:
        types_by_span.setdefault(e.span, set()).add(e.data_type)

    drop_phone: set[tuple[int, int]] = set()
    drop_bank: set[tuple[int, int]] = set()
    for span, types in types_by_span.items():
        if "PHONE" not in types or "BANK_ACCOUNT" not in types:
            continue
        ctx = text[max(0, span[0] - _CUE_WINDOW) : span[0]]
        bank = _rightmost_cue(_BANK_CUE_RE, ctx)
        phone = _rightmost_cue(_PHONE_CUE_RE, ctx)
        if bank < 0 and phone < 0:
            continue
        if bank >= phone:
            drop_phone.add(span)
        else:
            drop_bank.add(span)

    if not drop_phone and not drop_bank:
        return candidates
    out: list[Entity] = []
    for e in candidates:
        if e.data_type == "PHONE" and e.span in drop_phone:
            continue
        if e.data_type == "BANK_ACCOUNT" and e.span in drop_bank:
            continue
        out.append(e)
    return out


def _bank_separators_nonstandard(raw: str) -> bool:
    """True when the separator layout matches no Thai bank-account format.

    Accepted layouts: bare digits, the fully separated xxx-x-xxxxx-x, the
    xxx-xxxxxx-x shape some banks print, and the xxxxxxx-xxx shape. Anything
    else ("2569-004512") is a formatted document number wearing ten digits.
    """
    positions: list[int] = []
    digits = 0
    for ch in raw:
        if ch.isdigit():
            digits += 1
        else:
            positions.append(digits)
    return bool(positions) and positions not in ([3, 4, 9], [3, 9], [7])


def _disambiguate_bank_student(text: str, candidates: list[Entity]) -> list[Entity]:
    """Resolve spans that are ambiguously STUDENT_ID and BANK_ACCOUNT.

    A 10-digit student id also matches _RE_BANK_ACCOUNT_2. BANK_ACCOUNT is
    emitted at score 1.0 and needs no cue, while STUDENT_ID is cue-gated at 0.8,
    so dedup handed every 10-digit id to BANK_ACCOUNT even with an explicit
    student cue right in front of it -- on the gold set, 0 of 8 kept their type.

    Same rule as _disambiguate_bank_phone: the nearer cue decides, and a bank
    cue at least as near as the student evidence keeps BANK (a student's own
    bank account is still a bank account). The student side is measured by
    _student_evidence's anchor distance — not the person-word regex alone —
    because since the 2026-07-28 review a STUDENT_ID candidate can be created
    by an id-introducer tier whose person word is absent or far away.
    """
    types_by_span: dict[tuple[int, int], set[str]] = {}
    for e in candidates:
        types_by_span.setdefault(e.span, set()).add(e.data_type)

    drop_bank: set[tuple[int, int]] = set()
    drop_student: set[tuple[int, int]] = set()
    for span, types in types_by_span.items():
        if "STUDENT_ID" not in types or "BANK_ACCOUNT" not in types:
            continue
        ctx = text[max(0, span[0] - _CUE_WINDOW) : span[0]]
        # The run cues add ธ./บ/ช and English A/C, account, bank: a student's
        # refund account on an English form is still an account.
        bank = _rightmost_cue(_BANK_RUN_CUE_RE, ctx)
        bank_dist = len(ctx) - bank if bank >= 0 else None
        student_dist = _student_evidence(text, span[0], span[1])
        if bank_dist is not None and (student_dist is None or bank_dist <= student_dist):
            drop_student.add(span)
        else:
            drop_bank.add(span)

    if not drop_bank and not drop_student:
        return candidates
    out: list[Entity] = []
    for e in candidates:
        if e.data_type == "BANK_ACCOUNT" and e.span in drop_bank:
            continue
        if e.data_type == "STUDENT_ID" and e.span in drop_student:
            continue
        out.append(e)
    return out


def _disambiguate_thai_juristic(text: str, candidates: list[Entity]) -> list[Entity]:
    """Use a juristic cue to label a checksum-valid 0-leading identifier."""
    result: list[Entity] = []
    for entity in candidates:
        if entity.data_type == "THAI_ID":
            digits = re.sub(r"\D", "", entity.original_text.translate(_OCR_FOLD))
            if (
                digits
                and int(digits[0]) == 0
                and _cue_before(_JURISTIC_CUE_RE, text, entity.span[0])
            ):
                entity = _entity_at("JURISTIC_ID", text, *entity.span, score=entity.score)
        result.append(entity)
    return result


def _disambiguate_driver_student(text: str, candidates: list[Entity]) -> list[Entity]:
    """Keep the nearest cue; a tie favours the directly cued licence."""
    types_by_span: dict[tuple[int, int], set[str]] = {}
    for entity in candidates:
        types_by_span.setdefault(entity.span, set()).add(entity.data_type)
    dropped: set[tuple[tuple[int, int], str]] = set()
    for span, types in types_by_span.items():
        if not {"DRIVER_LICENSE", "STUDENT_ID"} <= types:
            continue
        context = text[max(0, span[0] - _CUE_WINDOW) : span[0]]
        driver = _rightmost_cue(_DRIVER_CUE_RE, context)
        driver_distance = len(context) - driver if driver >= 0 else None
        student_distance = _student_evidence(text, *span)
        if driver_distance is not None and (
            student_distance is None or driver_distance <= student_distance
        ):
            dropped.add((span, "STUDENT_ID"))
        else:
            dropped.add((span, "DRIVER_LICENSE"))
    return [entity for entity in candidates if (entity.span, entity.data_type) not in dropped]


def _student_evidence(text: str, start: int, end: int) -> int | None:
    """Return the distance to a student cue, or ``None``.

    A compound code word blocks a match. Tier 1 uses a person cue before the
    number. Tier 2 uses one after it. Tier 3 needs an ID cue on the same line
    and an education cue nearby. A closer bank, phone, or sales cue wins.
    """
    line_start = text.rfind("\n", 0, start) + 1

    intro_ctx = text[max(line_start, start - _STUDENT_INTRO_WINDOW) : start]
    if _STUDENT_BLOCKER_RE.search(intro_ctx):
        return None

    # Tier 1 — person cue before, nearest-wins vs commerce.
    ctx = text[max(0, start - _STUDENT_PERSON_WINDOW) : start]
    person = _rightmost_cue(_STUDENT_CUE_RE, ctx)
    competing = _rightmost_cue(_NON_STUDENT_NUM_CUE_RE, ctx)
    if person >= 0 and person > competing:
        return len(ctx) - person

    # Tier 2 — person cue after the digits. Any commerce cue in the front
    # window vetoes it ("ใบเสร็จเลขที่ 68123456 นักศึกษาต้องเก็บไว้" — the
    # receipt label owns the digits), and so does a bank/phone cue in front.
    if competing < 0:
        front = text[max(0, start - _CUE_WINDOW) : start]
        front_owned = (
            _rightmost_cue(_BANK_CUE_RE, front) >= 0 or _rightmost_cue(_PHONE_CUE_RE, front) >= 0
        )
        if not front_owned:
            after = text[end : end + _STUDENT_AFTER_WINDOW]
            m_person = _STUDENT_CUE_RE.search(after)
            if m_person:
                m_commerce = _NON_STUDENT_NUM_CUE_RE.search(after)
                if not m_commerce or m_person.start() < m_commerce.start():
                    return m_person.start() + 1

    # Tier 3 — id-introducer + education context.
    intro = _rightmost_cue(_STUDENT_INTRO_RE, intro_ctx)
    if intro >= 0:
        veto_ctx = text[max(line_start, start - _CUE_WINDOW) : start]
        if not _NON_STUDENT_NUM_CUE_RE.search(veto_ctx):
            edu_ctx = text[max(0, start - _EDU_WINDOW) : min(len(text), end + _EDU_WINDOW)]
            if _EDU_CONTEXT_RE.search(edu_ctx):
                return len(intro_ctx) - intro
    return None


# ---------------------------------------------------------------------------
# Compiled patterns
# ---------------------------------------------------------------------------

# Numeric PII uses digit-boundary lookarounds (?<!\d)...(?!\d) instead of \b.
# In Unicode-aware regex a Thai letter is a "word" character, so \b does NOT
# fire between Thai script and a digit -- a value glued to Thai text (e.g.
# "เลขบัตรประชาชน1101700230708") slipped past every \b-anchored pattern. The
# digit-boundary lookarounds still reject a value embedded in a longer number
# while allowing letter/Thai adjacency (recall > precision).
_RE_THAI_ID = re.compile(r"(?<!\d)(\d{1}[-\s]?\d{4}[-\s]?\d{5}[-\s]?\d{2}[-\s]?\d{1})(?!\d)")
# Short cards need a card cue: checksum alone also admits corrupted OCR IDs.
# Preserve the existing 16-digit forms beside row numbers or amounts. The
# newly admitted short grouped forms must not be fragments of a longer code.
_RE_CREDIT_CARD = re.compile(
    r"(?<!\d)(\d{4}[-\s]?\d{4}[-\s]?\d{4}[-\s]?\d{4}"
    r"|(?<!\d[-\s])\d(?:[-\s]?\d){12,14}(?![-\s]?\d)|\d{13,15})(?!\d)"
)
# Total length is bounded 15-34 to match real IBANs (shortest is Norway at 15,
# longest is 34) -- the old {4,30} lower bound made the total minimum 8, which
# let a 9-char passport-length string ([A-Z]{2}\d{7}) both match the shape AND
# occasionally pass mod-97 by chance, stealing the span from PASSPORT even with
# an explicit passport cue right in front of it. Do not loosen this again.
_RE_IBAN = re.compile(r"\b([A-Z]{2}\d{2}[A-Z0-9]{11,30})\b")
# EMAIL needs the same Thai-adjacency handling as the numeric PII above: \b
# does NOT fire between Thai script and an ASCII letter (both are word chars
# in Unicode regex), so a label glued to the value ("อีเมลmanop.d@x.com")
# clipped the local part to ".d@x.com" — the identifying half went out
# unmasked. Same lookaround idiom as PASSPORT below. The trailing lookahead
# deliberately allows "." so a sentence-final period does not unmatch the
# whole address ("ส่งมาที่ a@b.com."), while still refusing to end inside a
# longer alnum/hyphen run.
_RE_EMAIL = re.compile(
    # A line break may sit right before the "@" where a narrow column wrapped
    # the address ("k.wipada" / "@example.ac.th").
    r"(?<![a-zA-Z0-9._%+\-])([a-zA-Z0-9][a-zA-Z0-9._%+\-]*(?:[ \t]*\r?\n[ \t]*)?@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,})"
    r"(?![a-zA-Z0-9\-])"
)
# Mobile numbers are 10 digits starting 0[6-9], but Thai paperwork groups them
# every way: 081-234-5678, 08-1234-5678, (081) 234-5678, 081.234.5678. Any
# single separator may sit between any two digits, and a closing parenthesis
# may follow the area digits. The old fixed 3-3-4 grouping left the other
# shapes fully readable (recall campaign probes, 2026-10-24).
# One separator between digits: a hyphen or dot, optionally padded by a space
# on each side ("088 - 809 - 3765"), or one whitespace character.
# A hyphen that ends a line continues the number on the next one: OCR and
# PDF copy wrap "064-307-" / "0653". Without the hyphen, a line break never
# joins digits (two table rows must not fuse).
_LINE_WRAP = r"-[ \t]*\r?\n[ \t]*"
# The single separator is a space, never a line break or a tab: a bare
# break or a tab would let a phone run into the next row's or cell's number.
_PSEP = rf"(?:{_LINE_WRAP}|[ \u00a0]?[-.][ \u00a0]?|[- \u00a0.])"
# An extension is part of what must be masked ("02-123-4567 ต่อ 12").
_PEXT = r"(?:[ \t]*(?:ต่อ|แทรก|ext\.?|x)[ \t]*\d{1,5})?"
_RE_PHONE_EXT_TAIL = re.compile(r"[ \t]*(?:ต่อ|แทรก|ext\.?|x)[ \t]*\d{1,5}$", re.IGNORECASE)
# "(?<!\d)(?<!\d\.)" here and below: a dot after a digit is a decimal point,
# but a dot after a letter ends an abbreviation the value is glued to
# ("โทร.0812345678", "Tel.081-...", "D.O.B.12/03/1987").
_RE_PHONE_MOBILE = re.compile(
    rf"(?<!\d)(?<!\d\.)(\(?0[- .]?[6-9](?:\)?{_PSEP}?\d){{8}}{_PEXT})(?!\d)", re.IGNORECASE
)
# Thai landlines are 9 digits (not 10). Two written shapes, both 9 digits:
#   Bangkok    02-XXX-XXXX  (2-digit area, then 3+4)
#   provincial 0XX-XXX-XXX  (3-digit area, then 3+3)
# The old pattern demanded a third area digit before the first separator, so it
# needed 10 digits and missed every standard landline (DET-1). Mobile numbers
# (0[6-9], 10 digits) stay with _RE_PHONE_MOBILE; the [2-7] second digit here
# never collides with them.
# The separator after the leading 0 is optional in both patterns because Thai
# organisations also split after the trunk prefix (0-2123-4567, 0-81-234-5678)
# rather than after the area code. Requiring adjacency there missed that whole
# shape -- and detect_fp is what the pre-send leak guard runs, so those numbers
# went out unmasked.
# That trunk-prefix separator is [- ], NOT [-\s]: `\s` matches a newline, which
# would let a lone '0' ending a table row fuse with the digits on the next row.
# The interior separators keep [-\s] (a wrapped number is still one number), but
# a leading zero has no such excuse: a false entity spanning rows still causes
# irreversible interval-based PDF masking across both rows.
_RE_PHONE_LANDLINE = re.compile(
    rf"(?<!\d)(?<!\d\.)(\(?0[- .]?(?:2\)?{_PSEP}?\d{{3}}{_PSEP}?\d{{4}}"
    rf"|[3-7]\d\)?{_PSEP}?\d{{3}}{_PSEP}?\d{{3}}){_PEXT})(?!\d)",
    re.IGNORECASE,
)
# +66 form drops the national leading 0, so a Thai number carries 8 (landline)
# or 9 (mobile) digits after +66 -- e.g. +66 81 234 5678 is 9. The old pattern
# only matched 8, missing every mobile and leaking it to the STUDENT_ID
# catch-all. Allow an optional single separator between any two digits.
# The international prefix is written +66, 0066 or, with the trunk zero kept
# in brackets, +66 (0) 81 .... Writers also keep the trunk zero by mistake
# (+660812345678), so one extra digit is allowed.
_RE_PHONE_INTL = re.compile(
    rf"(?<![a-zA-Z0-9_+])(\(?(?:\+|00)66\)?{_PSEP}?(?:\(0\){_PSEP}?)?\d(?:{_PSEP}?\d){{7,9}}{_PEXT})(?!\d)",
    re.IGNORECASE,
)
# "66" with no plus is how numbers are copied out of chat apps and
# spreadsheets (66812345678). Eleven digits starting 66 are also Buddhist-era
# student IDs, so this bare shape needs a phone cue in front.
_RE_PHONE_BARE66 = re.compile(r"(?<![a-zA-Z0-9_+])(66(?:[689]\d{8}|2\d{7}))(?!\d)")
_RE_BANK_ACCOUNT_1 = re.compile(r"(?<!\d)(\d{3}[-\s]?\d{1}[-\s]?\d{5}[-\s]?\d{1})(?!\d)")
_RE_BANK_ACCOUNT_2 = re.compile(r"(?<!\d)(\d{7}[-\s]?\d{3})(?!\d)")
_RE_DATE = re.compile(
    # day-first (dd/mm/yyyy or dd/mm/yy) OR ISO year-first (yyyy-mm-dd).
    # The year-first alternative must come after so the day-first form still
    # wins for short years; the digit-boundary lookarounds keep both anchored.
    # A dotted day-first form (02.02.2505) is common in Thai forms; it takes a
    # 4-digit year only, so prices and version numbers never qualify.
    r"(?<!\d)(?<!\d\.)(\d{1,2}[/\-]\d{1,2}[/\-](?:\d{4}|\d{2})|\d{4}[/\-]\d{1,2}[/\-]\d{1,2}"
    r"|\d{1,2}\.\d{1,2}\.\d{4})(?!\d)"
)
# Thai-month dates ("16 สิงหาคม 2508") had no FP pattern, so the CRF was the
# only path and it drops the year token in digit-dense context — three gold
# birth dates shipped with the Buddhist year unmasked. Day + full month name +
# year ALL required: no day means a month reference ("เดือนกันยายน 2568"), no
# year means a period endpoint ("ระหว่างวันที่ 1 เมษายน ถึง ..." — measured
# as a new negative-slice FP when the year was optional), and "มอก.
# 2540-2555" has no month at all. Separators are literal spaces (a newline
# between tokens is two lines, not one date). Routed through the same
# เกิด-cue gate as numeric dates, so the honest DATE/DATE_OF_BIRTH split is
# preserved.
_THAI_MONTHS = (
    "มกราคม|กุมภาพันธ์|มีนาคม|เมษายน|พฤษภาคม|มิถุนายน|กรกฎาคม|สิงหาคม|กันยายน|ตุลาคม|พฤศจิกายน|ธันวาคม"
)
# Thai paperwork also writes the month abbreviated (ม.ค. ก.พ. มี.ค.), clipped
# (มกรา กุมภา) or in English, puts "เดือน" between day and month, glues the
# tokens together, and uses two-digit Buddhist years ("5 ก.พ. 56"). Each of
# those shapes left birth dates readable (recall campaign, 2026-10-24). The
# day + month + year requirement stays; abbreviations must carry their dot.
_THAI_MONTHS_CLIPPED = "มกรา|กุมภา|มีนา|เมษา|พฤษภา|มิถุนา|กรกฎา|สิงหา|กันยา|ตุลา|พฤศจิกา|ธันวา"
_THAI_MONTHS_ABBR = r"ม\.ค\.?|ก\.พ\.?|มี\.ค\.?|เม\.ย\.?|พ\.ค\.?|มิ\.ย\.?|ก\.ค\.?|ส\.ค\.?|ก\.ย\.?|ต\.ค\.?|พ\.ย\.?|ธ\.ค\.?"
_EN_MONTH_WORDS = (
    r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?"
    r"|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?(?![A-Za-z])"
)
# English writes the month first as well ("March 12, 1996", "Jan 5 1997").
_RE_DATE_EN_MONTH_FIRST = re.compile(
    # The lookahead fails fast on the many positions no month can start at.
    rf"(?=[JFMASONDjfmasond])(?<![A-Za-z])((?i:{_EN_MONTH_WORDS}) ?(\d{{1,2}}),? ?\d{{4}})(?!\d)"
)
_RE_DATE_THAI_MONTH = re.compile(
    rf"(?<!\d)(?<!\d\.)(\d{{1,2}} ?(?:เดือน ?)?(?:{_THAI_MONTHS}|{_THAI_MONTHS_CLIPPED}|{_THAI_MONTHS_ABBR}"
    rf"|(?i:{_EN_MONTH_WORDS}))"
    rf",? ?(?:(?:พ\.?ศ\.?|ค\.?ศ\.?|B\.?E\.?) ?)?(?:\d{{4}}|\d{{2}}))(?!\d)"
)
# Short Thai months ("12 ส.ค. 2533"). The CRF finds most of them, but not
# when a form label is glued to the day. A two-digit year is too loose to
# mask on its own ("3 พ.ค. 15.00 น."), so step 7c takes it only after a
# birth cue.
_THAI_MONTH_ABBRS = (
    r"ม\.?ค\.?|ก\.?พ\.?|มี\.?ค\.?|เม\.?ย\.?|พ\.?ค\.?|มิ\.?ย\.?"
    r"|ก\.?ค\.?|ส\.?ค\.?|ก\.?ย\.?|ต\.?ค\.?|พ\.?ย\.?|ธ\.?ค\.?"
)
_RE_DATE_THAI_ABBR = re.compile(
    rf"(?<!\d)(\d{{1,2}} ?(?:{_THAI_MONTH_ABBRS}) ?(?:[พค]\.?ศ\.? ?)?(?:\d{{4}}|\d{{2}}))(?!\d)"
)
# English month names are normal on Thai passport, visa and bank paperwork
# ("13 August 2006", "Aug 13, 2006"). No letter guard before the day: a
# label glued to it ("Date of birth22 June 1993") must still match. The
# first-letter lookahead only makes the month-first branch fail fast.
_EN_MONTHS = (
    r"jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?"
    r"|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?"
)
_RE_DATE_EN_MONTH = re.compile(
    rf"(?<!\d)(\d{{1,2}}(?:st|nd|rd|th)? ?(?:{_EN_MONTHS})\.?,? ?\d{{4}}"
    rf"|(?<![A-Za-z])(?=[JFMASONDjfmasond])(?:{_EN_MONTHS})\.? \d{{1,2}}(?:st|nd|rd|th)?,? \d{{4}})"
    r"(?!\d)",
    re.IGNORECASE,
)
_DATE_DAY_RE = re.compile(r"\d{1,2}(?=\D)")
_DATE_YEAR_RE = re.compile(r"\d+\Z")


def _date_year_ok(raw: str, born: bool) -> bool:
    """A two-digit year needs a birth cue; a four-digit one must be a real year."""
    year = _DATE_YEAR_RE.search(raw).group()
    if len(year) == 2:
        return born
    return 1900 <= int(year) <= 2600


# The trailing (?!\d) is load-bearing (DET-2): without it, this pattern bit the
# first 1-4 digits of a LONGER number after a Thai-consonant abbreviation
# (e.g. "ปชช 1101...", "กทม 0812..."), and _deduplicate's earlier-start-wins
# rule then dropped the overlapping checksum-valid THAI_ID/PHONE, leaking the
# rest. A real plate never sits inside a longer digit run, so requiring a
# non-digit right boundary costs no recall. No leading (?<!\d): new-format
# plates carry a leading digit ("1กก 1234") that is re-attached AFTER matching
# (see step 8) — putting a digit-led alternative in the pattern itself loses
# to an earlier overlapping bogus match that eats the digit ("ทะเบียน 2กท":
# the rejected "น 2" consumes the 2 before the real plate can start on it).
# People also write the plate with a hyphen ("1กข-2345", "กข - 4471"). Step 8 is stricter
# with that form when no plate cue is near, because a hyphen also joins
# letters and digits in room, form and product codes.
_RE_VEHICLE_PLATE = re.compile(r"([ก-ฮ]{1,3}(?:\s*-\s*|\s*)\d{1,4})(?!\d)")
# Passport is alphanumeric, so it needs the same Thai-adjacency handling as the
# numeric PII above: \b does NOT fire between a Thai letter and "A" (both are
# word characters in Unicode regex), so a passport glued to Thai text (e.g.
# "หนังสือเดินทางเลขที่AB1234567") slipped past. Alnum-boundary lookarounds still
# reject a value embedded in a longer alphanumeric run while allowing Thai/space
# adjacency.
_RE_PASSPORT_TH = re.compile(r"(?<![A-Za-z0-9_])([A-Z]{2}\d{7})(?![A-Za-z0-9_])")
_RE_PASSPORT = re.compile(r"(?<![A-Za-z0-9_])([A-Z]{1,2}\d{6,9})(?![A-Za-z0-9_])")
_RE_STUDENT_ID = re.compile(r"(?<!\d)(\d{8,12})(?!\d)")
# Dashed student-id shape, label-gated at the call site (see step 10b).
_RE_STUDENT_ID_DASHED = re.compile(r"(?<!\d)(\d{2}-\d{2}-\d{4})(?!\d)")
_STUDENT_LABEL_RE = re.compile(
    r"(?:รหัส|เลขประจำตัว)(?:นักศึกษา|นิสิต|นักเรียน)|รหัส ?นศ\.?|student\s*(?:id|no\.?|number|code)",
    re.IGNORECASE,
)
# The value after an explicit student label (step 10c): 5-12 digits, any one
# separator or space between digits. School pupil numbers are 5-7 digits and
# university ones are written 67-102-1015 or 6710 210 157.
_RE_LABELLED_ID_RUN = re.compile(
    r"(?<!\d)(?<!\d\.)(\d(?:(?:[ \u00a0]?-[ \u00a0]?|[ \u00a0])?\d){4,11})(?![\d/])"
)
# A passport with a space or hyphen between letters and digits ("AB 1234567").
_RE_PASSPORT_SPACED = re.compile(
    r"(?<![A-Za-z0-9_])([A-Z]{1,2}(?:[ -]|[ \t]*\r?\n[ \t]*)\d{6,9})(?![A-Za-z0-9_])"
)
# Thai-format passport (two letters, seven digits) with that space, uncued.
_RE_PASSPORT_TH_SPACED = re.compile(r"(?<![A-Za-z0-9_])([A-Z]{2} \d{7})(?![A-Za-z0-9_])")
# Numeric truck/commercial plate "70-4418": plate-cued only.
_RE_PLATE_NUMERIC = re.compile(r"(?<![\d-])(\d{2}-\d{4})(?![\d-])")

# Thai address components. The NER side only ever recognises place NAMES it has
# seen (province, district), which is the LEAST identifying part of an address
# line -- "กรุงเทพมหานคร" was masked while "99 ซอยลาดพร้าว 71" went out intact.
# These patterns key on the structure instead: a label word followed by its
# value. The label itself is not captured (group 1 is the value), so the output
# still reads as an address with the identifying part removed.
# Form fields commonly separate that label and value with an ASCII or
# full-width colon (``ที่อยู่: 99`` / ``ที่อยู่：99``); keeping it outside
# group 1 preserves the exact value-only span used by text replacement.
# The ที่อยู่ label carries a closed list of fixed suffixes (ที่อยู่ปัจจุบัน /
# ที่อยู่ตามทะเบียนบ้าน / ที่อยู่ที่ติดต่อได้): each is a standard Thai form
# field whose house number previously fell through because the label was not
# adjacent to the digits. สถานที่เช่า and ที่ตั้งสำนักงานใหญ่ are the contract/
# registration variants of the same field. Closed list, not a bounded free-text
# gap — "ที่อยู่เดิมราคา 88" must never capture.
_RE_HOUSE_NO = re.compile(
    r"(?:บ้านเลขที่|เลขที่|ทะเบียนบ้าน|ที่อยู่(?:ปัจจุบัน|ตามทะเบียนบ้าน|ที่ติดต่อได้)?"
    r"|สถานที่เช่า|ที่ตั้งสำนักงานใหญ่)\s*[:：]?\s*(\d{1,4}(?:\s*[/-]\s*\d{1,4})?)(?!\d)"
)
# Some form rows start with the house number and put the street cue after it.
_RE_HOUSE_BEFORE_STREET = re.compile(
    r"(?<!\d)(\d{1,4}(?:\s*[/-]\s*\d{1,4})?)\s+(?=(?:ถนน|ถ\.|ซอย|ซ\.|ตรอก))"
)
# Condo/building rows put the room number first ("123/456 คอนโดริเวอร์ไซด์").
# Slash-form ONLY: a bare number before a building word is usually a quantity
# ("จำนวน 88 หมู่บ้าน"), but the N/M shape has no counting reading in Thai.
_RE_HOUSE_BEFORE_BUILDING = re.compile(
    r"(?<!\d)(\d{1,4}\s*/\s*\d{1,4})\s+(?=(?:คอนโด|อาคาร|หมู่บ้าน|ตึก|นิคม|หมู่))"
)
# Rural addresses lead with the house number and no label: "261 หมู่ 8
# ตำบล...", "189/38 ม.6 ต.ทุ่งหมอ". Without this the house number stayed
# readable at the head of every such address in local-administration rosters.
_RE_HOUSE_BEFORE_MOO = re.compile(
    r"(?<![\d/])(\d{1,4}(?:\s*/\s*\d{1,4})?)\s+(?=(?:หมู่|ม\.)\s*(?:ที่\s*)?\d)"
)
# Thai addresses written in English ("45/6 Moo 3, Tambon Chang Phueak, Mueang
# Chiang Mai District, Chiang Mai 50300", "Unit 3402, 34th Floor, ... Bangkok
# 10330") had no rule at all. A house or unit number, a romanized address
# word, and a postcode on the same line make one ADDRESS.
_RE_EN_ADDRESS = re.compile(
    r"(?<![\w/])((?:(?:Unit|Room|Flat|No\.?)[ \t]*)?\d{1,5}(?:/\d{1,4})?,?[ \t][^\n]{5,150}?(?<!\d)\d{5})(?!\d)"
)
_EN_ADDRESS_WORD_RE = re.compile(
    r"\b(?:Moo|Soi|Road|Rd|Tambon|Amphoe|District|Sub-?district|Khet|Khwaeng|Floor"
    r"|Tower|Building|Village|Mueang|Bangkok|Province)\b"
)
_RE_YEAR_PREFIX = re.compile(r"(?:ปี(?:งบประมาณ|ภาษี)?|พ\.?\s*ศ\.?)\s*$")
# Captures the soi/road NAME plus its number ("ลาดพร้าว 71"): the name alone
# identifies a neighbourhood and the number narrows it to one lane, so masking
# only the digits would leave the person locatable.
_RE_SOI_ROAD = re.compile(r"(?:ซอย|ซ\.|ถนน|ถ\.)\s*([ก-๛A-Za-z0-9]+(?:\s*\d{1,4})?)(?!\d)")
_ROAD_WORKS_RE = re.compile(r"คอนกรีต|ลาดยาง|ลูกรัง|คสล|แอสฟัลต์|หินคลุก|สายบ้าน|เพิ่มขึ้น")
# Industrial-estate NAME after its designator, same value-only idiom as
# _RE_SOI_ROAD — the estate name pins a workplace to one gate. The lookahead
# keeps การนิคมอุตสาหกรรมแห่งประเทศไทย (the state agency) out.
_RE_ESTATE = re.compile(r"นิคมอุตสาหกรรม\s*(?!แห่งประเทศไทย)([ก-๛A-Za-z0-9]+)")
_RE_MOO = re.compile(r"(?:หมู่ที่|หมู่|ม\.)\s*(\d{1,3})(?!\d)")
# Sub-district / district / province NAMES. The CRF recognises the well-known
# ones (it masked "กรุงเทพมหานคร") but misses the rest, and a sub-district plus
# a postal code narrows a person to a few streets. Structure again, not a
# gazetteer: whatever follows the administrative label is the value.
# The negative lookbehind is load-bearing: without it อำเภอ matched inside
# นายอำเภอ (a job title, not an address), producing an FP ADDRESS span that
# dedupe_spans then used to evict the TB NAME span the CRF had correctly found
# -- so adding an address detector made a NAME leak. Same for เขต in ผู้อำนวยการเขต.
# เขต(?!บริการ|พื้นที่): เขตพื้นที่การศึกษา is the education-service-area
# agency term (สพท.), never a residential district — no Bangkok เขต starts
# with พื้นที่, so the exception costs no recall (same closed-list pattern as
# เขตบริการ).
_RE_ADMIN_AREA = re.compile(
    # PDF text extraction splits sara am off its consonant ("ต าบล", "อ าเภอ"),
    # so both labels also accept that shape.
    r"(?:แขวง|ต(?:ำ| ?า)บล|ต\.|(?<!นาย)(?<!ปลัด)(?<!รอง)(?<!ท่าน)(?:อ(?:ำ| ?า)เภอ|เขต(?!บริการ|พื้นที่|ที่ดิน|อำนาจ|ความ|การ))|อ\.|จังหวัด|จ\.)\s*([ก-๛]{2,})"
)
# The 77 provinces — a fixed national list, not corpus tuning. A bare province
# ends most Thai addresses ("อำเภอเมือง ขอนแก่น") and no label-keyed pattern
# can reach it, so 4 of 7 gold address_varied documents shipped it unmasked.
# Adjacency-gated at the call site: only within a short window AFTER an
# admin-area capture, so a province in prose ("จะไปเที่ยวชลบุรี") never fires.
# Longest-first so สมุทรสงคราม cannot be clipped by a shorter sibling.
_PROVINCES = (
    "กระบี่",
    "กรุงเทพมหานคร",
    "กาญจนบุรี",
    "กาฬสินธุ์",
    "กำแพงเพชร",
    "ขอนแก่น",
    "จันทบุรี",
    "ฉะเชิงเทรา",
    "ชลบุรี",
    "ชัยนาท",
    "ชัยภูมิ",
    "ชุมพร",
    "เชียงราย",
    "เชียงใหม่",
    "ตรัง",
    "ตราด",
    "ตาก",
    "นครนายก",
    "นครปฐม",
    "นครพนม",
    "นครราชสีมา",
    "นครศรีธรรมราช",
    "นครสวรรค์",
    "นนทบุรี",
    "นราธิวาส",
    "น่าน",
    "บึงกาฬ",
    "บุรีรัมย์",
    "ปทุมธานี",
    "ประจวบคีรีขันธ์",
    "ปราจีนบุรี",
    "ปัตตานี",
    "พระนครศรีอยุธยา",
    "พะเยา",
    "พังงา",
    "พัทลุง",
    "พิจิตร",
    "พิษณุโลก",
    "เพชรบุรี",
    "เพชรบูรณ์",
    "แพร่",
    "ภูเก็ต",
    "มหาสารคาม",
    "มุกดาหาร",
    "แม่ฮ่องสอน",
    "ยโสธร",
    "ยะลา",
    "ร้อยเอ็ด",
    "ระนอง",
    "ระยอง",
    "ราชบุรี",
    "ลพบุรี",
    "ลำปาง",
    "ลำพูน",
    "เลย",
    "ศรีสะเกษ",
    "สกลนคร",
    "สงขลา",
    "สตูล",
    "สมุทรปราการ",
    "สมุทรสงคราม",
    "สมุทรสาคร",
    "สระแก้ว",
    "สระบุรี",
    "สิงห์บุรี",
    "สุโขทัย",
    "สุพรรณบุรี",
    "สุราษฎร์ธานี",
    "สุรินทร์",
    "หนองคาย",
    "หนองบัวลำภู",
    "อ่างทอง",
    "อำนาจเจริญ",
    "อุดรธานี",
    "อุตรดิตถ์",
    "อุทัยธานี",
    "อุบลราชธานี",
)
_RE_PROVINCE = re.compile("(" + "|".join(sorted(_PROVINCES, key=len, reverse=True)) + ")")
_PROVINCE_ADJACENCY_WINDOW = 20
_THAI_LETTER_RE = re.compile(r"[ก-๛]")
# Sibling window for the 1-digit house/moo exemption (see step 11).
_ADDR_SIBLING_WINDOW = 40
# A bare 5-digit run is far too common to mask on sight (quantities, years in
# tables, reference numbers), so the postal code is only claimed when an address
# cue sits close in front of it.
_RE_POSTAL_CODE = re.compile(r"(?<!\d)(\d{5})(?!\d)")
# HN (เวชระเบียน) is the primary identifier inside a Thai health record and is
# typically 5-9 digits -- below the 8-digit floor the generic numeric catch-all
# starts at, so it was invisible to every detector. Requires its own cue, which
# also makes the MEDICAL_ID label honest rather than a guess.
_RE_MEDICAL_ID = re.compile(
    r"(?<![A-Za-z])(?:HN|เวชระเบียน|ผู้ป่วยเลขที่)\s*[:：]?\s*(\d{4,9})(?!\d)", re.IGNORECASE
)

_RE_DRIVER_LICENSE = re.compile(r"(?<!\d)(\d{8})(?!\d)")
_RE_HOUSE_REG = re.compile(r"(?<!\d)(\d{11})(?!\d)")
_RE_LINE_ID = re.compile(
    r"(?<![A-Za-z0-9_])(?:LINE|ไลน์)[ \t]*(?:ID|ไอดี)?[ \t:：=]{0,12}"
    r"(@?[A-Za-z0-9][A-Za-z0-9._\-]{3,23})(?![A-Za-z0-9._\-])",
    re.IGNORECASE,
)
_RE_GPS = re.compile(r"(?<![\d.])(-?\d{1,2}\.\d{4,7},\s?-?\d{1,3}\.\d{4,7})(?![\d.])")
_RE_IP_V4 = re.compile(r"(?<![\d.])(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})(?!\.?\d)")
_RE_IP_V6 = re.compile(
    r"(?<![0-9A-Za-z:])("
    r"(?:[0-9A-Fa-f]{1,4}:){7}[0-9A-Fa-f]{1,4}"
    r"|(?:[0-9A-Fa-f]{1,4}:){1,7}:(?:[0-9A-Fa-f]{1,4}(?::[0-9A-Fa-f]{1,4}){0,6})?"
    r"|::(?:[0-9A-Fa-f]{1,4}(?::[0-9A-Fa-f]{1,4}){0,7})?"
    r")(?![0-9A-Za-z:])"
)
_RE_MAC = re.compile(
    r"(?<![0-9A-Za-z:\-])((?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}"
    r"|(?:[0-9A-Fa-f]{2}-){5}[0-9A-Fa-f]{2})(?![0-9A-Za-z:\-])"
)
_RE_LAND_DEED = re.compile(
    r"(?:โฉนด(?:ที่ดิน)?\s*เลขที่|เลขที่โฉนด|น\.ส\.\s*(?:3\s*[กข]?|4\s*[กขคงจ]?)\s*เลขที่)"
    r"[ \t:：]{0,20}(?<!\d)(\d{1,6})(?!\d)"
)
_JURISTIC_CUE_RE = re.compile(
    r"นิติบุคคล|ทะเบียนบริษัท|ทะเบียนพาณิชย์|เลข(?:ประจำตัว)?ผู้เสียภาษี|tax\s*id|juristic",
    re.IGNORECASE,
)
_DRIVER_CUE_RE = re.compile(
    r"ใบขับขี่|ใบอนุญาตขับขี่|ใบอนุญาตขับรถ|driv(?:er['’]?s?|ing)\s*licen[cs]e",
    re.IGNORECASE,
)
# A bare "licence no." counts only with a driving word in the same window:
# liquor, building and fishing licences carry 8-digit numbers too.
_BARE_LICENCE_CUE_RE = re.compile(r"\blicen[cs]e\s*(?:no\b|number|#)", re.IGNORECASE)
_DRIVING_WORD_RE = re.compile(r"driver|driving|ขับขี่|ขับรถ", re.IGNORECASE)
# The cue can sit a clause before the number: a long licence class name
# ("ใบอนุญาตขับรถยนต์ส่วนบุคคล ฉบับที่ ...") or a chat sentence. Past the
# normal window the gap must hold no digit, no line break and no word that
# introduces another kind of number.
_DRIVER_FAR_WINDOW = 60
_DRIVER_GAP_BLOCK_RE = re.compile(
    r"[\d\n]|ใบเสร็จ|ใบแจ้งหนี้|ใบกำกับ|ใบสั่ง|สั่งซื้อ|ออเดอร์|อ้างอิง|รหัส|บัญชี|โทร|เบอร์"
    r"|พัสดุ|สัญญา|กรมธรรม์|invoice|order|ref"
    r"|เลขรับ|แจ้ง|จำนวน|ยอด|บาท|ค่า",
    re.IGNORECASE,
)
_HOUSE_REG_CUE_RE = re.compile(r"รหัสประจำบ้าน")
_IP_CUE_RE = re.compile(
    r"IP|ไอพี|address|แอดเดรส|server|เซิร์ฟเวอร์|host|โฮสต์|router|เราเตอร์|เชื่อมต่อ|log"
)
_IP_SUPPRESS_CUE_RE = re.compile(
    r"version|เวอร์ชัน|รุ่น|build"
    r"|(?:ข้อ|มาตรา|เอกสารหมายเลข)[ \t:：]*\Z"
    r"|หนังสือที่[ \t:：]*(?:[ก-๙]{1,4}[ \t]*)?\Z",
    re.IGNORECASE,
)

_SEP_RE = re.compile(r"[-\s.()]")
# Length-preserving fold applied before scanning: Thai digits to ASCII and the
# dash look-alikes (hyphen, non-breaking hyphen, figure/en/em dash, minus) to
# "-". One character maps to one character, so match offsets stay valid.
_SCAN_FOLD = str.maketrans(
    {
        **{chr(0x0E50 + d): str(d) for d in range(10)},
        **dict.fromkeys("‐‑‒–—―−", "-"),
    }
)
_THAI_CHAR_RE = re.compile(r"[฀-๿]")

# BANK-vs-PHONE disambiguation cues. A 10-digit number starting 06-09 matches
# both the mobile PHONE and the BANK_ACCOUNT patterns, so the surrounding text
# is the only signal. `บัญชี` already covers เลขบัญชี / เลขที่บัญชี as a
# substring, so the alternation stays minimal.
# "บช." is the short form of บัญชี. "บช.น." is a police bureau, not a bank.
# "รหัสบัญชี" is a budget chart-of-accounts code and "บัญชีรายชื่อ" a name
# list, not a bank account (dev negatives 2026-10-24).
_BANK_CUE_RE = re.compile(r"(?<!รหัส)บัญชี(?!รายชื่อ|รายการ)|ธนาคาร|บช\.(?![ก-ฮ]\.)")
_THAI_ID_CUE_RE = re.compile(
    r"บัตรประชาชน|ประจำตัวประชาชน|บัตรประจำตัว|เลขประจำตัว|เลขบัตร|ปชช|citizen|ID\s*card",
    re.IGNORECASE,
)
_CARD_CUE_RE = re.compile(r"บัตร|เครดิต|เดบิต|card|visa|master|ชำระ", re.IGNORECASE)

# A digit run for step 6b: 10-19 digits, any single separator (hyphen or dot,
# optionally padded by a space) or up to two spaces between any two digits.
# Newlines and tabs never join digits: a run must not fuse two rows or cells.
_RE_DIGIT_RUN = re.compile(
    rf"(?<!\d)(?<!\d\.)(\d(?:(?:{_LINE_WRAP}|[ \u00a0]?[-.][ \u00a0]?|[ \u00a0]{{1,2}})?\d){{9,18}})(?!\d)"
)
_RUN_CHECKSUM_SCORE = 1.01
_RUN_FRAGMENT_TYPES = frozenset({"PHONE", "BANK_ACCOUNT", "ID_NUMBER", "STUDENT_ID"})


# Bank cues for digit runs: the full words plus the abbreviations forms and
# tables use (ธ.กรุงเทพ, ธ.ก.ส., บ/ช, A/C). "ธ." before "ค." is December.
_BANK_RUN_CUE_RE = re.compile(
    r"(?<!รหัส)บัญชี(?!รายชื่อ|รายการ)|ธนาคาร|บ/ช|ธ\.(?!ค\.)(?=[ก-ฮ])|a/c|acc(?:oun)?t|bank",
    re.IGNORECASE,
)
# Thai bank-statement layout: branch, type digit(s), running number, check
# digit(s) — "022-4-0998198-8". National IDs are 1-4-5-2-1 and never match.
_BANK_LAYOUT_RE = re.compile(r"\d{3}-\d{1,2}-\d{5,9}-\d{1,2}")


# Header cells that type a roster column (step 14). Student labels are tested
# before the national-ID one because both contain "ประจำตัว".
_TABLE_HEADER_TYPES = (
    (
        re.compile(
            r"(?:รหัส|เลขประจำตัว) ?(?:นักศึกษา|นิสิต|นักเรียน|นศ\.?)|student\s*(?:id|no|code|number)"
            r"|enrol+ment\s*(?:id|no|code|number)",
            re.I,
        ),
        "STUDENT_ID",
    ),
    # A person-name column, read by name_context; tested before the account
    # rule so "ชื่อบัญชี" (account holder) stays a name column.
    (
        re.compile(
            r"ชื่อ ?[-–]? ?(?:นาม)?สกุล|ชื่อและ(?:นาม)?สกุล|^ชื่อ(?:ผู้|นัก|บัญชี)|^ชื่อ$"
            r"|^(?:full\s*)?name$|^student(?:\s*name)?$|^ผู้สมัคร$|^ผู้เข้าสอบ$",
            re.I,
        ),
        "NAME",
    ),
    (re.compile(r"ประจำตัวประชาชน|บัตรประชาชน|ปชช|citizen", re.I), "THAI_ID"),
    (re.compile(r"บัญชี|account", re.I), "BANK_ACCOUNT"),
    (re.compile(r"เกิด|birth", re.I), "DATE_OF_BIRTH"),
    (re.compile(r"โทร|เบอร์|มือถือ|phone|mobile|\btel\b", re.I), "PHONE"),
    (re.compile(r"หนังสือเดินทาง|passport", re.I), "PASSPORT"),
    (
        re.compile(r"ทะเบียน(?:รถ)?(?!บ้าน|ราษฎร|สมรส|การค้า|พาณิชย์|นิติ)|plate", re.I),
        "VEHICLE_PLATE",
    ),
)
# Schools shorten the student-code header to a bare เลขประจำตัว / รหัส / ID
# column. It names a student code only in a school document, and only on
# rows that name a person by title: a course list's รหัส column does not.
_BARE_ID_HEADER_RE = re.compile(r"เลขประจำตัว|รหัส(?:ผู้สมัคร|ประจำตัว)?|ID", re.I)
_SCHOOL_CONTEXT_RE = re.compile(
    r"นักเรียน|นักศึกษา|นิสิต|โรงเรียน|วิทยาลัย|ด\.ช\.|ด\.ญ\.|เด็กชาย|เด็กหญิง"
    r"|ปีการศึกษา|ภาคเรียน|หลักสูตร|สาขาวิชา"
    r"|\b(?:students?|school|college|university|faculty)\b",
    re.I,
)
_ROW_TITLE_RE = re.compile(
    r"นางสาว|นาง|นาย|น\.ส\.|ด\.ช\.|ด\.ญ\.|เด็กชาย|เด็กหญิง|\bMrs?\.|\bMs\.|\bMiss\b"
)
_WEAK_STUDENT = "STUDENT_ID?"
_SPACE_COLUMN_RE = re.compile(r" {2,}")
# How far another address part may sit from an area label (step 11).
_ADMIN_NEIGHBOUR_WINDOW = 40
_RE_POSTCODE_LIKE = re.compile(r"(?<!\d)[1-9]\d{4}(?!\d)")
# Agency names glued directly in front of an administrative label (step 11).
_AGENCY_BEFORE_LABEL_RE = re.compile(
    r"(?:องค์การบริหารส่วน|เทศบาล(?:นคร|เมือง)?|ศาล|ที่ว่าการ|สาธารณสุข|สำนักงาน|ปลัด|นายก|กำนัน)$"
)
# A whole cell that is one identifier: 4-15 digits, single hyphens or spaces.
_CELL_ID_RE = re.compile(r"\d(?:[ -]?\d){3,14}")
# Phone, passport and plate cells under their typed columns (step 14).
_CELL_PHONE_RE = re.compile(r"\+?\(?\d[\d \-().]{7,16}")
_CELL_PASSPORT_RE = re.compile(r"[A-Z]{1,2} ?\d{6,9}")
_CELL_PLATE_RE = re.compile(r"\d?[ก-ฮ]{1,3}[ -]?[1-9]\d{0,3}(?!\d)")
_ROW_NUMBER_RE = re.compile(r"\d{1,4}\.?")


def _table_header_type(cell: str) -> str | None:
    for rx, ctype in _TABLE_HEADER_TYPES:
        if rx.search(cell):
            return ctype
    return None


def _table_cells(line: str, line_start: int, sep: str) -> list[tuple[int, int, str]]:
    cells = []
    if sep == "  ":
        for cm in re.finditer(r"\S+(?: \S+)*", line):
            cells.append((line_start + cm.start(), line_start + cm.end(), cm.group()))
    else:
        offset = line_start
        for raw in line.split(sep):
            lead = len(raw) - len(raw.lstrip())
            cells.append((offset + lead, offset + len(raw.rstrip()), raw.strip()))
            offset += len(raw) + 1
    return cells


def _typed_table_cells(text: str):
    """Yield (start, end, column type) for cells under a typed header column.

    A table is a header line (no 4-digit run, at least one cell naming a known
    column) followed by rows split by "|", tabs or runs of spaces. A row may
    use a different separator than its header when the cell count matches.
    A row with fewer cells was wrapped by the PDF copy: a line that starts
    with a row number holds the left-hand columns, its continuation line the
    right-hand ones. A line with no separator ends the table.
    """
    school: bool | None = None  # looked up once, only for a bare-code header
    header: tuple[int, list[str | None]] | None = None
    pos = 0
    for line in text.split("\n"):
        line_start = pos
        pos += len(line) + 1
        # Inside a table one separator is enough: a wrapped row's tail.
        least = 1 if header else 2
        if line.count("|") >= least:
            sep = "|"
        elif line.count("\t") >= least:
            sep = "\t"
        elif len(_SPACE_COLUMN_RE.findall(line.strip())) >= least:
            sep = "  "  # columns aligned with runs of spaces (copied from PDF)
        else:
            header = None
            continue
        cells = _table_cells(line, line_start, sep)
        if not re.search(r"\d{4}", line):
            types = []
            for c in cells:
                ctype = _table_header_type(c[2])
                if ctype is None and _BARE_ID_HEADER_RE.fullmatch(c[2]):
                    if school is None:
                        school = bool(_SCHOOL_CONTEXT_RE.search(text))
                    ctype = _WEAK_STUDENT if school else None
                types.append(ctype)
            if any(types):
                header = (len(cells), types)
                continue
        if header is None:
            continue
        count, types = header
        if len(cells) == count:
            row_types = types
        elif len(cells) < count and _ROW_NUMBER_RE.fullmatch(cells[0][2]):
            row_types = types[: len(cells)]
        elif len(cells) < count:
            row_types = types[count - len(cells) :]
        else:
            continue
        titled = bool(_ROW_TITLE_RE.search(line))
        for (s, t, _), ctype in zip(cells, row_types):
            if ctype == _WEAK_STUDENT:
                ctype = "STUDENT_ID" if titled else None
            if ctype is not None and t > s:
                yield s, t, ctype


def _span_entity(data_type: str, start: int, end: int, text: str, score: float) -> Entity:
    return Entity(
        entity_id=str(uuid.uuid4()),
        redact_type="FP",
        data_type=data_type,
        span=(start, end),
        score=score,
        original_text=text[start:end],
    )


def _classify_run(text: str, start: int, end: int) -> tuple[str, float] | None:
    """What a digit run proves: a checksum, a cue in front, or a bank layout."""
    value = text[start:end]
    raw = re.sub(r"\D", "", value)
    n = len(raw)
    if n < 10:
        return None
    ctx = text[max(0, start - _CUE_WINDOW) : start]
    if n == 13 and is_valid_thai_id(raw):
        # A 13-digit Visa can pass the ID check digit too; then a card cue
        # nearer than any ID cue decides.
        if (
            _card_network_ok(raw, ctx)
            and _luhn_check(raw)
            and _rightmost_cue(_CARD_CUE_RE, ctx) > _rightmost_cue(_THAI_ID_CUE_RE, ctx)
        ):
            return "CREDIT_CARD", _RUN_CHECKSUM_SCORE
        return "THAI_ID", _RUN_CHECKSUM_SCORE
    if _card_network_ok(raw, ctx) and _luhn_check(raw):
        return "CREDIT_CARD", _RUN_CHECKSUM_SCORE
    if n == 13 and _rightmost_cue(_THAI_ID_CUE_RE, ctx) >= 0:
        # Recall-first: a cued 13-digit number with a mistyped check digit
        # still identifies the person.
        return "THAI_ID", 0.9
    if n <= 15 and not (n == 10 and raw[0] == "0" and raw[1] in "6789"):
        if _rightmost_cue(_BANK_RUN_CUE_RE, ctx) >= 0:
            return "BANK_ACCOUNT", 1.0
        if _BANK_LAYOUT_RE.fullmatch(re.sub(r"[ \t]", "", value)):
            return "BANK_ACCOUNT", 0.95
    return None


def _card_network_ok(raw: str, ctx: str) -> bool:
    """Issuer prefix and length of a real card network.

    Mastercard's 2221-2720 series shares its first digits with Buddhist-era
    years (2569 ...), the usual lead of Thai document numbers, so that series
    also needs a card cue in front.
    """
    n = len(raw)
    if raw[0] == "4":
        return n in (13, 16, 19)
    if raw[:2] in ("51", "52", "53", "54", "55"):
        return n == 16
    if 2221 <= int(raw[:4]) <= 2720:
        return n == 16 and _rightmost_cue(_CARD_CUE_RE, ctx) >= 0
    if raw[:2] in ("34", "37"):
        return n == 15
    if 3528 <= int(raw[:4]) <= 3589 or raw[:2] == "62" or raw[:4] == "6011" or raw[:2] == "65":
        return 16 <= n <= 19
    if raw[:2] in ("36", "38"):
        return n == 14
    return False


_PHONE_CUE_RE = re.compile(r"โทรศัพท์|โทร|เบอร์|มือถือ|ติดต่อ")
_CARD_CUE_RE = re.compile(r"บัตรเครดิต|บัตรเดบิต|credit\s*card|debit\s*card", re.IGNORECASE)
_PERSON_ID_CUE_RE = re.compile(r"บัตรประชาชน|เลขประจำตัวประชาชน|เลขผู้เสียภาษี")

# Honest-label cues (Horizon-2 #10). "เกิด" as substring covers วันเกิด /
# เกิดวันที่ / เกิดเมื่อ — but NOT เกิดเหตุ/เหตุเกิด, which are incident
# phrasings that never introduce a birth date (a traffic-accident date was
# labeled a birthday and the surrogate generator fabricated a fake DOB for an
# accident report). English birth labels (date of birth / DOB) are a real
# register on Thai visa/passport paperwork. Student/passport cues gate the
# wide catch-alls so a business PO/invoice number stops masquerading as a
# passport or student id -- it is still masked, as the generic ID_NUMBER.
# เกิดขึ้น means "happened", so it is not a birth cue either. The เกด forms
# are วันเกิด / เกิดวันที่ / เกิดเมื่อ after OCR dropped the marks above the
# line; they need the neighbour word because เกด alone is also a word.
_BIRTH_CUE_RE = re.compile(
    r"(?<!เหตุ)เกิด(?!เหตุ|ขึ้น)|(?:วั?น|ปี?)เกด|เกด(?:วั?นท|เม)"
    r"|date of birth|birth\s?da(?:te|y)|\bborn\b|\bd\.?o\.?b\b",
    re.IGNORECASE,
)
# Address cue for the postal code. The window is wider than _CUE_WINDOW because
# a postal code sits at the END of the address line, so the nearest cue is a
# whole district/province name away ("แขวงวังทองหลาง กรุงเทพมหานคร 10310").
# The abbreviated labels (จ. อ. ต.) end most addresses in forms and rosters
# ("อ.ไชยา จ.สุราษฎร์ธานี 84110"); only a Thai letter may follow the dot.
_POSTAL_CUE_RE = re.compile(
    r"รหัสไปรษณีย์|จังหวัด|แขวง|ตำบล|อำเภอ|เขต(?!บริการ)|กรุงเทพ|ที่อยู่|(?<![ก-๛])[จอต]\.(?=[ก-ฮ])"
)
_POSTAL_CUE_WINDOW = 45
# Two or more OTHER bare five-digit groups this close mean an enumeration —
# but only when nothing except enumeration glue (whitespace, comma, slash,
# และ/หรือ) sits between the codes. Thai words between them mean distinct
# addresses sharing one line ("แขวงบางรัก 10500 ตำบลสุเทพ 50200 ..."), where
# every code is real PII — the adversarial review caught the middle one
# shipping unmasked under a distance-only sibling rule.
_POSTAL_SIBLING_WINDOW = 25
_POSTAL_GLUE_RE = re.compile(r"(?:\s|,|/|และ|หรือ)*")
# Cues that mean "this number identifies an enrolled person". นักเรียน/ผู้เรียน
# were missing, so a school pupil's id fell through to the generic ID_NUMBER
# while a university student's did not. Bare "รหัส" is deliberately NOT here: it
# also labels รหัสสินค้า / รหัสวิชา / รหัสหลักสูตร / รหัสไปรษณีย์, and those are
# still masked as ID_NUMBER anyway, so admitting them would buy no redaction
# safety and cost an honest label.
_STUDENT_CUE_RE = re.compile(
    r"รหัสนักศึกษา|รหัสนิสิต|นักศึกษา|นิสิต|นักเรียน|ผู้เรียน|student|ผู้เข้าสอบ|อาจารย์ที่ปรึกษา",
    re.IGNORECASE,
)
# Compound code words: "รหัสX" names a non-student code and blocks every
# student tier, even with education words nearby (a course code in a syllabus
# is still a course code). Kept literal and short on purpose — each entry is a
# distinct document-field name, not a topic word.
_STUDENT_BLOCKER_RE = re.compile(
    r"รหัส(?:ราย)?วิชา|รหัสหลักสูตร|รหัสเอกสาร|รหัสพนักงาน|รหัสอ้างอิง|รหัสชำระ"
    r"|รหัสสินค้า|รหัสรายการ|รหัสสั่งซื้อ|รหัสโครงการ|รหัสครุภัณฑ์|รหัสผ่าน"
)
# Bare id-introducers for tier 3. \bid\b needs the ASCII boundary so it does
# not fire inside "paid"/"provider".
_STUDENT_INTRO_RE = re.compile(r"รหัสประจำตัว|เลขประจำตัว|รหัส|\bid\b", re.IGNORECASE)
# Education-context tokens: deliberately the narrow list that survived the
# adversarial review — no คณะ (คณะกรรมการ), no วิชา alone (วิชาชีพ/วิชาการ),
# no bare สอบ (civil-service exams), no มหาวิทยาลัย/โรงเรียน (ambient org
# context), no ทะเบียน (vehicle/civil registries), no คัดเลือก (hiring).
_EDU_CONTEXT_RE = re.compile(
    r"นักศึกษา|นิสิต|นักเรียน|ผู้เรียน|student|ลงทะเบียนเรียน|ภาคเรียน|สหกิจศึกษา"
    r"|หน่วยกิต|ขาดเรียน|ค่าเทอม|สำเร็จการศึกษา|อาจารย์ที่ปรึกษา|ชั้นปี|เกรดเฉลี่ย"
    r"|ที่นั่งสอบ|สอบสัมภาษณ์|ทุนวิจัย",
    re.IGNORECASE,
)
_STUDENT_PERSON_WINDOW = 60  # tier 1: person cue before the digits
_STUDENT_AFTER_WINDOW = 45  # tier 2: person cue after the digits
_STUDENT_INTRO_WINDOW = 20  # tier 3: introducer must be this close, same line
_EDU_WINDOW = 120  # Keep all rows tied to the SDK's accepted interview heading.
# Words that introduce a number which is not a student identifier. A bare
# person-word is weak evidence: "นักเรียนสั่งซื้อสินค้ารหัส 88910423" is an
# order number in a sentence about a pupil. Same nearest-cue-wins rule as the
# bank/phone and bank/student pairs above -- whichever cue sits closer to the
# digits decides what they are.
_NON_STUDENT_NUM_CUE_RE = re.compile(
    r"ราคา|ยอด|จำนวนเงิน|ใบเสร็จ|ใบแจ้งหนี้|ใบกำกับ|สินค้า|สั่งซื้อ|คำสั่งซื้อ|ออเดอร์|invoice|order",
    re.IGNORECASE,
)
_PASSPORT_CUE_RE = re.compile(r"พาสปอร์ต|หนังสือเดินทาง|passport", re.IGNORECASE)

# A KNOWN document-code prefix glued straight onto the digits
# ("PO-2569-004512", "SKU-8891042376") marks the whole token as one
# organizational code. A closed list, one entry per observed false positive —
# NOT any letters- prefix: the adversarial review (2026-08-03) showed the
# generic form silences real accounts written as SCB-/KBANK-/A/C-<digits> in
# payment chat and org-issued personal ids (EMP-...), which keep the
# recall-first base behavior instead. Checksum-backed types are never
# affected either way.
_GLUED_CODE_PREFIX_RE = re.compile(r"(?:PO|RC|TX|SKU|ITM)-\Z", re.IGNORECASE)
_GLUED_PREFIX_LOOKBACK = 12


def _glued_code_prefix(text: str, start: int) -> bool:
    return bool(_GLUED_CODE_PREFIX_RE.search(text[max(0, start - _GLUED_PREFIX_LOOKBACK) : start]))


# Field labels that introduce an organizational number (procurement project,
# ISSN serial, patent application) — full field names, not topic words, the
# same philosophy as the student blockers (bare โครงการ AND bare สิทธิบัตร
# are topic words and deliberately absent: "เงินรางวัลสิทธิบัตรจะโอนเข้า
# <บัญชี>" is a royalty transfer, caught by the adversarial review when the
# first cut used the bare word). Nearest-cue-wins against the bank cue.
# Unlike the recall-first ID_NUMBER demotions, these labels are positive
# evidence the number identifies a document, so nothing is emitted at all.
_ORG_NUM_CUE_RE = re.compile(r"เลขที่โครงการ|ISSN|คำขอรับสิทธิบัตร|สิทธิบัตรเลขที่", re.IGNORECASE)


def _org_number_cued(text: str, start: int) -> bool:
    ctx = text[max(0, start - _CUE_WINDOW) : start]
    org = _rightmost_cue(_ORG_NUM_CUE_RE, ctx)
    return org >= 0 and org > _rightmost_cue(_BANK_CUE_RE, ctx)


def _cue_before(cue_re: re.Pattern, text: str, start: int) -> bool:
    return bool(cue_re.search(text[max(0, start - _CUE_WINDOW) : start]))


def _driver_cue_before(text: str, start: int) -> bool:
    """A licence cue in the normal window, or further back across a clean gap."""
    if _cue_before(_DRIVER_CUE_RE, text, start):
        return True
    if _cue_before(_BARE_LICENCE_CUE_RE, text, start) and _cue_before(
        _DRIVING_WORD_RE, text, start
    ):
        return True
    ctx = text[max(0, start - _DRIVER_FAR_WINDOW) : start]
    cue = _rightmost_cue(_DRIVER_CUE_RE, ctx)
    return cue >= 0 and not _DRIVER_GAP_BLOCK_RE.search(ctx[cue:])


def _skip_glued_phone(text: str, start: int) -> int:
    """Return where the e-mail really starts when a phone is glued in front.

    Text taken from a PDF can lose the gap between two fields
    ("0812345678somchai@x.com"). The e-mail pattern then takes the phone as
    part of the address and the phone loses its own span. Only a full phone
    followed by a letter is split off; "0812345678@x.com" stays one address.
    """
    for pattern in (_RE_PHONE_MOBILE, _RE_PHONE_LANDLINE):
        phone = pattern.match(text, start)
        if phone and text[phone.end(1) : phone.end(1) + 1].isalpha():
            return phone.end(1)
    return start


# A vehicle plate glued to Thai text (e.g. "ทะเบียนรถขก 4471") is normally
# suppressed by the mid-word guard below, which rejects any plate preceded by a
# Thai char. A plate cue in the ~15 chars before the match marks a real plate
# and relaxes that guard.
_PLATE_CUE_RE = re.compile(r"ทะเบียน")
_PLATE_CUE_WINDOW = 15
# ทะเบียน continued by one of these words is a civil-registration compound
# (ทะเบียนบ้าน / ทะเบียนสมรส / ทะเบียนราษฎร / ทะเบียนหย่า), a closed class
# that never introduces a plate. Such an occurrence must not cue: it relaxed
# the mid-word guard and turned house numbers into plates ("ทะเบียนบ้าน 203"
# -> "น 203"). Any unblocked occurrence in the window still cues, so a second
# ทะเบียนรถ beside a blocked compound wins.
_PLATE_CUE_BLOCKED_CONTINUATIONS = ("บ้าน", "สมรส", "ราษฎร", "หย่า")
# Uncued-only word-lead stopwords: all-consonant Thai prose words that
# precede a number (amounts, exit times, copy counts). One entry per observed
# false positive, same closed-list philosophy as _GLUED_CODE_PREFIX_RE.
# Unlike _PLATE_STOPWORDS these ARE relaxed by a cue, because a 3-letter
# motorcycle series can legally spell them ("ทะเบียน ยอด 1234").
# "รอบ 6 เดือน" joins the prose word-leads (dev negatives 2026-10-24). Two-
# letter words stay out of this list: every consonant pair is a legal plate
# series (1กก 1234), so "ลด 30%" is rejected by its percent sign instead.
_PLATE_UNCUED_LEAD_STOPWORDS = frozenset({"ยอด", "ออก", "รวม", "รอบ"})
_PLATE_UNIT_AFTER_RE = re.compile(
    r"[ \t]*(?:นาที|ชั่วโมง|ชม\.|วินาที|วัน(?!ที่)|สัปดาห์|เดือน|ปี|บาท|กิโล|กม\.|เมตร|ซม\.|มม\."
    r"|กรัม|ลิตร|องศา|คน|ราย|ครั้ง|หน่วย|ชิ้น|เครื่อง|ฉบับ|แผ่น|ตัน|ไร่)"
)
# A plate is below the checksum-backed types (1.0) and above the generic
# numeric catch-alls (0.8). The re-attached new-format variant sits a hair
# above a plain plate so it wins `_deduplicate` against the candidate whose
# trailing digit it just claimed — see step 8.
_PLATE_SCORE = 0.9
_PLATE_REATTACHED_SCORE = 0.91
# An uncued hyphen form must look like a car plate: two letters, then three
# or four digits or a leading series digit. A code label in front, or a
# month or era abbreviation as the letters ("ตค-2568"), means it is not one.
_PLATE_CODE_LABEL_RE = re.compile(
    r"(?:รหัส[ก-๛]{0,12}|สินค้า|รุ่น|แบบ|ห้อง|ข้อ|มาตรา|เลขที่|ฉบับที่|งวด"
    r"|วิชา|ทางหลวง|ล็อต|หมวด|แปลง|คดี[ก-๛]{0,6}|เครื่อง)[ \t:：]*\Z"
)
_PLATE_HYPHEN_NON_SERIES = frozenset(
    {"มค", "กพ", "พค", "กค", "สค", "กย", "ตค", "พย", "ธค", "พศ", "คศ"}
)


def _uncued_hyphen_plate(text: str, start: int, raw: str, lead: re.Match | None) -> bool:
    if lead is None or len(lead.group()) != 2 or lead.group() in _PLATE_HYPHEN_NON_SERIES:
        return False
    series_digit = (
        start > 0 and text[start - 1].isdigit() and (start < 2 or not text[start - 2].isdigit())
    )
    if not series_digit and len(raw) - raw.index("-") - 1 < 3:
        return False
    label_end = start - 1 if series_digit else start
    return not _PLATE_CODE_LABEL_RE.search(text[max(0, label_end - 24) : label_end])


def _plate_cue_before(text: str, start: int) -> bool:
    """A plate cue in the window whose continuation is not civil registration."""
    for cue in _PLATE_CUE_RE.finditer(text, max(0, start - _PLATE_CUE_WINDOW), start):
        if not text.startswith(_PLATE_CUE_BLOCKED_CONTINUATIONS, cue.end()):
            return True
    return False


# "ป้าย" is how a plate is named in prose. It only cues when it sits directly
# against the plate, so a sign-price sentence does not unlock a word-lead.
_PLATE_SIGN_CUE_RE = re.compile(r"ป้าย(?:ทะเบียน|รถ)?[ \t]*$")


def _plate_sign_cue(text: str, start: int) -> bool:
    window = text[max(0, start - 12) : start]
    return _PLATE_SIGN_CUE_RE.search(window) is not None


# A cue glued straight onto the plate lets [ก-ฮ]{1,3} eat the cue word's own
# tail consonant ("ทะเบียนรถขก 4471" -> "ถขก 4471"): over-masking, but the
# wrong left edge. The full cue-word forms locate where the cue really ends so
# the overlap can be trimmed off the match.
_PLATE_CUE_TRIM_RE = re.compile(r"ทะเบียน(?:รถ(?:ยนต์|จักรยานยนต์)?)?")


def _trim_glued_plate_cue(text: str, start: int, end: int) -> int:
    """Return the plate start with any glued cue-word overlap removed."""
    for cue in _PLATE_CUE_TRIM_RE.finditer(text, max(0, start - _PLATE_CUE_WINDOW), end):
        if cue.start() <= start < cue.end() <= end and _PLATE_LEAD_RE.match(text[cue.end() : end]):
            return cue.end()
    return start


# The loose plate pattern ([ก-ฮ]{1,3}\s*\d{1,4}) also matches common Thai
# locality words that are all-consonant and precede a number -- most notably
# "ซอย N" (Soi/lane N) in addresses. Reject a match whose leading consonant run
# is such a word; real plate prefixes (กข, ถขก, ...) are not words.
_PLATE_STOPWORDS = frozenset({"ซอย", "ถนน"})
# Ministry/agency abbreviations used in Thai government document references
# ("ที่ ศธ 0521/..."). Uncued plate-shaped matches with these prefixes are
# document numbers; an explicit plate cue overrides (they are also legal
# plate letter pairs).
_MINISTRY_DOC_CODES = frozenset(
    {
        "ศธ",
        "กค",
        "มท",
        "นร",
        "สธ",
        "กษ",
        "ตช",
        "อว",
        "คค",
        "ทส",
        "พณ",
        "รง",
        "วธ",
        "พม",
        "ยธ",
        "ดศ",
        "กต",
        "กห",
        "ปช",
    }
)
_PLATE_LEAD_RE = re.compile(r"[ก-ฮ]{1,3}")
# Look back this many characters. Thai runs words together with no spaces, and
# the disambiguating cue can sit a whole clause before the number (e.g.
# "บัญชีธนาคารกสิกรไทย เลขที่ 0731122334"), so the window is generous.
_CUE_WINDOW = 30


# ---------------------------------------------------------------------------
# Main detector
# ---------------------------------------------------------------------------


@reads_ascii_separators
def detect_fp(text: str) -> list[Entity]:
    """
    Detect format-preserving PII entities in text using regex + checksum.

    Returns list of Entity objects (redact_type="FP", score=1.0).
    Sorted by span start (ascending).
    Deduplicated: no overlapping spans (keep highest-score; for same score, keep first).
    Span chokepoint: reject any span where (end - start) < 2 chars.
    """
    # Every pattern below scans a length-preserving view with Thai digits and
    # dash look-alikes folded to ASCII, so ๐๘๑-๒๓๔-๕๖๗๘ and 081–234–5678 are
    # the same number as 081-234-5678. Spans index both strings identically;
    # original_text is restored from the document at the end.
    original = text
    text = text.translate(_SCAN_FOLD)
    candidates: list[Entity] = []

    # 1. THAI_ID
    for m in _RE_THAI_ID.finditer(text):
        raw = _SEP_RE.sub("", m.group(1))
        # Real IDs are written with all four separators or none. A partial set
        # usually means two numbers one space apart ("0812345678 065-3-...")
        # that pass the check digit by chance; irregular real IDs are still
        # caught by the digit-run pass (6b).
        seps = _SEP_RE.findall(m.group(1))
        if seps and (len(seps) != 4 or len(set(seps)) != 1):
            continue
        if len(raw) == 13 and is_valid_thai_id(raw):
            candidates.append(_make_entity("THAI_ID", m, text, score=1.0))

    # 2. CREDIT_CARD
    for m in _RE_CREDIT_CARD.finditer(text):
        raw = _SEP_RE.sub("", m.group(1))
        if 13 <= len(raw) <= 16 and _luhn_check(raw):
            start, end = m.span(1)
            context = text[max(0, start - _CUE_WINDOW) : start]
            card_cued = _rightmost_cue(_CARD_CUE_RE, context) > _rightmost_cue(
                _PERSON_ID_CUE_RE, context
            )
            if len(raw) < 16 and not card_cued:
                continue
            # A shorter checksum-valid ID prefix must not uncover the card's
            # suffix. Equal spans retain THAI_ID unless the nearer cue is card.
            candidates = [
                e
                for e in candidates
                if not (
                    e.data_type == "THAI_ID"
                    and e.span[0] == start
                    and (e.span[1] < end or (e.span[1] == end and card_cued))
                )
            ]
            candidates.append(_make_entity("CREDIT_CARD", m, text, score=1.0))

    # 3. IBAN
    for m in _RE_IBAN.finditer(text):
        if _iban_check(m.group(1)):
            candidates.append(_make_entity("IBAN", m, text, score=1.0))

    # 4. EMAIL
    for m in _RE_EMAIL.finditer(text):
        start, end = m.span(1)
        candidates.append(_entity_at("EMAIL", text, _skip_glued_phone(text, start), end))

    # 5. PHONE (mobile, landline, international)
    for pattern in (_RE_PHONE_MOBILE, _RE_PHONE_LANDLINE, _RE_PHONE_INTL):
        for m in pattern.finditer(text):
            # A lone last digit after a longer group is a check digit (ISBN-10
            # "0-736-19582-3", bank "065-3-76137-1"); phones never end that
            # way. Digits written one per box ("0 8 1 2 ...") still count.
            groups = re.findall(r"\d+", _RE_PHONE_EXT_TAIL.sub("", m.group(1)))
            if len(groups) >= 2 and len(groups[-1]) == 1 and len(groups[-2]) >= 3:
                continue
            candidates.append(_make_entity("PHONE", m, text, score=1.0))
    for m in _RE_PHONE_BARE66.finditer(text):
        ctx = text[max(0, m.start(1) - _CUE_WINDOW) : m.start(1)]
        if _rightmost_cue(_PHONE_CUE_RE, ctx) >= 0:
            candidates.append(_make_entity("PHONE", m, text, score=1.0))

    # 6. BANK_ACCOUNT (two patterns). Both shapes match any contiguous
    # 10-digit run, uncued, at 1.0 — which fabricated a bank account out of
    # "รหัส <10 digits>" (a coded reference that is anything BUT an account:
    # the writer just called it a code). When a bare id-introducer directly
    # precedes the digits, no bank cue is in the window, and the student tiers
    # produce nothing either, emit the honest ID_NUMBER instead. When the
    # student tiers DO fire, still emit BANK_ACCOUNT and let
    # _disambiguate_bank_student resolve the pair by cue distance.
    # A partially separated match (separators in positions that are neither
    # the full Thai xxx-x-xxxxx-x layout nor the xxxxxxx-xxx shape) is a
    # formatted document number, not an account format — "2569-004512" is a
    # year-prefixed receipt number. Without a bank cue it is demoted to the
    # honest ID_NUMBER (still masked, per recall-first: an outright rejection
    # would leave hand-separated real accounts completely unmasked).
    for pattern in (_RE_BANK_ACCOUNT_1, _RE_BANK_ACCOUNT_2):
        for m in pattern.finditer(text):
            start = m.start(1)
            line_start = text.rfind("\n", 0, start) + 1
            intro_ctx = text[max(line_start, start - _STUDENT_INTRO_WINDOW) : start]
            bank_cued = _rightmost_cue(_BANK_CUE_RE, text[max(0, start - _CUE_WINDOW) : start]) >= 0
            if not bank_cued and (_glued_code_prefix(text, start) or _org_number_cued(text, start)):
                continue
            if not bank_cued and _bank_separators_nonstandard(m.group(1)):
                candidates.append(_make_entity("ID_NUMBER", m, text, score=0.8))
            elif (
                not bank_cued
                and _STUDENT_INTRO_RE.search(intro_ctx)
                and not _STUDENT_BLOCKER_RE.search(intro_ctx)
                and _student_evidence(text, start, m.end(1)) is None
            ):
                candidates.append(_make_entity("ID_NUMBER", m, text, score=0.8))
            else:
                candidates.append(_make_entity("BANK_ACCOUNT", m, text, score=1.0))

    # 6b. Long digit runs grouped any way at all. The fixed-shape patterns
    # above miss card numbers of 13-19 digits, Amex 4-6-5 grouping, dotted or
    # doubly spaced groups, 11-15 digit bank accounts and national IDs spaced
    # digit by digit; each left the whole number readable. A run is classified
    # by what it can prove: a valid national-ID or card checksum (scored just
    # above 1.0 so a shorter fixed-shape fragment cannot evict it and leave
    # the remainder readable), else an ID or bank cue in front.
    # Table columns are often separated by two spaces, which the run pattern
    # also accepts inside a number; a run that proves nothing as a whole is
    # split at those gaps and every contiguous window of pieces is tried,
    # longest first.
    run_spans: list[tuple[int, int]] = []
    for m in _RE_DIGIT_RUN.finditer(text):
        start, end = m.start(1), m.end(1)
        found = _classify_run(text, start, end)
        if found is not None:
            candidates.append(_span_entity(found[0], start, end, text, found[1]))
            run_spans.append((start, end))
            continue
        pieces = [
            (start + p.start(), start + p.end()) for p in re.finditer(r"\S+(?: \S+)*", m.group(1))
        ]
        if len(pieces) < 2:
            continue
        taken: list[tuple[int, int]] = []
        windows = [(i, j) for i in range(len(pieces)) for j in range(i, len(pieces))]
        for i, j in sorted(windows, key=lambda w: w[0] - w[1]):
            s, t = pieces[i][0], pieces[j][1]
            if any(s < b and a < t for a, b in taken):
                continue
            found = _classify_run(text, s, t)
            if found is not None:
                taken.append((s, t))
                run_spans.append((s, t))
                candidates.append(_span_entity(found[0], s, t, text, found[1]))
    # A fixed-shape match strictly inside a classified run is a fragment of
    # that longer number ("086-2-457891" of the account 086-2-457891-34);
    # keeping it would leave the rest of the number readable.
    if run_spans:
        candidates = [
            e
            for e in candidates
            if e.data_type not in _RUN_FRAGMENT_TYPES
            or not any(s <= e.span[0] and e.span[1] <= t and (s, t) != e.span for s, t in run_spans)
        ]

    # 7. DATE (generic) / DATE_OF_BIRTH (only with a birth cue nearby)
    for m in _RE_DATE.finditer(text):
        raw = m.group(1)
        parts = re.split(r"[/\-.]", raw)
        if len(parts) == 3:
            try:
                # ISO year-first (yyyy-mm-dd) vs day-first (dd-mm-yyyy): a
                # 4-digit leading field means the day/month are the last two.
                if len(parts[0]) == 4:
                    day, month = int(parts[2]), int(parts[1])
                else:
                    day, month = int(parts[0]), int(parts[1])
                if _date_sanity(day, month):
                    dtype = (
                        "DATE_OF_BIRTH" if _cue_before(_BIRTH_CUE_RE, text, m.start(1)) else "DATE"
                    )
                    candidates.append(_make_entity(dtype, m, text, score=1.0))
            except ValueError:
                pass

    # 7b. Thai-month dates, same เกิด-cue routing as the numeric shapes. The
    # year rule of step 7c applies here too ("7 ก.ย. 68 ครั้ง" is a count).
    for m in _RE_DATE_THAI_MONTH.finditer(text):
        day = int(re.match(r"\d+", m.group(1)).group())
        if not 1 <= day <= 31:
            continue
        born = _cue_before(_BIRTH_CUE_RE, text, m.start(1))
        if not _date_year_ok(m.group(1), born):
            continue
        candidates.append(_make_entity("DATE_OF_BIRTH" if born else "DATE", m, text, score=1.0))
    for m in _RE_DATE_EN_MONTH_FIRST.finditer(text):
        if not 1 <= int(m.group(2)) <= 31:
            continue
        born = _cue_before(_BIRTH_CUE_RE, text, m.start(1))
        if not _date_year_ok(m.group(1), born):
            continue
        candidates.append(_make_entity("DATE_OF_BIRTH" if born else "DATE", m, text, score=1.0))

    # 7c. Short Thai months and English month names, same cue routing. The
    # year must look like a year in either era, so "12 March 5000 units" and
    # similar counts stay out.
    for pattern in (_RE_DATE_THAI_ABBR, _RE_DATE_EN_MONTH):
        for m in pattern.finditer(text):
            raw = m.group(1)
            day = _DATE_DAY_RE.search(raw)
            year = _DATE_YEAR_RE.search(raw).group()
            if day is None or not 1 <= int(day.group()) <= 31:
                continue
            born = _cue_before(_BIRTH_CUE_RE, text, m.start(1))
            if not _date_year_ok(year, born):
                continue
            candidates.append(_make_entity("DATE_OF_BIRTH" if born else "DATE", m, text))

    # 8. VEHICLE_PLATE
    # Reject matches where the Thai consonants are mid-word (preceded by a Thai
    # char) -- unless a plate cue (ทะเบียน..., civil-registration compounds
    # excluded) just before it marks a real plate glued to the label text.
    # Uncued matches also reject government document references: a slash on
    # either side ("ที่ ศธ 0521/ว 118") or a ministry abbreviation prefix —
    # both are หนังสือราชการ numbering, not plates. Uncued matches further
    # reject prose word-leads (ยอด/ออก/รวม) and digits continuing as
    # [.,]<digit> — the integer part of a thousands-grouped amount or a clock
    # time ("ยอด 2,500", "ออก 17.40 น."), never a plate, which is quoted
    # whole. The cue always wins every uncued guard because ministry codes
    # and the word-leads are also legal plate letter series ("ทะเบียนรถ
    # กค 0409" is a real plate).
    for m in _RE_VEHICLE_PLATE.finditer(text):
        start = m.start(1)
        lead = _PLATE_LEAD_RE.match(m.group(1))
        if lead and lead.group() in _PLATE_STOPWORDS:
            continue
        plate_cued = _plate_cue_before(text, start) or _plate_sign_cue(text, start)
        if start > 0 and _THAI_CHAR_RE.match(text[start - 1]) and not plate_cued:
            continue
        if (
            not plate_cued
            and "-" in m.group(1)
            and not _uncued_hyphen_plate(text, start, m.group(1), lead)
        ):
            continue
        if not plate_cued:
            before = text[:start].rstrip()
            after = text[m.end(1) :].lstrip()
            if before.endswith("/") or after.startswith("/"):
                continue
            if lead and lead.group() in _MINISTRY_DOC_CODES:
                continue
            if lead and lead.group() in _PLATE_UNCUED_LEAD_STOPWORDS:
                continue
            nxt = text[m.end(1) : m.end(1) + 2]
            if len(nxt) == 2 and nxt[0] in ".," and nxt[1].isdigit():
                continue
            # A percentage is never a plate ("ลด 30%").
            if nxt[:1] == "%":
                continue
            # Plate numbers carry no leading zero, a form code follows "แบบ"
            # ("แบบ บก-07", "ตามแบบ รท-27"), and a unit after the number makes
            # it a quantity ("รอ 15 นาที").
            if re.search(r"(?<!\d)0\d*$", m.group(1)):
                continue
            if text[max(0, start - 6) : start].rstrip().endswith("แบบ"):
                continue
            if _PLATE_UNIT_AFTER_RE.match(text, m.end(1)):
                continue
        end = m.end(1)
        score = _PLATE_SCORE
        if plate_cued and start > 0 and _THAI_CHAR_RE.match(text[start - 1]):
            start = _trim_glued_plate_cue(text, start, end)
        elif (
            lead is not None
            and len(lead.group()) == 2
            and start > 0
            and text[start - 1].isdigit()
            and (start < 2 or not text[start - 2].isdigit())
        ):
            # New-format plate: a SINGLE digit directly before exactly two
            # letters is part of the registration ("2กท 8899") and shipped
            # unmasked — a real partial leak. A digit with more digits behind
            # it ("25กค ...") is the tail of a longer number and stays out.
            start -= 1
            # Re-attaching moves the span left ONTO the digit an earlier
            # candidate already ate ("รถ 2" in "รถ 2กท 8899"), so the two now
            # overlap and `_deduplicate`'s earlier-start tiebreak kept the junk
            # one — the whole registration shipped unmasked (2026-08-04 review,
            # a regression against base). An earlier candidate can only end on
            # that digit by mis-parsing the plate's own prefix as its trailing
            # number, so the re-attached span must outrank it. Still strictly
            # below the checksum-backed types (1.0), which keep winning.
            score = _PLATE_REATTACHED_SCORE
        candidates.append(
            Entity(
                entity_id=str(uuid.uuid4()),
                redact_type="FP",
                data_type="VEHICLE_PLATE",
                span=(start, end),
                score=score,
                original_text=text[start:end],
            )
        )

    # 8b. Numeric commercial plates ("ทะเบียน 70-4418"), plate cue required.
    for m in _RE_PLATE_NUMERIC.finditer(text):
        if _plate_cue_before(text, m.start(1)):
            candidates.append(_make_entity("VEHICLE_PLATE", m, text, score=_PLATE_SCORE))

    # 9. PASSPORT — Thai format always; the general catch-all only with a cue,
    # otherwise it is a generic reference number (still masked as ID_NUMBER).
    for m in _RE_PASSPORT_TH.finditer(text):
        candidates.append(_make_entity("PASSPORT", m, text, score=1.0))
    for m in _RE_PASSPORT.finditer(text):
        if _cue_before(_PASSPORT_CUE_RE, text, m.start(1)):
            candidates.append(_make_entity("PASSPORT", m, text, score=1.0))
        elif not _glued_code_prefix(text, m.start(1)):
            candidates.append(_make_entity("ID_NUMBER", m, text, score=0.8))
    for m in _RE_PASSPORT_SPACED.finditer(text):
        if _cue_before(_PASSPORT_CUE_RE, text, m.start(1)):
            candidates.append(_make_entity("PASSPORT", m, text, score=1.0))
    for m in _RE_PASSPORT_TH_SPACED.finditer(text):
        candidates.append(_make_entity("PASSPORT", m, text, score=0.9))

    # 10. STUDENT_ID when the tiered evidence fires (person cue nearest-wins,
    # person cue after the digits, or id-introducer + education context);
    # otherwise the honest generic ID_NUMBER (low priority; dedup handles
    # overlap).
    for m in _RE_STUDENT_ID.finditer(text):
        has_student = _student_evidence(text, m.start(1), m.end(1)) is not None
        if not has_student and (
            _glued_code_prefix(text, m.start(1)) or _org_number_cued(text, m.start(1))
        ):
            continue
        dtype = "STUDENT_ID" if has_student else "ID_NUMBER"
        candidates.append(_make_entity(dtype, m, text, score=0.8))

    # 10b. Dashed student ids ("รหัสนักศึกษา 68-01-4429"): the bare \d{8,12}
    # run cannot match a separated value, and the TB layer reads the shape as
    # DATE. Only an explicit student label with nothing but whitespace/colon
    # between it and the value qualifies — "รหัสนักศึกษา วันที่ 01-02-2568"
    # must stay a date. The FP candidate then outranks the TB DATE in
    # dedupe_spans (FP tier first).
    for m in _RE_STUDENT_ID_DASHED.finditer(text):
        lead = text[max(0, m.start(1) - 25) : m.start(1)]
        label = None
        for lm in _STUDENT_LABEL_RE.finditer(lead):
            label = lm
        if label is not None and re.fullmatch(r"[\s:]*", lead[label.end() :]):
            candidates.append(_make_entity("STUDENT_ID", m, text, score=0.9))

    # 10c. Any digit grouping right after an explicit student label. The value
    # may only be separated from the label by spaces, a colon, a hash or a dot.
    # A run shaped like a date (dd-mm-yyyy) stays with the date rules.
    for lm in _STUDENT_LABEL_RE.finditer(text):
        gap = re.match(r"[\s:：#.]{0,3}", text[lm.end() :])
        vm = _RE_LABELLED_ID_RUN.match(text, lm.end() + gap.end())
        if vm is None or _RE_DATE.fullmatch(vm.group(1)):
            continue
        candidates.append(_make_entity("STUDENT_ID", vm, text, score=0.95))

    # 11. ADDRESS components (house number, soi/road, estate, moo). Scored
    # above the generic numeric catch-alls (0.8) so an address value keeps its
    # honest ADDRESS label instead of being swallowed as ID_NUMBER, but below
    # the checksum-backed types (1.0) which must always win an overlap.
    # House numbers behind a bare "เลขที่" reject N/<Buddhist year> — that is
    # document numbering (คำสั่งที่ 27/2569); the explicit บ้านเลขที่/ที่อยู่
    # labels keep the old behavior.
    # `addr_candidates` feeds two adjacency gates below: the 1-digit
    # house/moo exemption (a lone digit is address structure only when a
    # labelled sibling fragment sits nearby) and the province gazetteer.
    addr_candidates: list[Entity] = []
    single_digit_addr: list[Entity] = []

    def _addr_candidate(ent: Entity) -> Entity:
        addr_candidates.append(ent)
        candidates.append(ent)
        return ent

    for m in _RE_HOUSE_NO.finditer(text):
        if m.group(0).startswith("เลขที่") and "/" in m.group(1):
            tail = m.group(1).split("/")[-1].strip()
            if tail.isdigit() and 2400 <= int(tail) <= 2699:
                continue
        # A value that continues as "-<digit>" is the head of a larger
        # formatted number ("เลขที่ 2569-004512", a receipt number), not a
        # house number — leave the digits to the numeric detectors.
        nxt = text[m.end(1) : m.end(1) + 2]
        if len(nxt) == 2 and nxt[0] in "-/" and nxt[1].isdigit():
            continue
        ent = _addr_candidate(_make_entity("ADDRESS", m, text, score=0.85))
        # Only the unambiguous house label earns the 1-digit exemption; bare
        # เลขที่/ที่อยู่ label 1-digit values stay under the floor
        # ("ใบเสร็จเลขที่ 7", "ผู้เช่าที่อยู่ 5 ปีแล้ว").
        if m.end(1) - m.start(1) < 2 and m.group(0).startswith("บ้านเลขที่"):
            single_digit_addr.append(ent)
    for pattern in (_RE_HOUSE_BEFORE_STREET, _RE_HOUSE_BEFORE_BUILDING, _RE_HOUSE_BEFORE_MOO):
        for m in pattern.finditer(text):
            raw = re.sub(r"\s", "", m.group(1))
            prefix = text[max(0, m.start() - 20) : m.start()]
            if raw.isdigit() and 2400 <= int(raw) <= 2699 and _RE_YEAR_PREFIX.search(prefix):
                continue
            _addr_candidate(_make_entity("ADDRESS", m, text, score=0.85))
    for m in _RE_EN_ADDRESS.finditer(text):
        if _EN_ADDRESS_WORD_RE.search(m.group(1)):
            _addr_candidate(_make_entity("ADDRESS", m, text, score=0.85))
    for pattern in (_RE_SOI_ROAD, _RE_ESTATE):
        for m in pattern.finditer(text):
            # Procurement notices describe road works, not where anyone
            # lives: "ถนนคอนกรีตเสริมเหล็ก", "ถนนลาดยาง", "ถนนสายบ้านโคกสูง".
            if pattern is _RE_SOI_ROAD and _ROAD_WORKS_RE.match(m.group(1)):
                continue
            _addr_candidate(_make_entity("ADDRESS", m, text, score=0.85))
    for m in _RE_MOO.finditer(text):
        ent = _addr_candidate(_make_entity("ADDRESS", m, text, score=0.85))
        # หมู่/หมู่ที่ only — the ม. abbreviation also writes school grades
        # ("ชั้น ม.5") and stays under the floor.
        if m.end(1) - m.start(1) < 2 and m.group(0).startswith("หมู่"):
            single_digit_addr.append(ent)
    admin_value_spans: list[tuple[int, int]] = []
    admin_matches: list[re.Match] = []
    for m in _RE_ADMIN_AREA.finditer(text):
        # A label glued to a preceding Thai word is compound prose
        # ("ต่างจังหวัด", "ในเขต...") and may not capture across a newline —
        # the next line's first word is a new context, not the label's value.
        # A label standing alone keeps the newline reach: forms put the label
        # and value on separate lines.
        if (
            m.start() > 0
            and _THAI_CHAR_RE.match(text[m.start() - 1])
            and "\n" in text[m.start() : m.start(1)]
        ):
            continue
        # The label inside an agency name ("องค์การบริหารส่วนตำบลบางสัก",
        # "เทศบาลตำบลควนขนุน", "ศาลแขวงพระนครใต้", "สาธารณสุขอำเภอ") names the
        # agency, not where a person lives; government letters are full of them.
        if _AGENCY_BEFORE_LABEL_RE.search(text[max(0, m.start() - 20) : m.start()]):
            continue
        admin_matches.append(m)
    # A province or district standing alone is a quasi-identifier, not a
    # locatable address (annotation guidelines): "...ทั่วไปจังหวัดลำปาง" in an
    # agency name, "ห้องสมุดชุมชน จังหวัดมหาสารคาม" in a title. It stays masked
    # under its honest LOCATION label. An area is an ADDRESS part only next to
    # another one: a second area, a bare province, a postcode, a house or moo
    # number, a soi or road.
    other_parts = [e.span for e in addr_candidates]
    for m in admin_matches:
        lo, hi = m.start() - _ADMIN_NEIGHBOUR_WINDOW, m.end(1) + _ADMIN_NEIGHBOUR_WINDOW
        own = (m.start(1), m.end(1))
        # Bare provinces and postcodes are looked up in the window only: a
        # whole-text 77-way scan per call was a measurable restore cost.
        w0 = max(0, lo)
        window = text[w0 : max(w0, hi)]
        near = [(w0 + p.start(1), w0 + p.end(1)) for p in _RE_PROVINCE.finditer(window)]
        near += [(w0 + p.start(), w0 + p.end()) for p in _RE_POSTCODE_LIKE.finditer(window)]
        chained = any(
            a < hi and lo < b and not (own[0] <= a and b <= own[1])
            for a, b in (*other_parts, *near)
        ) or any(o is not m and o.start() < hi and lo < o.end(1) for o in admin_matches)
        if not chained:
            candidates.append(_make_entity("LOCATION", m, text, score=0.85))
            continue
        _addr_candidate(_make_entity("ADDRESS", m, text, score=0.85))
        admin_value_spans.append((m.start(1), m.end(1)))

    # 11b. Province gazetteer (closed 77-entry national list): a bare province
    # name ends most Thai addresses and no label keys it. Standalone (no Thai
    # letter glued on either side) and only within a short same-line window
    # AFTER an admin-area capture — a province in prose never fires. Provinces
    # do not anchor each other, so an enumeration cannot cascade. Without an
    # anchor nothing can be accepted, so the 77-way scan is skipped outright —
    # it was the measurable share of the restore path's Layer-1 rescan cost.
    for m in _RE_PROVINCE.finditer(text) if admin_value_spans else ():
        s, t = m.start(1), m.end(1)
        if s > 0 and _THAI_LETTER_RE.match(text[s - 1]):
            continue
        if t < len(text) and _THAI_LETTER_RE.match(text[t]):
            continue
        if any(e.span[0] < t and s < e.span[1] for e in addr_candidates):
            continue
        if any(
            0 <= s - a_end <= _PROVINCE_ADJACENCY_WINDOW and "\n" not in text[a_end:s]
            for _, a_end in admin_value_spans
        ):
            _addr_candidate(_make_entity("ADDRESS", m, text, score=0.85))

    # 12. POSTAL_CODE — only with an address cue in front (see _RE_POSTAL_CODE).
    # A run of >=3 five-digit groups chained by nothing but enumeration glue
    # is a coverage list (service-area postcodes), not the tail of an address
    # — one address ends in exactly one postcode. Runs are built by ADJACENT
    # gluing, so Thai words between codes (three drop-off addresses on one
    # courier line) break the chain and every real code stays claimed.
    # Matches are collected once from the full text, which also keeps the
    # (?<!\d)/(?!\d) boundaries honest — an endpos-bounded rescan truncated a
    # six-digit neighbor into a phantom five-digit sibling (review finding).
    postal_matches = list(_RE_POSTAL_CODE.finditer(text))
    run_lengths: list[int] = []
    run_len = 1
    for prev, cur in zip(postal_matches, postal_matches[1:]):
        gap = text[prev.end(1) : cur.start(1)]
        if len(gap) <= _POSTAL_SIBLING_WINDOW and _POSTAL_GLUE_RE.fullmatch(gap):
            run_len += 1
        else:
            run_lengths.extend([run_len] * run_len)
            run_len = 1
    run_lengths.extend([run_len] * run_len)
    for m, run in zip(postal_matches, run_lengths):
        if run >= 3:
            continue
        ctx = text[max(0, m.start(1) - _POSTAL_CUE_WINDOW) : m.start(1)]
        if not _POSTAL_CUE_RE.search(ctx):
            continue
        _addr_candidate(_make_entity("POSTAL_CODE", m, text, score=0.85))

    # A 1-digit house/moo value survives the 2-char floor only with a sibling
    # address fragment nearby — "บ้านเลขที่ 7 หมู่ที่ 9 ต.แม่เหียะ" is address
    # structure; a lone "ทหารหมู่ 5" is not.
    single_char_ok: set[tuple[int, int]] = set()
    for ent in single_digit_addr:
        s, t = ent.span
        for other in addr_candidates:
            if other is ent:
                continue
            if (
                other.span[0] - t <= _ADDR_SIBLING_WINDOW
                and s - other.span[1] <= _ADDR_SIBLING_WINDOW
            ):
                single_char_ok.add(ent.span)
                break

    # 13. MEDICAL_ID (HN) — cue-gated, so the label is earned rather than assumed.
    for m in _RE_MEDICAL_ID.finditer(text):
        candidates.append(_make_entity("MEDICAL_ID", m, text, score=0.9))

    # 14. Roster tables: a header cell names the column once, so the cells
    # below it carry no cue of their own. Typed numeric cells become
    # candidates; dates in a birth-date column become DATE_OF_BIRTH.
    dob_cells: list[tuple[int, int]] = []
    for s, t, ctype in _typed_table_cells(text):
        cell = text[s:t]
        if ctype == "DATE_OF_BIRTH":
            dob_cells.append((s, t))
        elif ctype == "STUDENT_ID" and _CELL_ID_RE.fullmatch(cell):
            candidates.append(_span_entity("STUDENT_ID", s, t, text, 0.95))
        elif ctype in ("BANK_ACCOUNT", "THAI_ID") and _CELL_ID_RE.fullmatch(cell):
            n = len(re.sub(r"\D", "", cell))
            if ctype == "BANK_ACCOUNT" and 10 <= n <= 15:
                candidates.append(_span_entity("BANK_ACCOUNT", s, t, text, 1.0))
            elif ctype == "THAI_ID" and n == 13:
                candidates.append(_span_entity("THAI_ID", s, t, text, 0.9))
        elif ctype == "PHONE" and _CELL_PHONE_RE.fullmatch(cell):
            digits = re.sub(r"\D", "", cell)
            if (digits[:1] == "0" and len(digits) in (9, 10)) or (
                digits[:2] == "66" and len(digits) in (10, 11)
            ):
                candidates.append(_span_entity("PHONE", s, t, text, 0.95))
        elif ctype == "PASSPORT" and _CELL_PASSPORT_RE.fullmatch(cell):
            candidates.append(_span_entity("PASSPORT", s, t, text, 1.0))
        elif ctype == "VEHICLE_PLATE" and (pm := _CELL_PLATE_RE.match(cell)):
            candidates.append(_span_entity("VEHICLE_PLATE", s, s + pm.end(), text, _PLATE_SCORE))
    if dob_cells:
        candidates = [
            dataclasses.replace(e, data_type="DATE_OF_BIRTH")
            if e.data_type == "DATE"
            and any(s <= e.span[0] and e.span[1] <= t for s, t in dob_cells)
            else e
            for e in candidates
        ]

    _add_folded_digit_hits(text, candidates)
    # Admit these after recovery, which removes fragments inside checksum hits.
    # Juristic IDs share the Thai-ID checksum and span, so only their cue differs.
    candidates = _disambiguate_thai_juristic(text, candidates)
    for match in _RE_DRIVER_LICENSE.finditer(text):
        if _driver_cue_before(text, match.start(1)):
            candidates.append(_make_entity("DRIVER_LICENSE", match, text, score=0.9))
    for match in _RE_LINE_ID.finditer(text):
        candidates.append(_make_entity("LINE_ID", match, text, score=0.9))
    for match in _RE_GPS.finditer(text):
        latitude, longitude = map(float, match.group(1).split(","))
        if -90 <= latitude <= 90 and -180 <= longitude <= 180:
            candidates.append(_make_entity("GPS_COORD", match, text, score=0.95))
    for match in _RE_HOUSE_REG.finditer(text):
        if _cue_before(_HOUSE_REG_CUE_RE, text, match.start(1)):
            candidates.append(_make_entity("HOUSE_REG_ID", match, text, score=0.9))
    for match in _RE_IP_V4.finditer(text):
        if any(int(octet) > 255 for octet in match.group(1).split(".")):
            continue
        start = match.start(1)
        if _cue_before(_IP_CUE_RE, text, start):
            candidates.append(_make_entity("IP_ADDRESS", match, text, score=0.9))
        elif not (start > 0 and text[start - 1] in "vV") and not _cue_before(
            _IP_SUPPRESS_CUE_RE, text, start
        ):
            candidates.append(_make_entity("IP_ADDRESS", match, text, score=0.8))
    for match in _RE_IP_V6.finditer(text):
        if 2 <= len([group for group in match.group(1).split(":") if group]) <= 8:
            candidates.append(_make_entity("IP_ADDRESS", match, text, score=0.9))
    for match in _RE_MAC.finditer(text):
        candidates.append(_make_entity("MAC_ADDRESS", match, text, score=0.9))
    for match in _RE_LAND_DEED.finditer(text):
        entity = _make_entity("LAND_DEED_ID", match, text, score=0.9)
        candidates.append(entity)
        if entity.span[1] - entity.span[0] < 2:
            single_char_ok.add(entity.span)
    candidates = _disambiguate_driver_student(text, candidates)
    candidates = _disambiguate_bank_student(text, candidates)
    candidates = _disambiguate_bank_phone(text, candidates)
    result = _deduplicate(candidates, single_char_ok=frozenset(single_char_ok))
    if text == original:
        return result
    return [dataclasses.replace(e, original_text=original[e.span[0] : e.span[1]]) for e in result]


_OCR_ID_RE = re.compile(r"(?<![\dOolI])([\dOolI]{13})(?![\dOolI])")
_OCR_FOLD = str.maketrans({"O": "0", "o": "0", "I": "1", "l": "1"})


def _add_folded_digit_hits(text: str, candidates: list[Entity]) -> None:
    """Find checksummed numbers whose digits were obscured in the source."""
    from pii_redactor.detectors.surface_norm import map_span, normalize_surface

    folded, origins = normalize_surface(text)
    if not origins:
        return

    def add(entity_type: str, start: int, end: int) -> None:
        origin = map_span(origins, start, end)
        if origin[1] - origin[0] < 2:
            return
        # A value the plain scan already found that ends at a dropped space
        # shows the space separates two values ("0812345678 065-3-76137-1"),
        # so joining across it would invent a number.
        dropped = set(range(origin[0], origin[1])).difference(origins[start:end])
        if any(
            candidate.span[0] < origin[1]
            and origin[0] < candidate.span[1]
            and (candidate.span[1] in dropped or candidate.span[0] - 1 in dropped)
            for candidate in candidates
        ):
            return
        # A checksum hit covers the whole number. Drop a shorter fragment that
        # sits inside it, such as a bank pattern on part of an OCR'd id.
        candidates[:] = [
            candidate
            for candidate in candidates
            if not (origin[0] <= candidate.span[0] and candidate.span[1] <= origin[1])
        ]
        candidates.append(_entity_at(entity_type, text, origin[0], origin[1]))

    if folded != text:
        for match in _RE_THAI_ID.finditer(folded):
            raw = _SEP_RE.sub("", match.group(1))
            if len(raw) == 13 and is_valid_thai_id(raw):
                add("THAI_ID", match.start(1), match.end(1))
        for match in _RE_CREDIT_CARD.finditer(folded):
            raw = _SEP_RE.sub("", match.group(1))
            if len(raw) == 16 and _luhn_check(raw):
                add("CREDIT_CARD", match.start(1), match.end(1))
        for match in _RE_PHONE_MOBILE.finditer(folded):
            add("PHONE", match.start(1), match.end(1))
        for match in _RE_PHONE_LANDLINE.finditer(folded):
            add("PHONE", match.start(1), match.end(1))
        for match in _RE_PHONE_INTL.finditer(folded):
            add("PHONE", match.start(1), match.end(1))
    for match in _OCR_ID_RE.finditer(folded):
        token = match.group(1)
        if token.isdigit() or sum(char in "OolI" for char in token) != 1:
            continue
        repaired = token.translate(_OCR_FOLD)
        if is_valid_thai_id(repaired):
            add("THAI_ID", match.start(1), match.end(1))
