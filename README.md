# Force Dynamic Pro — Sound & Lights Online Booking & Reservation System

A full-stack booking, reservation and availability platform for **Force Dynamic Pro
Lights And Sound Rental**, with a rule-first chatbot (OpenAI / LangChain integration
layer), an admin dashboard, and server-side collision detection.

## Contents

```
force-dynamic-pro/
├── app/                # FastAPI application (models, services, API, templates)
├── static/             # CSS (Tailwind) and vanilla JavaScript
├── tests/              # Pytest suite
├── .env.example        # Environment configuration
├── pyproject.toml      # Project metadata & lint/format/test config
├── requirements.txt    # Runtime dependencies (pinned)
├── requirements-dev.txt# Test / dev dependencies
├── run.py              # `python run.py` to start the dev server
└── README.md
```

## Stack

| Layer | Choice |
|---|---|
| Backend | FastAPI 0.159 + Uvicorn 0.54 |
| ORM | SQLAlchemy 2.1 (synchronous, threadpool) |
| Database | SQLite default (WAL), PostgreSQL via `DATABASE_URL` |
| Templates | Jinja2 + Tailwind CSS (CDN, no build step) + a shared component stylesheet (`static/css/app.css`) |
| Auth | PBKDF2-HMAC-SHA256 + HMAC-signed session cookie + double-submit CSRF |
| Chatbot | Rule-first intent router + entity slot-filling; optional OpenAI/LangChain fallback |

## Quick start

```bash
# 1. Create a virtual environment
python -m venv .venv
.\.venv\Scripts\activate        # Windows PowerShell
# source .venv/bin/activate     # macOS / Linux

# 2. Install dependencies
pip install -r requirements-dev.txt

# 3. Configure (optional)
copy .env.example .env          # Windows
# cp .env.example .env          # macOS / Linux
# Edit .env (ADMIN_PASSWORD, SECRET_KEY, etc.)

# 4. Run
python run.py                   # -> http://127.0.0.1:8000

# 5. Run the test suite
pytest
```

The app seeds itself on first launch: 6 packages (Acoustic Set, DJ Party Package,
Wedding Package, Corporate Conference AV, Festival / Outdoor Stage, Major Concert
Setup), ~51 equipment items, 3 promo codes, and an admin account
(`admin` / `admin12345` — change these in production).

## Core features

### Equipment & package catalog
Curated packages with itemised components, pricing (flat or per-guest), guest ranges,
setup/teardown buffers, and delivery fees. Add-on equipment can be attached to any
booking. Admin can CRUD equipment and packages.

### Reservation engine
- Date/time picker with timezone-aware UTC storage (DST-safe via `zoneinfo`/`tzdata`).
- Collision detection prevents double-booking: inventory is held per equipment for the
  event window **plus** package setup & teardown buffers, using half-open intervals so
  back-to-back events never conflict.
- Availability is re-checked **inside** the transaction: SQLite takes `BEGIN IMMEDIATE`
  (write lock at transaction start); PostgreSQL uses `SELECT ... FOR UPDATE` with
  deterministic ID ordering to avoid deadlocks.
- `PENDING` bookings auto-expire (default 48 h) and release held equipment.
- Status lifecycle: `pending → confirmed → completed` or `pending → cancelled/rejected`.

### AI chat assistant (Grok)
- A floating **chat widget** on every public and customer page (plus the full-screen `/chat` page)
  share one conversation.
