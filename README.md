# supplier-order-adapter

HackFW: MADE Challenge submission — **Supplier Relationship Management** track.

A Django REST Framework service that keeps a supplier graph, an order line's receiving status, and a webhook-driven status feed as one living system. A part can have several suppliers (different lead time, price, and certification level), and this makes that relationship queryable, keeps order-line state current as receiving events come in, and publishes status changes outward over a signed webhook — instead of three separate spreadsheets that drift out of sync.

![The receiving desk](docs/screenshots/01-receiving-desk.jpg)

![A delivery's audit trail, with restore](docs/screenshots/05-history-and-restore.jpg)

[All screenshots](docs/screenshots/README.md) · [Domain primer](docs/domain_primer.md) · [Decision log](docs/decisions.md)

## What's here

- **Knowledge graph** of suppliers, parts, and certifications — "who else can supply this part, and at what lead time/price/certification level" — answered with plain `select_related` queries (no N+1s; verified via Hunter trace, see below).
- **Receiving workflow** — recording a receiving event against an order line, inside a transaction, recomputing that line's received quantity and status (`pending` → `partial`/`received`/`flagged`), and the purchase order's status (`open` → `partial`/`received`): an order is received once every line has its good units, even if a line is flagged. `closed` and `cancelled` orders are left alone, and `python manage.py update_order_statuses` corrects orders recorded before this. One delivery records at most 1,000,000 units. Over-delivery is accepted: the demo page asks for confirmation first, and the supplier's webhook states how many units are over (`quantity_over`).
- **Webhook dispatcher** — after a receiving event commits, an HMAC-SHA256-signed `order_line.*` event is POSTed to a subscriber URL, outside the DB transaction so a slow/down subscriber never holds a lock open. A send that does not get a 2xx answer (a redirect is not followed) is kept, listed on the desk under "Not delivered", and can be resent there. `python manage.py retry_webhooks --watch`, run in a second terminal, retries automatically: after 30 seconds, 2 minutes, 10 minutes, then hourly, giving up after 24 hours or at once on a 400, 401, 403, 404 or 410. A supplier's `Retry-After` in seconds is waited out, up to 24 hours. The desk warns at the top when a supplier has not been told of something, and says whether that loop is running.
- **Minimal demo UI** (`/demo/`) — a self-contained page to submit a receiving event and watch the order line's status and the webhook delivery log update live, without needing a separate frontend or a second terminal. Each line also has "Who else supplies this?", which compares the part's other suppliers with the one on the order (delivery time, price, certification, contact), using the terms on file today. "Delivery history" lists every delivery recorded against a line (date, quantity, condition, note and who recorded it), with totals by condition. A delivery recorded wrongly can be cancelled there, with a reason: it stays in the history, the line and purchase order are worked out again, and the supplier is sent `order_line.corrected`. A supervisor (an account with staff status, set in `/admin/`) can restore a cancelled delivery; every cancellation and restore stays in the history. Status tiles and search narrow the order lines, and each line has a "Receive" button that fills in the outstanding quantity.

## Setup

Requires Python 3.12+ and a clone of this repo.

```bash
git clone https://github.com/g-builder-0/supplier-order-adapter.git
cd supplier-order-adapter
python -m venv .venv
.venv\Scripts\activate        # Windows; use `source .venv/bin/activate` on macOS/Linux
pip install -r requirements-dev.txt   # runtime only: requirements.txt
```

### Environment variables

Copy `.env.example` to `.env` and fill in real values:

```bash
cp .env.example .env
```

| Variable | Purpose |
|---|---|
| `DJANGO_SECRET_KEY` | Django's secret key. Generate one, don't reuse the example. |
| `DJANGO_DEBUG` | `True` for local/demo use. |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated hosts, e.g. `localhost,127.0.0.1`. |
| `WEBHOOK_SECRET` | Master key for signing webhooks. Each supplier's own secret is derived from it: HMAC-SHA256 of `supplier:<id>`. |

### Database and seed data

```bash
python manage.py migrate
python manage.py seed_demo_data
```

`seed_demo_data` is idempotent (`get_or_create`/`update_or_create` throughout) — running it more than once won't create duplicates. It creates 5 suppliers, 10 parts, 21 supplier↔part coverage rows (with varying lead time, certification level, and unit price), and 3 purchase orders with order lines.

### Make an account

Recording deliveries needs a sign-in. Create your own account (there is no seeded one); further accounts can be added at `/admin/`. After 5 wrong passwords in a row a user name is locked for 15 minutes; an administrator can unlock it early by deleting its record under "Sign-in attempts records" in `/admin/`.

```bash
python manage.py createsuperuser
```

### Run it

```bash
python manage.py runserver
```

Then open **http://127.0.0.1:8000/demo/** in a browser and sign in — this is the easiest way to see the whole system end to end in one place: submit a receiving event, watch the order line's status update, and watch the webhook delivery log (polled every 2 seconds) confirm the signed webhook arrived and verified.

## Tests and lint

```bash
python manage.py test
node --test "frontend_tests/*.test.js"   # needs Node.js 20+; no packages
ruff check .
python manage.py makemigrations --check --dry-run
```

## Key API endpoints

| Method & path | What it does |
|---|---|
| `POST /api/receiving-events/` | Signed in, with CSRF token. Record a receiving event against an order line, saved with your account; recomputes that line's status and dispatches a signed webhook. Send an optional `submission_id` (a UUID) to have a repeat answered with `"duplicate": true` instead of counted again. |
| `POST /api/receiving-events/<id>/cancel/` | Signed in, with CSRF token. Cancel a delivery you recorded (supervisors: anyone's; otherwise 403); send a `reason`, which is kept here and not sent to the supplier. A second cancellation answers 409. |
| `POST /api/receiving-events/<id>/restore/` | Supervisors (staff accounts), with CSRF token. Restore a cancelled delivery; answers 409 if it is not cancelled. |
| `GET /api/parts/<sku>/suppliers/` | Signed in. Every supplier for a given part, with lead time, certification level, and price — "who else could supply this." |
| `GET /api/suppliers/<pk>/certifications/` | Signed in. Every part a given supplier is certified/able to provide. |
| `GET /api/demo/failed-webhooks/` | Webhooks not yet delivered (demo-only, signed in). |
| `POST /api/demo/failed-webhooks/<id>/resend/` | Retry one of them (demo-only, signed in). |
| `GET /api/demo/order-lines/<id>/deliveries/` | Every delivery recorded against one order line (demo-only, signed in; backs the desk's delivery history). |
| `GET /api/demo/delivery-warning/` | What suppliers have not been told, and whether automatic retries are running (demo-only, signed in). |
| `GET /api/demo/webhook-log/` | Last 20 webhook deliveries received (demo-only, signed in; backs the `/demo/` page's live log). |
| `POST /api/demo/webhook-receiver/<supplier id>/` | Demo-only stand-in for one supplier's system — verifies the HMAC signature and logs the delivery. |

## How this was built

Each phase was built, then traced end-to-end with [Hunter](https://github.com/ionelmc/python-hunter) (a Python execution tracer) to verify what the code was actually doing — in particular, confirming `select_related` queries produce one SQL JOIN rather than an N+1 pattern. The trace scripts live in `tracing/`.

## Notes for a judge or reviewer

- `db.sqlite3` and `.env` are gitignored — nothing sensitive is in this repo.
- The desk, recording deliveries and the two supplier read APIs need a sign-in; only the stand-in webhook receiver is open. This is a working prototype, not a hardened production surface.
- Every supplier system in the demo is simulated: it is this same app's `/api/demo/webhook-receiver/<supplier id>/`. The signing, sending and verification code is what would run against a real supplier's URL. `seed_demo_data` sets these URLs for port 8000 (change with `--base-url`); a supplier without a URL is sent nothing.

## Known limitations

- Demo data (suppliers, parts, prices, purchase orders) is invented by `seed_demo_data`; no real supplier or service is involved.
- The demo page's DOM wiring (`demo.js`) is not run by any automated browser test; its pure helpers are unit-tested with Node, the page's colours and markup are checked from the rendered HTML and static files, and the wiring was checked by hand in a browser.
- Only good units count as received. A damaged or mismatched delivery marks the line `flagged` until a later good delivery sets it to `partial` or `received`; returns, replacements and credits are not tracked. Lines recorded before this rule are not recalculated.
- A delivery cannot be edited in place. A restore adds its units back to the line, even if the same delivery has since been recorded again. `/admin/` cannot delete deliveries, but it can still change a line's figures by hand, with no record.
- Over-delivery has no tolerance setting, and keeping, returning or paying for extras is not tracked. The warning is only on the demo page (the API accepts over-delivery without one), and it uses the quantities the page last showed, so a delivery recorded elsewhere since it loaded is not counted.
- A repeat is recognised only by its `submission_id`: the desk keeps it while the server has not answered, but forgets it if the page is reloaded, callers that send none are not protected, and two people entering the same delivery still count it twice.
- Automatic retries run only while `retry_webhooks --watch` is running; nothing starts it, and the only warning is on the desk (no email). A supplier with no webhook URL is never warned about. A resent event carries the figures from when it was made, so it can arrive after a newer one, and a webhook can arrive twice; a receiver can order by `receiving_event_id` and de-duplicate by `event_type` with `receiving_event_id`, adding `cancellation_id` and which quantity is given for `order_line.corrected`. A failed send from before a cancellation can still be resent after it.
- One supplier's secret cannot be changed on its own (changing `WEBHOOK_SECRET` changes all of them), and there is no page or command to hand a supplier their secret.
- `seed_demo_data` prints a `→` character and fails if the console encoding cannot show it (for example output piped on Windows). It works in a normal PowerShell window.
- There is no webhook subscriber registration.
- The sign-in limit is per user name, so someone can lock a colleague out on purpose, and guessing one password across many names is not limited. If every administrator is locked out, wait 15 minutes. Records for mistyped names stay until deleted.
- Any account can record deliveries (no roles), and there is no password reset. There are no API keys, so only a signed-in browser session can read supplier information. Deliveries from before logins have no name, and the trace scripts in `tracing/` predate them.
- A badly formed `?exclude_supplier=` value, or a malformed request to the stand-in webhook receiver, gets a server error instead of a plain refusal.
- Deliveries can still be recorded on a cancelled purchase order, and `/admin/` does not check that an order line's supplier matches its order's.
- Without a `.env` file the app starts with debug on and publicly known secrets, so it must not be deployed that way.
- The stand-in webhook receiver stores any number of unsigned requests, and signatures carry no timestamp, so a captured webhook could be sent again.
