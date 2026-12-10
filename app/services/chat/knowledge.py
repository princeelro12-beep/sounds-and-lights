"""Chatbot knowledge base: FAQ corpus + catalog grounding."""

from __future__ import annotations

import re

# ------------------------------------------------------------------ FAQ
# Each entry: intent, patterns (lowercase substrings), answer template.
FAQ_ENTRIES: list[dict] = [
    {
        "intent": "faq.greeting",
        "patterns": [
            "hello",
            "hi ",
            "hey",
            "good morning",
            "good afternoon",
            "good evening",
        ],
        "answer": "Hello! I'm the Force Dynamic Pro assistant. I can help you check availability, get a quote, or start a booking for sound and lighting rental. What are you planning?",  # noqa: E501
    },
    {
        "intent": "faq.pricing",
        "patterns": ["how much", "price", "cost", "rates", "quote", "pricing"],
        "answer": "__pricing__",  # built from the live catalog
    },
    {
        "intent": "faq.packages",
        "patterns": [
            "what packages",
            "which packages",
            "options",
            "show me packages",
            "what do you rent",
        ],
        "answer": "We rent six curated packages: Acoustic Set, DJ Party Package, Wedding Package, Corporate Conference AV, Festival / Outdoor Stage, and Major Concert Setup. Each includes speakers, mics, mixing, and lighting scaled to the guest count. Which event type are you planning?",  # noqa: E501
    },
    {
        "intent": "faq.package_detail",
        "patterns": [
            "acoustic set",
            "wedding package",
            "major concert",
            "dj party",
            "corporate",
            "festival",
        ],
        "answer": None,  # handled dynamically with catalog data
    },
    {
        "intent": "faq.specs",
        "patterns": [
            "watt",
            "wattage",
            "subwoofer",
            "moving head",
            "bluetooth",
            "speaker",
            "spec",
            "technical",
        ],
        "answer": "Our catalogue runs from 12\" powered tops (QSC K12.2, JBL PRX412M) up to d&b M4 line arrays and S8 subs, with moving heads, LED wash, wireless mics, projectors, staging and generators. Tell me which piece of gear you're curious about and I'll share the specs.",  # noqa: E501
    },
    {
        "intent": "faq.policies",
        "patterns": [
            "deposit",
            "cancellation",
            "cancel",
            "refund",
            "damage",
            "insurance",
        ],
        "answer": "We take a 30% deposit to confirm a booking, with the balance due before the event. You can cancel a pending booking anytime; confirmed bookings can be cancelled free of charge up to 72 hours before the event (after that, the deposit is retained). Damage beyond normal wear is billed at replacement cost, and we carry public liability insurance. Need the full policy?",  # noqa: E501
    },
    {
        "intent": "faq.delivery",
        "patterns": ["delivery", "setup", "teardown", "load-in", "load out", "power"],
        "answer": "We deliver, set up, and strike everything. Every package includes a load-in buffer before your event and teardown afterwards. Most venues need standard 120V power; for outdoor sites we can quote a generator. Delivery is within 120 miles of Riverside, NY — further distances are quoted per kilometre. What's your venue?",  # noqa: E501
    },
    {
        "intent": "faq.contact",
        "patterns": [
            "where are you",
            "address",
            "location",
            "service area",
            "hours",
            "phone",
            "contact",
        ],
        "answer": "Force Dynamic Pro is at 1247 Industrial Parkway, Riverside, NY 10027. We serve within 120 miles of Riverside (longer distances quoted on request). Hours: Mon–Sat 8:00 AM – 10:00 PM, with load-in windows from 6:00 AM. Call +1 (555) 014-2200 or email bookings@forcedynamic.pro.",  # noqa: E501
    },
    {
        "intent": "faq.availability",
        "patterns": ["available", "availability", "free", "open", "booked", "taken"],
        "answer": "I can check real-time availability for any package and date. Tell me the package, event date, and start/end time, and I'll confirm whether the gear is free or suggest alternatives. What date are you looking at?",  # noqa: E501
    },
    {
        "intent": "goodbye",
        "patterns": ["bye", "goodbye", "see you", "talk later"],
        "answer": "Thanks for chatting with Force Dynamic Pro. We'll be here when you're ready to book your sound and lighting. Have a great day!",  # noqa: E501
    },
    {
        "intent": "thanks",
        "patterns": ["thank you", "thanks", "appreciate"],
        "answer": "You're welcome! Is there anything else I can help you with?",
    },
]


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def _pricing_answer(packages: list[dict] | None) -> str:
    if not packages:
        return (
            "Pricing depends on the package, guest count and add-ons. "
            "Tell me about your event and I'll build you an exact quote."
        )
    ordered = sorted(packages, key=lambda p: float(p.get("base_price") or 0))
    lines = "\n".join(f"• {p['name']}: from {p['price_display']}" for p in ordered)
    return (
        f"Here are our starting prices:\n{lines}\n\n"
        "Some packages add a per-guest rate above their minimum. "
        "Tell me your package, guest count and date and I'll give you an exact quote."
    )


def answer(text: str, catalog_summary: str = "", packages: list[dict] | None = None) -> str | None:
    """Return a rule-based FAQ answer, or None if nothing matches."""
    query = _normalize(text)
    for entry in FAQ_ENTRIES:
        if any(p in query for p in entry["patterns"]):
            answer_text = entry["answer"]
            if answer_text == "__pricing__":
                return _pricing_answer(packages)
            if answer_text is None:
                # dynamic package detail
                answer_text = _package_detail_answer(query, catalog_summary)
            if answer_text:
                return answer_text
    return None


def _package_detail_answer(query: str, catalog_summary: str) -> str | None:
    # Very lightweight: if the catalog summary is provided, echo a relevant line.
    for name in (
        "acoustic set",
        "wedding package",
        "major concert",
        "dj party",
        "corporate",
        "festival",
    ):
        if name in query and name in catalog_summary.lower():
            start = catalog_summary.lower().find(name)
            chunk = catalog_summary[start : start + 400]
            return f"Here's what I know about the {name.title()}:\n{chunk}\n\nWould you like to check availability or book it?"  # noqa: E501
    return None


# ----------------------------------------------------------------- catalog
def catalog_summary(packages: list[dict]) -> str:
    """Build a compact text summary of the catalog for LLM grounding."""
    lines = []
    for p in packages:
        items = ", ".join(f"{i['quantity']}x {i['equipment_name']}" for i in p.get("items", []))
        lines.append(
            f"- {p['name']} ({p['category']}): {p['price_display']}, {p.get('min_guests', 0)}-{p.get('max_guests') or 'many'} guests. "  # noqa: E501
            f"Includes: {items}."
        )
    return "\n".join(lines)
