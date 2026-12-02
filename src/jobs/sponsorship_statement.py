"""What a job advert itself says about visa sponsorship.

The sponsor register only says that an employer holds a licence. An advert from a licensed employer can
still say this role will not be sponsored, and applying to it cannot succeed. This module finds such
statements with a fixed list of phrases (no model call), so every warning can be traced to a pattern here
and is shown with the sentence that triggered it.

It cannot detect: wording not listed here, restrictions phrased as nationality or security clearance, or
anything the posting text does not contain. No finding never means the employer will sponsor.
"""

from __future__ import annotations

import re
from typing import Optional

REFUSED = "refused"
RIGHT_TO_WORK = "right_to_work"

_MAX_SENTENCES = 3
_MAX_QUOTE = 400

_NOT = r"(?:unable|not|never|cannot|can not|can't|won't|(?:do|does|is|are|will)n't)"
# Only these words may sit between the negation and "sponsor". Anything else ("successfully", "require",
# "discriminate") changes the meaning, so the phrase is left alone.
_FILLER = (
    r"(?:,?\s+(?:currently|presently|unfortunately|yet|actively|able|willing|happy|prepared|going|to|in|a|at|the|"
    r"this|time|moment|present|position|be|being|offer|offering|provide|providing|support|supporting|consider|"
    r"considering|any|new|relocation|or|and|visa|visas|work|permits?|uk|skilled|worker|tier|2|h-?1b|employment|"
    r"immigration|certificates?|of),?)*"
)
# "not a sponsor of this event" and "not sponsoring events" are about something else.
_SPONSOR_WORD = r"sponsor(?:s|ing|ship)?\b(?!\s+(?:of|events?|team)\b)"
_VISA_WORDS = r"(?:(?:uk|visa|work|skilled|worker|tier|2)\s+)*"

_REFUSALS = [
    re.compile(p)
    for p in (
        # "unable to provide visa sponsorship", "is not sponsoring UK visas", "does not sponsor this role"
        rf"\b{_NOT}{_FILLER}\s+{_SPONSOR_WORD}",
        # "sponsorship is not available", "sponsorship for this role cannot be offered"
        r"\bsponsorship(?:\s+(?:for|this|these|the|roles?|positions?|vacancy|visas?|at|time|moment|unfortunately))*\s+"
        r"(?:(?:is|are|will be)\s+not|isn't|aren't|won't be|cannot|can't|can not|not)\s+(?:currently\s+)?"
        r"(?:(?:be|being)\s+)?(?:available|offered|provided|possible|supported|an option)",
        r"\bsponsorship(?:\s+(?:is|are))?\s+unavailable\b",
        # "Visa sponsorship: No", "| Visa sponsorship | No |"
        r"\bsponsorship(?:\s+(?:available|offered|provided))?\s*[:|\-–—]\s*"
        r"(?:no\b(?!\s+(?:problem|issue|worr))|none\b|not (?:available|offered|provided)|unavailable)",
        # "No visa sponsorship", "No sponsorship for this role" - but not "no sponsorship fees"
        rf"\bno\s+{_VISA_WORDS}sponsorship\b(?=\s*(?:$|[.,;:!)|]|(?:(?:is|will be|can be)\s+)?(?:available|offered|"
        r"provided|possible)|for (?:this|the|these)|at (?:this|present|the)|currently|or\b|and\b))",
        r"\bno certificates? of sponsorship\b",
        rf"\bno\s+{_VISA_WORDS}visas?(?:\s+sponsorship)?\s+(?:can|will)\s+be\s+(?:provided|offered|sponsored)",
        rf"\b(?:not|isn't|aren't|doesn't)\s+(?:currently\s+)?(?:eligible|qualify)\s+for\s+{_VISA_WORDS}sponsorship",
        rf"\b(?:doesn't|does not|will not) come with\s+{_VISA_WORDS}sponsorship",
        # "not able to consider candidates who require sponsorship": the negation must govern the verb
        rf"\b{_NOT}(?:\s+(?:currently|presently|able|to|be|in|a|position))*\s+(?:consider|accept|progress|hire|employ)\w*\b"
        r"[^.;]{0,80}?\b(?:require|need)\w*\b[^.;]{0,30}?\bsponsor",
        # "must be able to work in the UK without sponsorship", "must not require sponsorship"
        r"\b(?:right to work|authori[sz]ed to work|eligible to work|able to work|permission to work)\b[^.;]{0,60}?"
        r"(?<!with or )\bwithout\s+(?:(?:the|a|any|need|for|of|requiring|needing|visa|employer|uk|skilled|worker|"
        r"tier|2)\s+)*sponsorship",
        r"\bmust not\b[^.;]{0,30}?\b(?:require|need)\w*\b[^.;]{0,30}?\bsponsorship",
        # "If you require sponsorship, we cannot offer it."
        r"\b(?:require|need)\w*\b[^.;]{0,30}?\bsponsorship\b[^.;]{0,40}?\b(?:unable to|not able to|cannot|can't|won't)\s+"
        r"(?:offer|provide|support)\s+(?:it|this|that)\b",
    )
]

