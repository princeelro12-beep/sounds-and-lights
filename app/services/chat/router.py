"""Intent router: rule-based classification with priority-ordered patterns."""

from __future__ import annotations

import re

_INTENT_RULES: list[tuple[str, list[re.Pattern], float]] = [
    (intent, [re.compile(p) for p in pats], conf)
    for intent, pats, conf in [
        ("greeting", [r"\b(hello|hi\b|hey|good (morning|afternoon|evening))\b"], 0.9),
        ("goodbye", [r"\b(bye|goodbye|see you|talk later)\b"], 0.9),
        ("thanks", [r"\b(thank you|thanks|thx)\b"], 0.85),
        ("faq.pricing", [r"\b(how much|price|cost|rates|quote|pricing)\b"], 0.8),
        (
            "faq.packages",
            [r"\b(what packages|which packages|options|rent|packages)\b"],
            0.75,
        ),
        (
            "faq.package_detail",
            [r"\b(acoustic set|wedding package|major concert|dj party|corporate|festival)\b"],
            0.8,
        ),
        (
            "faq.specs",
            [r"\b(watt|subwoofer|moving head|bluetooth|speaker|spec|technical)\b"],
            0.7,
        ),
        (
            "faq.policies",
            [r"\b(deposit|cancellation|cancel|refund|damage|insurance)\b"],
            0.75,
        ),
        ("faq.delivery", [r"\b(delivery|setup|teardown|load.in|power)\b"], 0.7),
        (
            "faq.contact",
            [r"\b(where|address|location|service area|hours|phone|contact)\b"],
            0.75,
        ),
        (
            "faq.availability",
            [r"\b(available|availability|free|open|booked|taken)\b"],
            0.7,
        ),
        ("start_booking", [r"\b(book|reserve|rent|hire|i want to|booking)\b"], 0.6),
        (
            "check_availability",
            [r"\b(is .* available|do you have|available on|free on)\b"],
            0.75,
        ),
        ("booking.confirm", [r"\b(yes|confirm|book it|go ahead|that works)\b"], 0.8),
        ("booking.cancel", [r"\b(cancel my|cancel booking|cancel reservation)\b"], 0.8),
        (
            "lookup_booking",
            [r"\b(where is my|my booking|booking status|reference)\b"],
            0.7,
        ),
    ]
]


def _score(text: str, patterns: list[re.Pattern]) -> float:
    best = 0.0
    for pattern in patterns:
        if pattern.search(text):
            best = max(best, 0.85)
    return best


def classify(text: str) -> tuple[str, float]:
    """Return (intent, confidence) using rule-based matching."""
    lowered = text.lower()
    best_intent = "unknown"
    best_confidence = 0.0
    for intent, patterns, _base in _INTENT_RULES:
        confidence = _score(lowered, patterns)
        if confidence > best_confidence:
            best_confidence = confidence
            best_intent = intent
    # Slight boost for explicit booking keywords when a package/date is present
    if best_intent == "start_booking" and any(w in lowered for w in ("date", "guest", "package")):
        best_confidence = min(0.95, best_confidence + 0.1)
    return best_intent, round(best_confidence, 2)
