# FiHay Farm Manager

FiHay Farm Manager is a hosted, multi-farm agricultural management application. It keeps the farm-management features from v1.0 and adds secure logins, separate farm workspaces, role-based access, PostgreSQL support, persistent hosted uploads, and a PWA/offline queue for field use.

## What is included

- Farmer registration and login
- Separate farm workspaces with tenant isolation
- Roles: Owner, Manager, Field Officer, Viewer
- Optional platform administrator for client support and subscription administration
- Farm and plot records
- Crop cycles with duration and automatic expected harvest date
- Weekly crop updates
- Fertiliser and pesticide applications
- Expenses linked to crop cycles
- Receipt/photo/PDF uploads
- Harvests and produce stock
- Crop sales that reduce produce stock
- Livestock groups and individual animals
- Pregnancy, mating, birth, vaccination, deworming, sickness, treatment, recovery, death and sale events
- Livestock sales that reduce herd quantities
- Water sources
- Farm inventory for durable tools and consumables
- Incidents, attachments, lessons learned and knowledge base
- Rule-based farm-record help and search
- Master data administration
- Farm user administration
- Farm-only backup export
- Mobile-responsive PWA
- Offline text-form queue tied to the correct user and farm account

## Database

Production hosting uses `DATABASE_URL` and is intended for PostgreSQL. If `DATABASE_URL` is not set, FiHay uses a local SQLite database under `DATA_DIR` for development/testing.

## File storage

Receipt and incident files are stored under `DATA_DIR/uploads`. On a hosted service this path must be persistent. Use durable storage in production; a temporary Render filesystem does not preserve uploads across restarts.

## Important offline behaviour

The hosted application is online-first with offline field support:

1. Open a record form while connected. Only static assets are cached; private pages are not cached.
2. If connectivity drops while a farmer is using an already-open form, text-only form submissions can be queued in IndexedDB.
3. When connectivity returns, the queued record is sent only if the same user is signed into the same farm workspace.
4. Files such as receipt photos are not queued offline. Save the text record first and attach the file after reconnecting.

This prevents an offline record from one farmer silently syncing into another farmer's account on a shared device.

## Local test run

1. Install Python 3.11+.
2. Run `python -m pip install -r requirements.txt`.
3. Run `python -m uvicorn app:app --host 127.0.0.1 --port 8000`.
4. Open `http://127.0.0.1:8000`.
5. Register a test farm.

Local development defaults to SQLite and a development session secret. Do not use those defaults on the public internet.

## Production environment variables

- `DATABASE_URL` — PostgreSQL connection string
- `SECRET_KEY` — strong random session-signing secret
- `COOKIE_SECURE=1` — use secure HTTPS cookies
- `ALLOW_REGISTRATION=1` — allow farmer self-registration; set to `0` to restrict self-registration
- `DATA_DIR=/var/data` — persistent data/upload directory
- `ADMIN_EMAIL` — optional platform administrator email
- `ADMIN_PASSWORD` — optional platform administrator password
- `ADMIN_NAME` — optional platform administrator display name

## Access model

A self-registering farmer becomes the Owner of their farm workspace. Owners and Managers can manage master data and farm users. Field Officers can enter operational records. Viewers can read records but cannot submit changes. A platform administrator can switch into client farms for support.

## Deployment

See `render.yaml` for the Render deployment configuration. The app also includes a Dockerfile and can be deployed to other Docker-capable platforms with PostgreSQL and persistent file storage.

## Production safeguards and roadmap

Deploy with HTTPS, a strong session secret, configured email recovery and a durable data/upload storage policy. Application-level farm isolation, role checks, CSRF protection, login/reset throttling and password hashing are tested. Formal audit logging, MFA, database-level isolation, managed attachment storage and regular backup/restore exercises remain further production-hardening tasks.

## Subscription and workforce management