# Right after a refusal-like phrase, this makes it a caveat on an offer: "cannot sponsor visas for every role".
_PARTIAL = re.compile(r"\b(?:for|in)\s+(?:every|all|some)(?:\s+(?:single|of|our|the))*\s+(?:roles?|candidates?|positions?|cases?|visa types?)\b")
_PARTIAL_REACH = 40

_OFFERS = [
    re.compile(p)
    for p in (
        r"\bwe (?:can|will|do|may|are able to|offer|provide)(?:\s+(?:also|offer|provide|uk|visa|skilled|worker|a|full|"
        r"relocation|and|certificates?|of))*\s+sponsor(?:s|ship)?\b",
        r"\bwe sponsor\b",
        r"\b(?:able|happy|willing|pleased) to (?:(?:offer|provide)\s+)?(?:(?:uk|visa|skilled|worker|a|full)\s+)*sponsor\b",
        r"\bsponsorship\s+(?:is |may be |will be |can be )(?:available|offered|provided|possible)",
        r"\bsponsorship\s*[:|\-–—]\s*(?:yes\b|available)",
        r"\b(?:we (?:offer|provide)|benefits?\b)[^.;]{0,40}?\bvisa sponsorship",
        r"^(?:(?:full|uk|skilled|worker)\s+)*visa sponsorship(?:\s+(?:available|offered|provided))?[.!]?$",
        r"\bsponsorship requirements\b",
    )
]
_DOUBT = re.compile(r"\b(?:not|never|unlikely|unable|cannot)\b|n't\b")
# Sponsoring a course, a charity or an event is not sponsoring a visa.
_OTHER_SPONSORING = re.compile(r"\b(?:study|studies|training|certifications?|qualifications?|degree|acca|charit\w*|events?|gym|marathon|community)\b")
_VISA_CONTEXT = re.compile(r"\b(?:visas?|skilled worker|tier 2)\b")

_WORK_RIGHT = r"(?:right to work|authori[sz]ed to work|legally (?:authori[sz]ed|entitled|eligible) to work|eligib(?:le|ility) to work)"
_REQUIREMENTS = [
    re.compile(p)
    for p in (
        rf"\b(?:must|need to|needs to|required to)\b[^.;]{{0,100}}?\b{_WORK_RIGHT}",
        rf"\b(?:you|applicants?|candidates?)\s+(?:will\s+)?(?:have|hold|possess)\b[^.;]{{0,40}}?\b{_WORK_RIGHT}",
        rf"\b{_WORK_RIGHT}\b[^.;]{{0,60}}?\b(?:required|essential|mandatory)\b",
        # A requirements bullet: "Eligible to work in the United Kingdom.", "The right to work in the UK"
        rf"(?:^|\s[-–]\s)(?:(?:the|a|full|unrestricted|existing)\s+)*{_WORK_RIGHT}\b[^?]{{0,40}}?\b(?:uk|united kingdom)\b",
    )
]
# The usual pre-employment check, or a requirement that can be met another way.
_CHECK_PHRASE = re.compile(r"\bright to work checks?\b")
_PROCEDURE = re.compile(r"\b(?:proof|evidence|verif\w+|check\w*|obtain\w*|ensure|confirm\w*)\b[^.;]{0,40}?\b(?:right|eligib\w+) to work")
_ALTERNATIVE = re.compile(r"\bor\b[^.]*\b(?:visa|sponsor\w*)|\bcan sponsor\b")

_BULLET = re.compile(r"^[\s>#|•·▪●*+\-–—]+")
# Not after "U.K." or "e.g.", which would cut a sentence, and its quote, in the middle.
_SPLIT = re.compile(r"(?<=[.!?;])(?<!\.[A-Za-z]\.)\s+|[\r\n]+|[•▪●]")