- With `LLM_PROVIDER=grok` and an `XAI_API_KEY`, conversations are handled by **xAI Grok**
  (default model `grok-4.3`; set `XAI_MODEL=grok-4.7` for xAI's newest flagship). Grok's
  instructions include the live catalogue, add-ons, prices and policies on every message.
- Grok answers facts through **tools** that call the same services as the website:
  `check_availability`, `get_quote`, `get_package_details`, `create_booking_link` and
  `lookup_booking` (which needs the booking's email). Replies can carry buttons, such as
  "Continue booking", that open a pre-filled booking form.
- Grok **never writes to the database**: the customer submits the booking form themselves,
  and changes/cancellations go through the manage page or staff.
- **Fallback:** no key, a timeout or an xAI error → the built-in rule engine answers (FAQ,
  availability and in-chat booking), so the chat never goes silent.
- **Cost guard:** `CHAT_RATE_LIMIT_PER_MINUTE` (default 12) caps messages per visitor.
- Privacy note: chat messages are sent to xAI when Grok is enabled.

### Admin dashboard
Session-cookie + CSRF-protected admin area to:
- Approve/reject bookings, record deposits & payments.
- Manage equipment inventory and packages (CRUD).
- View stats (pending, upcoming 7-day events, monthly revenue) and a weekly schedule
  showing load-in → event → load-out blocks.

### Notifications & self-service
- SMTP email (booking confirmations, status changes, admin alerts) with a console
  backend when SMTP isn't configured; optional Twilio-compatible SMS.
- Public booking lookup/cancel by reference + email (free cancellation up to 72 h before
  confirmed events).

## Using the app

| Who | Where | What they can do |
|---|---|---|
| Guests | `/`, `/packages`, `/book` | Browse, check live availability, get an instant quote and book — no account needed. After booking they get a private link (also emailed) to view or cancel. |
| Guests | `/booking/lookup` | Find a booking with its reference + email. |
| Customers | `/customer/dashboard` | Next-event countdown, all bookings, payment balances, messages with the team, account settings. Sign in with username **or** email. |
| Everyone | `/chat` | Assistant that answers FAQs, checks dates and can book. It asks for the booking's email before revealing or cancelling a booking. |
| Staff | `/admin/login` | Approve/decline requests, record payments, weekly crew schedule with load-in/out times, pick lists, inventory, packages, promo codes, customers, earnings, messages. |

Demo customer (when `SEED_DEMO_DATA=true` on a fresh database): `alice_smith` / `AliceEvents2024!`.

## Configuration

Copy `.env.example` to `.env`. Key settings:

- `DATABASE_URL` — SQLite file (default), MySQL (`mysql+pymysql://…`, e.g. XAMPP) or PostgreSQL.
- `SECRET_KEY` — required; generate with `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
  It also signs guests' private booking links, so changing it invalidates links already emailed.
- `ADMIN_USERNAME` / `ADMIN_PASSWORD` — used **only when the admin account is first created**.
  After that, change the password from *Admin → Profile*; restarts no longer overwrite it.
- `SITE_URL` — public address used for links in emails.
- `CURRENCY_CODE` / `CURRENCY_SYMBOL` / `CURRENCY_LOCALE` — money formatting everywhere (default ₱ / PHP).
- `SEED_DEMO_DATA` — on an empty database, also create sample customers and bookings (default `true`).
- `LLM_PROVIDER=grok` + `XAI_API_KEY` (+ optional `XAI_MODEL`) — turns on the Grok AI assistant.
- `OPENAI_API_KEY` — alternative OpenAI-backed assistant (optional; rules always work).
- `SMTP_*` — email notifications (optional; emails are written to the log when SMTP is blank).

## Testing

```bash
pytest
```

The suite uses its own `test.db` (your development database is never touched) and covers
collision detection (overlap, back-to-back, setup/teardown buffers, cancelled-hold release),
booking lifecycle, guest access control, quote math and input validation, promo codes, admin
CRUD, chatbot behaviour, and a smoke test that renders every page.

## Deployment notes

- The app runs on a single Uvicorn worker by default (ideal for a local demo).
- For production, switch `DATABASE_URL` to PostgreSQL, set `COOKIE_SECURE=true`,
  use a strong `SECRET_KEY`, run behind a reverse proxy (TLS), and set
  `LLM_PROVIDER=openai` with a valid `OPENAI_API_KEY`.

## License

Internal project — Force Dynamic Pro.
