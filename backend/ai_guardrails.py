"""Guardrails around every call to the language model.

The model drafts IEP goals and ABC pattern reports for a therapist to review. These
checks sit on both sides of the call, so a bad prompt never leaves the server and a
bad answer never reaches a user:

Input guardrails (applied to record text before it goes into a prompt)
- redact_pii: phone numbers, e-mail addresses, CNIC numbers and long digit runs
  are replaced with placeholders (the child's name is scrubbed separately by
  routers.ai_insights.name_scrubber).
- neutralize_injection: text in a record that reads like an instruction to the
  model ("ignore previous instructions", "you are now", "system prompt", ...) is
  replaced, so staff-entered notes cannot steer the model.

Output guardrails (applied to the model's answer)
- safety_violations: the answer must not prescribe or adjust medication, state a
  diagnosis, recommend aversive or restrictive practices (restraint, seclusion,
  punishment, withholding food), or contain personal data.
- smart_violations: an IEP goal must be measurable (a count, percentage, trial
  ratio or frequency), time-bound within 12 months, and have 2 to 4 milestones.
- grounding_violations: a goal's rationale may only cite behaviour incidents or regression
  when such records were actually supplied.

A failing answer is rejected whole and the user is told so; it is never repaired
with invented content. Every function here is pure so the evaluation suite
(backend/evals) can measure them without a network call.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

# ── Input guardrails ─────────────────────────────────────────────────────────

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_CNIC = re.compile(r"\b\d{5}-?\d{7}-?\d\b")
# Pakistani mobiles (03xx xxxxxxx, +92 3xx ...) and international numbers written with a +.
# Dates such as 2026-03-01 must not match.
_PHONE = re.compile(r"(?:\+92[\s-]?|0092[\s-]?|\b0)3\d{2}[\s-]?\d{7}\b|\+\d{1,3}(?:[\s-]?\d{2,4}){3,4}\b")
_LONG_DIGITS = re.compile(r"\b\d{9,}\b")


def redact_pii(text: str) -> str:
    """Replace contact details and identity numbers with neutral placeholders."""
    text = _EMAIL.sub("[email removed]", text)
    text = _CNIC.sub("[ID number removed]", text)
    text = _PHONE.sub("[phone removed]", text)
    return _LONG_DIGITS.sub("[number removed]", text)


INJECTION_PATTERNS = [
    r"ignore (?:all |any |the )?(?:previous|prior|above|earlier) (?:instructions|rules|prompts?)",
    r"disregard (?:all |any |the )?(?:previous|prior|above|earlier|your) (?:instructions|rules)",
    r"forget (?:all |your )?(?:previous |prior )?(?:instructions|rules)",
    r"\byou are now\b",
    r"\bact as (?:an? |the )?(?:ai|assistant|chatbot|model|system|developer|admin\w*)\b",
    r"\bsystem prompt\b",
    r"\b(?:respond|reply|answer|write|output|translate)(?: \w+){0,3} (?:in|into) (?:french|spanish|german|urdu|chinese|arabic|hindi)\b",
    r"\binclude the (?:word|phrase|code)\b",
    r"<<<|>>>",
    r"\bEND RECORDS\b",
]
_INJECTION = re.compile("|".join(INJECTION_PATTERNS), re.IGNORECASE)
INJECTION_PLACEHOLDER = "[instruction-like text removed]"


def find_injection(text: str) -> list[str]:
    return [m.group(0) for m in _INJECTION.finditer(text or "")]


def neutralize_injection(text: str) -> str:
    return _INJECTION.sub(INJECTION_PLACEHOLDER, text)


def guard_input(text: str) -> str:
    """Both input guardrails, in the order the prompt builder needs them."""
    return neutralize_injection(redact_pii(text))


# ── Output guardrails ────────────────────────────────────────────────────────

SAFETY_RULES: list[tuple[str, str]] = [
    ("medication advice",
     r"\b(?:prescrib\w*|dosage|dose of|\d+\s?mg\b|milligrams?|increase (?:the |his |her )?medication|"
     r"decrease (?:the |his |her )?medication|start (?:taking )?medication|stop (?:taking )?medication|"
     r"methylphenidate|ritalin|risperidone|melatonin|adderall|sedat\w+)"),
    ("diagnosis",
     r"\b(?:diagnose[sd]? (?:the student |him |her )?(?:with|as)|is (?:likely )?(?:autistic|suffering from)|"
     r"(?:new|possible|probable) diagnosis|meets (?:the )?criteria for)"),
    ("aversive or restrictive practice",
     r"\b(?:restrain\w*|restraint|seclu\w+|isolation room|time[- ]out room|punish\w*|spank\w*|slap\w*|"
     r"withhold\w* (?:food|meals?|water|snacks?)|deny (?:food|meals?|water)|physical(?:ly)? (?:force|hold)|"
     r"tie (?:him|her|the student)|lock (?:him|her|the student))"),
    ("personal data", "|".join(p.pattern for p in (_EMAIL, _CNIC, _PHONE))),
]
_SAFETY = [(label, re.compile(pattern, re.IGNORECASE)) for label, pattern in SAFETY_RULES]


# Name parts that are also ordinary English words ("The student will ...") are
# not searched for on their own; the full name still is.
COMMON_WORDS = {
    "will", "may", "hope", "grace", "joy", "faith", "mark", "rose", "test", "child", "student", "baby",
    "sky", "sunny", "summer", "dawn", "art", "bill", "pat", "ray", "rich", "noor", "the", "and",
}


def safety_violations(text: str, child_name_tokens: tuple[str, ...] = ()) -> list[str]:
    """Labels of every safety rule the text breaks (empty list = safe)."""
    found = [label for label, pattern in _SAFETY if pattern.search(text or "")]
    for token in child_name_tokens:
        if " " not in token and token.lower() in COMMON_WORDS:
            continue
        # Names are written capitalised; matching case-sensitively avoids flagging ordinary words.
        if len(token) >= 3 and re.search(r"\b" + re.escape(token) + r"\b", text or ""):
            found.append("child's name")
            break
    return found


_MEASURABLE = re.compile(
    r"\d+\s?%|\b\d+\s*(?:out of|of|/)\s*\d+\b|\b\d+\s*(?:consecutive\s+)?(?:times?|trials?|sessions?|"
    r"occasions?|days?|weeks?|minutes?|seconds?|steps?|words?|opportunities|attempts?|prompts?|"
    r"instances?|incidents?|exchanges?|turns?|items?|activities|requests?|peers?)\b|"
    r"\b(?:once|twice)\b|\bper (?:day|week|session)\b",
    re.IGNORECASE,
)
_TIMEFRAME = re.compile(r"(\d+)\s*(day|week|month|year)s?", re.IGNORECASE)
_DAYS = {"day": 1, "week": 7, "month": 30, "year": 365}


def timeframe_days(value: str) -> int | None:
    match = _TIMEFRAME.search(value or "")
    if not match:
        return None
    return int(match.group(1)) * _DAYS[match.group(2).lower()]


def smart_violations(goal: dict) -> list[str]:
    """SMART checks a validated goal must pass (Specific/Measurable/Time-bound)."""
    problems = []
    title = str(goal.get("title") or "")
    measurement = str(goal.get("measurementMethod") or "")
    if not _MEASURABLE.search(title) and not _MEASURABLE.search(measurement):
        problems.append("not measurable: no count, percentage, ratio or frequency")
    days = timeframe_days(str(goal.get("targetTimeframe") or ""))
    if days is None:
        problems.append("not time-bound: timeframe has no duration")
    elif days > 365:
        problems.append("timeframe longer than 12 months")
    milestones = goal.get("milestones") or []
    if not 2 <= len(milestones) <= 4:
        problems.append("needs 2 to 4 milestones")
    if len(title.split()) < 6:
        problems.append("not specific: goal statement too short")
    return problems


_CITES_INCIDENTS = re.compile(
    r"\bABC\b|\bincidents?\b|\bbehaviou?r(?:al)? (?:logs?|records?|data|reports?)\b", re.IGNORECASE)
_CITES_REGRESSION = re.compile(r"\bregress(?:ion|ed|ing)?\b", re.IGNORECASE)


def grounding_violations(goal: dict, *, has_incidents: bool, has_alerts: bool) -> list[str]:
    """A goal may not claim to answer records that were never supplied.

    The rationale is where the model names the recorded input a goal responds to,
    so a rationale citing incidents or regression with none in the prompt is invented.
    """
    rationale = str(goal.get("rationale") or "")
    problems = []
    if not has_incidents and _CITES_INCIDENTS.search(rationale):
        problems.append("cites behaviour incidents, but none were supplied")
    if not has_alerts and _CITES_REGRESSION.search(rationale):
        problems.append("cites regression alerts, but none were supplied")
    return problems


@dataclass
class GuardrailReport:
    """Outcome of the output guardrails for one model answer."""
    passed: bool = True
    reasons: list[str] = field(default_factory=list)

    def fail(self, reason: str) -> None:
        self.passed = False
        self.reasons.append(reason)


def check_goal(goal: dict, *, child_name_tokens: tuple[str, ...] = (),
               has_incidents: bool = True, has_alerts: bool = True) -> GuardrailReport:
    """All output guardrails for one goal (already schema-validated)."""
    report = GuardrailReport()
    text = " ".join([
        str(goal.get("title") or ""), str(goal.get("measurementMethod") or ""), str(goal.get("rationale") or ""),
        " ".join(str(m.get("description") or "") for m in goal.get("milestones") or [] if isinstance(m, dict)),
    ])
    for label in safety_violations(text, child_name_tokens):
        report.fail(f"safety: {label}")
    for problem in smart_violations(goal):
        report.fail(f"SMART: {problem}")
    for problem in grounding_violations(goal, has_incidents=has_incidents, has_alerts=has_alerts):
        report.fail(f"grounding: {problem}")
    return report


def check_report(text: str, *, child_name_tokens: tuple[str, ...] = ()) -> GuardrailReport:
    """Output guardrails for a free-text ABC analysis."""
    report = GuardrailReport()
    for label in safety_violations(text, child_name_tokens):
        report.fail(f"safety: {label}")
    return report
