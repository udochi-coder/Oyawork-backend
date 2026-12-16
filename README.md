# OyaWork API

The backend for **OyaWork**, a marketplace that connects manual and trade workers in Lagos with the households and businesses that need them. It covers the whole job: a worker is found, a price is agreed, the employer's money is held, the work is done and tracked, and the worker is paid or a dispute is settled.

Django 6.1 and Django REST Framework, PostgreSQL in production (SQLite locally), JWT authentication, Paystack for payments and payouts. The React and TypeScript client lives in [Oyawork-frontend](https://github.com/udochi-coder/Oyawork-frontend), with a live preview at [oyawork-seven.vercel.app](https://oyawork-seven.vercel.app/).

**API documentation:** run the server and open `/swagger/` (or `/redoc/`). The OpenAPI schema is at `/swagger.json`.

## How a job moves through the system

```
Job posted ──► matching ──► HiringRequest ──► Booking ──► Escrow ──► payout
  (employer)    (who sees it)  pending            pending_payment   held        released / refunded / split
                               negotiating ◄─┐    scheduled         frozen (dispute)
                               accepted      │    en_route
                               rejected      │    arrived
                               cancelled     │    in_progress
                               expired       │    completed ──► confirmed & paid
                                counter offers    cancelled / disputed
```

- **Hiring requests** hold the price conversation between one worker and one job. Either side can open one, and every counter offer is stored as a `Negotiation` row, so the agreed price has a full history.
- **Bookings** have an explicit state machine. Services check the current status before every action (`_require_status`) and refuse moves that are not allowed, such as starting work on an unpaid booking.
- **Escrow** holds the employer's payment until the employer confirms the work or a dispute is resolved. A dispute freezes it, and the outcome releases it to the worker, refunds the employer or splits it.

## Matching

`jobs/matching.py` decides which workers see a job:

- verified, active and currently available;
- has one of the required skills (or works in the job's category);
- within the smaller of the job's and the worker's preferred radius, by haversine distance;
- reliability score of at least 70%, unless the worker has no completed jobs yet, so new workers still get a first chance.

## Money: where correctness matters most

`payments/services.py` treats every balance change as something that can be retried, raced or forged:

- **Row locks.** Wallets, escrows, payment intents and withdrawals are read with `select_for_update()` inside `transaction.atomic()`, so two requests cannot spend the same balance or settle the same escrow twice.
- **Idempotent payment handling.** `apply_successful_intent` locks the intent and returns early if it is already successful. A Paystack webhook that arrives twice, or arrives after the client has already verified the payment, credits the account once.
- **Verified webhooks.** Webhook bodies are checked against Paystack's HMAC-SHA512 signature with a constant-time comparison before anything is applied.
- **Amounts are checked, not trusted.** A payment is applied only if Paystack reports at least the expected amount. An escrow split must add up exactly to the escrowed amount, and an escrow that is already settled cannot be settled again.
- **Decimal money.** Amounts use `Decimal` throughout, and the platform fee is taken from the worker's share at release.
- **Payout failures are handled.** When a Paystack transfer fails, the withdrawal is marked failed and the balance is returned, instead of the money vanishing.

## Trust and safety

- **Identity:** phone and email verification codes (SMS through Termii), and NIN plus selfie verification through Dojah, with the name on the ID matched against the profile.
- **Reliability score:** the share of a worker's bookings they actually completed. Matching uses it, and both sides leave **reviews** after a job.
- **Disputes** (`reports`): either side can raise one with a reason. The escrow freezes until an admin resolves it.
- **Location pings and before-and-after photos** (`tracking`) record the worker's journey to the job and the work itself.
- **Messaging** between the two sides, with unread counts.

## Project layout

| App | What it owns |
|---|---|
| `accounts` | Users, worker and employer profiles, registration, JWT login, verification |
| `jobs` | Categories, skills, job posts, matching |
| `bookings` | Hiring requests, negotiations, bookings and their state machine |
| `payments` | Wallets, transactions, escrow, Paystack checkout, webhooks and payouts |
| `messaging` | Conversations and messages |
| `reviews`, `reports`, `tracking` | Ratings, disputes, location pings and job evidence |
| `core` | Shared permissions, middleware, utilities and the health check |

## Run it locally

```bash
python -m venv .venv && source .venv/bin/activate   # Python 3.12+
pip install -r requirements.txt
cp .env.example .env          # leave DATABASE_URL empty to use SQLite
python manage.py migrate
python manage.py runserver    # then open http://localhost:8000/swagger/
```

Set `DEMO_PAYMENTS=True` and `DEMO_OTP=True` in `.env` to try every flow without Paystack or SMS keys.

## Tests

```bash
python manage.py test
```

44 tests cover the full hire-to-payout flow, wallet withdrawals and failed transfers, email and phone verification codes, identity checks, unread message counts and database configuration. They run on every push in GitHub Actions.

## Deployment

Hosted on Render with PostgreSQL. `build.sh` installs dependencies, collects static files, checks the database connection with a clear error message (`check_db`), runs migrations and creates the first admin account from environment variables (`ensure_admin`), since Render's free plan has no shell.