def _unwrap(text: str) -> str:
    """Undo the line breaks that would separate a statement from itself."""
    # A hard-wrapped line carries on in lower case.
    text = re.sub(r"(?<![.!?;:\n\r])[ \t]*\r?\n[ \t]*(?=[a-z])", " ", text)
    # A field and its answer on separate lines, or as a heading question: "Visa sponsorship? No".
    return re.sub(
        r"(?im)^([ \t]*(?:(?:uk|visa|work|skilled worker)[ \t]+)*sponsorship(?:[ \t]+(?:available|offered|provided))?)"
        r"[ \t]*(?:\?[ \t]*|:?[ \t]*\r?\n[ \t]*)(?=(?:no|yes)\b[ \t.]*$)",
        r"\1: ",
        text,
    )


def _sentences(text: str):
    """(sentence as shown, sentence as matched). Markdown marks and escapes are dropped from both."""
    cleaned = _unwrap(text.replace("\\", "").replace("**", "").replace("__", ""))
    for part in _SPLIT.split(cleaned):
        shown = " ".join(_BULLET.sub("", part).replace("*", "").split()).rstrip(" |")
        if shown:
            matched = re.sub("[’‘ʼ]", "'", shown.lower())
            yield shown, matched.replace("u.k.", "uk").replace("e.g.", "eg").replace("i.e.", "ie")


def _quote(shown: str, at: int) -> str:
    """The sentence, or for a very long one the stretch around the match."""
    if len(shown) <= _MAX_QUOTE:
        return shown
    start = max(0, min(at - _MAX_QUOTE // 3, len(shown) - _MAX_QUOTE))
    piece = shown[start : start + _MAX_QUOTE].strip()
    return ("…" if start else "") + piece + ("…" if start + _MAX_QUOTE < len(shown) else "")


def _matches(patterns, text: str):
    for pattern in patterns:
        yield from pattern.finditer(text)


def _hypothetical(text: str, end: int) -> bool:
    """A question, or a phrase that lies wholly inside an opening "if ..." / "whether ..." clause."""
    return text.endswith("?") or (re.match(r"(?:if|whether)\b", text) is not None and "," not in text[:end])


def _read(text: str) -> tuple[str, int]:
    """What one sentence says, as (REFUSED | "offer" | RIGHT_TO_WORK | "", where it says it)."""
    caveat = False
    for found in _matches(_REFUSALS, text):
        if _hypothetical(text, found.end()):
            continue
        if _PARTIAL.search(text, found.start(), found.end() + _PARTIAL_REACH):
            caveat = True
            continue
        return REFUSED, found.start()
    if caveat or ("sponsor" in text and _PARTIAL.search(text)):
        return "offer", 0
    if not (_OTHER_SPONSORING.search(text) and not _VISA_CONTEXT.search(text)):
        for found in _matches(_OFFERS, text):
            if not text.endswith("?") and not _DOUBT.search(text, 0, found.end()):
                return "offer", found.start()
    without_checks = _CHECK_PHRASE.sub("checks", text)
    if not text.endswith("?") and not _PROCEDURE.search(without_checks) and not _ALTERNATIVE.search(text):
        for found in _matches(_REQUIREMENTS, without_checks):
            if not _DOUBT.search(without_checks, 0, found.end()):
                return RIGHT_TO_WORK, found.start()
    return "", 0


def sponsorship_statement(posting: Optional[str]) -> Optional[dict]:
    """{"level": REFUSED | RIGHT_TO_WORK, "sentences": [...]} or None.

    A refusal is reported even when the advert also offers sponsorship, because the refusal may be the part
    that applies; the quoted sentence lets the reader judge. A bare right-to-work requirement is reported
    only when no offer of sponsorship is recognised anywhere."""
    refused: list[str] = []
    required: list[str] = []
    offered = False
    for shown, text in _sentences(posting or ""):
        kind, at = _read(text)
        if kind == REFUSED:
            refused.append(_quote(shown, at))
        elif kind == "offer":
            offered = True
        elif kind == RIGHT_TO_WORK:
            required.append(_quote(shown, at))
    if refused:
        level, found = REFUSED, refused
    elif required and not offered:
        level, found = RIGHT_TO_WORK, required
    else:
        return None
    return {"level": level, "sentences": list(dict.fromkeys(found))[:_MAX_SENTENCES]}
