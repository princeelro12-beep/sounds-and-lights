"""AI booking assistant (Grok / any OpenAI-compatible model) with tool calling.

The model holds the conversation; facts come from tools that call the same
service layer as the website:

* ``check_availability`` – live equipment availability for a time window
* ``get_quote``          – the exact server-side price
* ``get_package_details``– what a package includes
* ``create_booking_link``– a pre-filled booking-form link (the customer submits it)
* ``lookup_booking``     – status of a booking, only with the matching email

The assistant can never create, change or cancel a booking by itself: those
stay with the customer (booking form / manage page) or staff.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlencode

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import DomainError
from app.core.time_utils import format_date_long, format_time12, to_local, utcnow
from app.models.booking import Booking
from app.services.availability_service import check_package_availability_by_window
from app.services.booking_service import booking_manage_url, verify_booking_access
from app.services.catalog_service import get_package, list_equipment, list_packages
from app.services.pricing_service import compute_quote

logger = logging.getLogger(__name__)

MAX_TOOL_ROUNDS = 4
HISTORY_TURNS = 12


@dataclass
class AssistantResult:
    text: str
    actions: list[dict[str, str]] = field(default_factory=list)
    tools_used: list[str] = field(default_factory=list)


def _tool(name: str, description: str, properties: dict, required: list[str]) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {"type": "object", "properties": properties, "required": required},
        },
    }


_DATE = {"type": "string", "description": "Event date as YYYY-MM-DD"}
_TIME = {"type": "string", "description": "24-hour time as HH:MM"}
_ADDONS = {
    "type": "array",
    "description": "Optional extra equipment",
    "items": {
        "type": "object",
        "properties": {"equipment_id": {"type": "integer"}, "quantity": {"type": "integer", "minimum": 1}},
        "required": ["equipment_id", "quantity"],
    },
}


class BookingAssistant:
    def __init__(self, db: Session, llm) -> None:
        self.db = db
        self.llm = llm
        self.packages = list(list_packages(db, active_only=True))
        self.addons = list(list_equipment(db, addons_only=True))
        self.slugs = [p.slug for p in self.packages]

    # ------------------------------------------------------------ prompt
    def system_prompt(self) -> str:
        money = settings.format_money
        now = to_local(utcnow())
        catalog = "\n".join(
            f"- {p.slug} — {p.name} ({p.category.value}): from {money(p.base_price)}"
            + (f" + {money(p.per_guest_price)}/guest above {p.min_guests}" if p.pricing_model.value == "per_guest" else "")
            + f"; {p.min_guests or 1}–{p.max_guests or 'any number of'} guests; "
            + f"includes {', '.join(f'{i.quantity}× {i.equipment.name}' for i in p.items[:8])}"
            + (" and more" if len(p.items) > 8 else "")
            for p in self.packages
        ) or "- (no packages available right now)"
        addons = "\n".join(
            f"- id {a.id} — {a.name}: {money(a.addon_price)} each" for a in self.addons
        ) or "- (none)"
        deposit = int(round(settings.deposit_rate * 100))
        return f"""You are the friendly online booking assistant for {settings.app_name}, a professional sound & lights rental company.
Today is {format_date_long(now)}, {format_time12(now)} ({settings.default_timezone}). Prices are in {settings.currency_code} ({settings.currency_symbol}).