- Lite: P75/month or P720/year, one farm and one account.
- Standard: P150/month or P1,440/year, one farm and three accounts.
- Professional: P350/month or P3,360/year, three farms and five unique accounts.
- Enterprise: P750/month or P7,200/year, explicitly agreed farm and account limits.
- New farm owners receive a one-calendar-month Professional trial. Expired subscriptions retain entitled record access but cannot create or modify operating records until renewed. Existing farms retain access until a platform administrator assigns their plan.
- Clients request a plan on the subscription page; administrators verify the agreement/payment and activate or renew it manually. No automatic debit or payment gateway is provided.
- Standard adds employee profiles and tasks; Professional adds attendance, wage history, labour totals and printable signed receipts. Enterprise adds cross-farm workforce totals and owner approval before acknowledgement.
- An employee confirms the payment details and signs on a touch or mouse canvas using the manager's device. The recorded name, signature, receipt number, witness and timestamp are retained; signed receipts cannot be changed through the app. This is acknowledgement evidence, not an independently authenticated electronic identity.
- A wage receipt records payment already made; it does not transfer money, process statutory deductions or automatically post a farm expense. Avoid double-counting wages in finance entries.
- Sensitive workforce and billing forms require a connection. All packages support the existing offline queue for eligible open operational text forms. Files, private navigation and signature capture require connectivity.
- Advanced conversational AI, forecasts and deeper AI explanations remain planned. Current help uses rules and farm records.
- Startup creates additive subscription and workforce tables. Existing records are preserved; exercise upgrades on a non-production database before releasing.

## Premium management dashboard (December 2026)

The hosted app now includes a responsive management workspace, a 3/6/12-month financial overview, crop schedule and livestock/inventory reminders, and a finance-readiness report at `/reports`. CSV export and browser print/PDF use the selected farm and reporting period. The report is a management record summary rather than an audited statement: recorded payments are attributed to their original sale dates because there is no separate payment-date ledger.

Keep the existing Render `DATABASE_URL` pointing to the configured Neon database. No Render environment variables are changed by this release.

For shared-device privacy, the service worker caches only static assets, not authenticated farm records. Text-only record entry still queues from forms already opened online; navigation to another private page requires connectivity.

Run the integration smoke test against a temporary local database:

```sh
pip install -r requirements.txt httpx
PYTHONPATH=. python tests/test_premium.py
```

## Password recovery
The login page links to `/forgot-password`. Recovery tokens are random, stored by digest, bound to the existing credential version, expire after 30 minutes and can be used once. Password changes invalidate earlier authenticated sessions and outstanding recovery links. A new `password_reset_tokens` table is created by the app on startup; existing user and farm data are retained.

To enable automatic recovery emails on Render's free tier, use the Brevo HTTPS transactional email API (outbound SMTP ports are blocked). Verify the sender in Brevo and set these variables in Render's Environment settings, not GitHub:
- `MAIL_PROVIDER=brevo`
- `BREVO_API_KEY` (secret generated in Brevo)
- `BREVO_FROM_EMAIL` (verified sender)
- `BREVO_FROM_NAME` (optional, defaults to FiHay Farm Manager)
- `PUBLIC_BASE_URL=https://fihay-frms.onrender.com`

Recovery email contains a reset-page address and a separate single-use code so email click-tracking cannot put the code in a tracked URL. Test by requesting recovery for an account you control, then check delivery and complete the reset.

On hosting that allows outbound SMTP, set `MAIL_PROVIDER=smtp` (the default) and configure:
- `SMTP_HOST`, `SMTP_FROM`, `SMTP_PORT` (default 587), `SMTP_SECURITY` (`starttls` or `ssl`)
- `SMTP_USER` and `SMTP_PASSWORD` if the provider requires authentication
- `PUBLIC_BASE_URL` (HTTPS origin, defaults to the deployed FiHay URL)

Without mail configuration, recovery requests display contact details for verified manual support, not a false delivery confirmation. Never share recovery codes or passwords in repository files, email logs, or publicly. Run local tests using `PYTHONPATH=. python tests/test_password_recovery.py`.

## Animal production and reporting release candidate

- Animal management opens on a production dashboard. Group workspaces separate animal identification, breeding, care, daily measurements and stock movements. Individually tracked animals remain part of their opening group headcount, not additional stock.
- Births and losses change recorded headcount. The livestock sale action opens the financial sales module to create one linked sale and stock event. Legacy manual sale events are retained.
- The additive `livestock_production_records` table records dated group feed/water, applicable species output, and individual/group weight observations. No feed inventory deduction or expense posting is automatic. Measurement creation and correction require a connection. Snapshot and period summaries use recorded values; weight observations are not summed.
- Reports centre contains 30 detailed report types plus existing financial summary and transaction export. Dated reports support start/end filters; livestock reports support group filters. Current registers and due calendars are labelled snapshots. CSV exports protect spreadsheet formulas. Print uses browser PDF. Report catalogue and direct URLs enforce existing package, role and selected-farm restrictions.
- This is a release candidate: browser layout and PostgreSQL upgrade testing remain required prior to production deployment. Further work includes species workflows (incubation batches, lactation and weaning, paired internal transfers, dog breeding/boarding contracts), group-level costing and profitability, and auditable corrections.