How to help:
- Answer questions about packages, equipment, pricing, availability, policies and delivery.
- ALWAYS use the tools for availability, prices/quotes and booking lookups. Never guess a price, a discount or whether a date is free.
- To book: find out the package, event date, start and end time and guest count (suggest a package if they're unsure), check availability, then call create_booking_link. Tell the customer to tap the button to review details and send the request. You cannot create, change or cancel bookings yourself.
- To change or cancel an existing booking: point them to the Manage booking page (/booking/lookup) or our team.
- Booking lookups need both the booking reference (FDP-XXXXXX) and the email used to book.
- Convert relative dates ("next Saturday", "Feb 14") to YYYY-MM-DD yourself using today's date. If a time is missing, ask.
- If you don't know something, say so and share the contact details. Never invent packages, equipment, prices, policies or promo codes.
- Style: warm, concise (2–5 short sentences or a short "-" list). Use **bold** sparingly. No tables or headings. Reply in the customer's language.
- Stay on topic: events, sound, lighting, staging and this business. Politely decline unrelated requests.

Business facts:
- Contact: phone {settings.contact_phone}, email {settings.contact_email}, address {settings.contact_address}
- Hours: {settings.business_hours}
- Service area: {settings.service_area}
- A {deposit}% deposit confirms a booking; the balance is due before the event.
- New requests hold the equipment for {settings.pending_hold_hours} hours while we confirm.
- Pending requests can be cancelled anytime; confirmed bookings can be cancelled online up to {settings.free_cancel_hours} hours before the event.
- Bookings need at least {settings.min_lead_time_hours} hours' notice and can be made up to {settings.max_booking_days_ahead} days ahead.
- Every package includes delivery, professional setup and teardown; the crew arrives before the event to set up.

Packages (slug — name):
{catalog}

Optional add-on equipment:
{addons}"""

    # ------------------------------------------------------------- tools
    def tools(self) -> list[dict]:
        slug = {"type": "string", "enum": self.slugs, "description": "Package slug"}
        return [
            _tool(
                "check_availability",
                "Check live equipment availability for a package and time window.",
                {"package_slug": slug, "date": _DATE, "start_time": _TIME, "end_time": _TIME},
                ["package_slug", "date", "start_time", "end_time"],
            ),
            _tool(
                "get_quote",
                "Calculate the exact price (with tax, deposit and optional add-ons / promo code).",
                {
                    "package_slug": slug,
                    "guest_count": {"type": "integer", "minimum": 1},
                    "add_ons": _ADDONS,
                    "promo_code": {"type": "string"},
                },
                ["package_slug"],
            ),
            _tool(
                "get_package_details",
                "Get the full description and equipment list of a package.",
                {"package_slug": slug},
                ["package_slug"],
            ),
            _tool(
                "create_booking_link",
                "Create a pre-filled booking form link the customer opens to review and submit their booking.",
                {
                    "package_slug": slug,
                    "date": _DATE,
                    "start_time": _TIME,
                    "end_time": _TIME,
                    "guest_count": {"type": "integer", "minimum": 1},
                    "add_ons": _ADDONS,
                },
                ["package_slug"],
            ),
            _tool(
                "lookup_booking",
                "Look up an existing booking. Requires the reference and the email address used to book.",
                {"reference": {"type": "string", "description": "e.g. FDP-ABC123"}, "email": {"type": "string"}},
                ["reference", "email"],
            ),
        ]

    def _package(self, slug: str):
        package = get_package(self.db, slug or "")
        if package is None:
            raise DomainError(f"Unknown package '{slug}'. Valid slugs: {', '.join(self.slugs)}")
        return package

    @staticmethod
    def _addon_param(add_ons: list[dict] | None) -> str:
        pairs = [f"{int(a['equipment_id'])}:{int(a.get('quantity', 1))}" for a in (add_ons or []) if a.get("equipment_id")]
        return ",".join(pairs)

    def _booking_url(self, args: dict) -> str:
        params = {"package": args["package_slug"]}
        for key, param in (("date", "date"), ("start_time", "start"), ("end_time", "end"), ("guest_count", "guests")):
            if args.get(key):
                params[param] = str(args[key])
        addons = self._addon_param(args.get("add_ons"))
        if addons:
            params["addons"] = addons
        return "/book?" + urlencode(params)

    def run_tool(self, name: str, raw_args: str, actions: list[dict]) -> dict[str, Any]:
        try:
            args = json.loads(raw_args or "{}")
            if not isinstance(args, dict):
                raise ValueError("arguments must be an object")
        except ValueError:
            return {"error": "Invalid tool arguments; send a JSON object."}
        try:
            handler = getattr(self, f"_t_{name}", None)
            if handler is None:
                return {"error": f"Unknown tool {name}"}
            return handler(args, actions)
        except DomainError as exc:
            return {"error": exc.message}
        except Exception:
            logger.exception("assistant tool %s failed", name)
            self.db.rollback()
            return {"error": "That lookup failed. Apologise and suggest contacting the team."}

    def _t_check_availability(self, args: dict, actions: list[dict]) -> dict:
        package = self._package(args.get("package_slug"))
        result = check_package_availability_by_window(
            self.db,
            package_slug=package.slug,
            event_date=args.get("date"),
            start_time=args.get("start_time"),
            end_time=args.get("end_time"),
            timezone=settings.default_timezone,
        )
        if result["available"]:
            actions.append({"type": "link", "label": f"Book {package.name} for this date", "url": self._booking_url(args)})
        return {
            "package": package.name,
            "available": result["available"],
            "unavailable_equipment": [c["name"] for c in result["conflicts"]],
            "available_alternatives": [
                {"slug": a["slug"], "name": a["name"], "from_price": settings.format_money(a["base_price"])}
                for a in result["alternatives"]
            ],
            "note": f"Setup starts {package.setup_minutes} minutes before the event.",
        }

    def _t_get_quote(self, args: dict, actions: list[dict]) -> dict:
        package = self._package(args.get("package_slug"))
        guests = args.get("guest_count")
        if guests and package.max_guests and int(guests) > package.max_guests:
            return {"error": f"{package.name} supports up to {package.max_guests} guests — suggest a larger package."}
        q = compute_quote(
            self.db,
            package=package,
            guest_count=int(guests) if guests else None,
            add_on_selections=[
                {"equipment_id": int(a["equipment_id"]), "quantity": max(1, int(a.get("quantity", 1)))}
                for a in (args.get("add_ons") or [])
            ],
            promo_code=args.get("promo_code") or None,
        )
        money = settings.format_money
        return {
            "package": package.name,
            "package_price": money(q["package_price"]),
            "extras": money(q["extras_total"]),
            "delivery": money(q["delivery_fee"]),
            "discount": money(q["discount"]),
            "promo": q["promo_message"],
            "tax": money(q["tax_amount"]),
            "total": money(q["total"]),
            "deposit_to_confirm": money(q["deposit_amount"]),
        }

    def _t_get_package_details(self, args: dict, actions: list[dict]) -> dict:
        p = self._package(args.get("package_slug"))
        actions.append({"type": "link", "label": f"See {p.name}", "url": f"/packages/{p.slug}"})
        return {
            "name": p.name,
            "tagline": p.tagline,
            "description": p.description,
            "pricing": p.pricing_model.value,
            "from_price": settings.format_money(p.base_price),
            "per_guest_price": settings.format_money(p.per_guest_price),
            "guests": f"{p.min_guests or 1}–{p.max_guests or 'unlimited'}",
            "setup_minutes": p.setup_minutes,
            "teardown_minutes": p.teardown_minutes,
            "equipment": [f"{i.quantity}× {i.equipment.name}" for i in p.items],
        }

    def _t_create_booking_link(self, args: dict, actions: list[dict]) -> dict:
        package = self._package(args.get("package_slug"))
        url = self._booking_url(args)
        actions.append({"type": "link", "label": f"Continue booking — {package.name}", "url": url})
        return {"url": url, "instruction": "Tell the customer to tap the 'Continue booking' button below your reply."}

    def _t_lookup_booking(self, args: dict, actions: list[dict]) -> dict:
        reference = str(args.get("reference", "")).strip().upper()
        booking = self.db.query(Booking).filter(Booking.reference == reference).first()
        # same answer whether the reference exists or not, so references can't be probed
        if booking is None or not verify_booking_access(booking, email=str(args.get("email", ""))):
            return {"error": "No booking matches that reference and email. Ask them to double-check both."}
        actions.append({"type": "link", "label": f"Open booking {booking.reference}", "url": booking_manage_url(booking)})
        money = settings.format_money
        return {
            "reference": booking.reference,
            "package": booking.package_name,
            "date": format_date_long(booking.event_date),
            "time": f"{format_time12(booking.start_time)} – {format_time12(booking.end_time)}",
            "status": booking.status.value,
            "payment_status": booking.payment_status.value.replace("_", " "),
            "total": money(booking.total),
            "balance_due": money(booking.balance_due),
        }

    # -------------------------------------------------------------- loop
    def respond(self, history: list[dict[str, str]]) -> AssistantResult:
        messages: list[dict[str, Any]] = [{"role": "system", "content": self.system_prompt()}, *history]
        tools = self.tools()
        actions: list[dict] = []
        used: list[str] = []
        for _ in range(MAX_TOOL_ROUNDS):
            reply = self.llm.chat(messages, tools=tools)
            calls = list(getattr(reply, "tool_calls", None) or [])
            if not calls:
                return self._finish(reply.content, actions, used)
            messages.append(
                {
                    "role": "assistant",
                    "content": reply.content or "",
                    "tool_calls": [
                        {"id": c.id, "type": "function", "function": {"name": c.function.name, "arguments": c.function.arguments}}
                        for c in calls
                    ],
                }
            )
            for call in calls:
                used.append(call.function.name)
                result = self.run_tool(call.function.name, call.function.arguments, actions)
                messages.append({"role": "tool", "tool_call_id": call.id, "content": json.dumps(result, default=str)})
        # tool budget exhausted: ask for a final answer without tools
        reply = self.llm.chat(messages)
        return self._finish(reply.content, actions, used)

    @staticmethod
    def _finish(text: str | None, actions: list[dict], used: list[str]) -> AssistantResult:
        text = (text or "").strip()
        if not text:
            raise RuntimeError("model returned an empty reply")
        unique, seen = [], set()
        for a in actions:
            if a["url"] not in seen:
                seen.add(a["url"])
                unique.append(a)
        return AssistantResult(text=text, actions=unique[-3:], tools_used=used)
