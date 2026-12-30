# Deployment and maintenance

## Hosting

Use a Linux Python 3.12 service with a supported patched PostgreSQL release, persistent encrypted storage for state, scheduled jobs and an HTTPS reverse proxy. Start with two Gunicorn workers and three threads per worker. Size using traffic, image decoding and database connection measurements. Multiple instances need a shared state volume with the same access controls. The included Procfile and gunicorn.conf.py work without a specific platform.

Use a separate database, credentials, storage and mail environment for each installation. Never promote the preview database, generated preview account, browser test data, sandbox checkout IDs or email queue. Serve static files through WhiteNoise. Do not mount STATE_DIR, its private documents or the source tree under a public URL. Serve /images/ through Django to enforce publication. Use a service account with read-only source access and write access to state. Apply TLS and encryption at rest to database traffic, backups and volumes. Run migrations with a separate schema owner when possible.

Vercel preview deployments use the platform-provided `VERCEL_URL` and `VERCEL_PROJECT_PRODUCTION_URL` for host and origin validation. Production continues to require the explicit `SITE_ORIGIN` setting.

## Environment

Provide the keys in .env.example through the hosting secret store. Do not commit an environment file. The application reads process variables.

| Variable | Requirement |
|---|---|
| ENVIRONMENT | Set to production. The production entry point refuses any other value. |
| SECRET_KEY | Generate at least 50 high-entropy characters privately, for example with Python secrets.token_urlsafe(64). Store independently for recovery. |
| SITE_ORIGIN | Exact HTTPS origin with no path. Use the same URL in Website settings. |
| DATABASE_URL | PostgreSQL URL with a scoped user, encoded password and provider-required TLS parameters. Prefer sslmode=verify-full and a trusted root CA. |
| STATE_DIR | Persistent absolute directory outside the release. Use 0700 permissions. Back up public/ and private/ consistently with the database. |
| TRUST_PROXY | Set to 1 only behind an isolated proxy that overwrites X-Forwarded-Proto and X-Real-IP. Otherwise leave 0. |
| HSTS_SUBDOMAINS, HSTS_PRELOAD | Leave 0 until all subdomains and permanent HTTPS commitments are reviewed. HSTS defaults to one year on the production host. |
| SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, FROM_ADDRESS | Authenticated STARTTLS sender with a verified domain. Default port 587. Configure the staff recipient separately. |
| STRIPE_KEY, STRIPE_WEBHOOK_SECRET | Leave empty until an approved sandbox or production integration is configured. Never place keys in templates or the content database. |
| LIVE_PAYMENTS_APPROVED | Default no. A live secret is accepted only in production with this explicitly set to yes. |
| PORT, WEB_CONCURRENCY | Internal listening port and worker count. Defaults are 3000 and 2. |

## Install and release

1. Provision the database, state volume, service identity, monitoring and restricted network. Start with incoming access limited to the release team. Bind the edge to the chosen domain after the client approves DNS changes. Point A/AAAA or CNAME records at the provider-specified destination. Obtain and renew TLS certificates. Redirect alternate hostnames at the edge.
2. Preserve Host. Overwrite all client-supplied forwarding headers. Set X-Real-IP to a verified source IP and X-Forwarded-Proto to the original scheme when using TRUST_PROXY. Deny direct worker access. Limit requests to 10 MiB including multipart overhead and use stricter limits on ordinary forms. Rate-limit login, reset, search and upload endpoints independently. Avoid query strings, request bodies, cookies, tokens, mail contents and IP addresses in general-purpose logs.
3. Use the approved secret store, then run the release steps below. The archive includes collected static assets. Regenerate them after source changes. Use seed and createinitialrevisions for the initial installation. Do not run seed --demo in production.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install --requirement requirements.txt
python manage.py check --deploy
python manage.py migrate --plan
python manage.py migrate --noinput
python manage.py seed
python manage.py createinitialrevisions
python manage.py collectstatic --noinput
python manage.py createsuperuser
python manage.py enrol YOUR_STAFF_USERNAME
gunicorn --check-config -c gunicorn.conf.py config.production:application
gunicorn -c gunicorn.conf.py config.production:application
```

4. Enrolment displays a QR code in a private terminal and requires a current authenticator token. Disable terminal recording and clear scrollback. Verify each user’s identity before enrolment. Use distinct accounts, a second controlled recovery administrator and a tested recovery procedure. For a lost device, revoke that device and active sessions, reset access and supervise fresh enrolment. Rotate secrets on suspected exposure.
5. Sign in at /admin/. The public site returns 503 until release criteria are met. Review media, translations and content against [the checklist](RELEASE.md). Configure the real office, approved policies, appointment rules and addresses. Test the provider environment with synthetic records and authorised test recipients. Review `python manage.py readiness` before removing the edge restriction. Treat approval fields as release controls.
6. Verify the chosen origin, HTTPS redirects, canonical pages, language links, staff sign-in, downloads, booking conflict handling, mail, error routes and secret isolation. Check the generated sitemap and robots controls. Keep indexing off until approval. Once authorised, enable indexing, verify a Google Search Console domain property via the approved DNS change, submit /sitemap.xml and inspect representative service and article URLs. The in-house reporting system needs no third-party tracking script.

## Scheduled operations

Run these commands as the service user with the same environment, using a scheduler with single execution per job.

| Frequency | Job |
|---|---|
| Every minute | `python manage.py dispatch` delivers up to 100 queued notices. Check failures and alert on a growing backlog. |
| Every five minutes | `python manage.py maintenance` expires abandoned unpaid holds without a checkout after 30 minutes and clears old throttle counters. |
| Nightly after retention approval | `python manage.py maintenance --purge` permanently deletes eligible archived records and associated applicant files, expired sessions and delivered notices older than 30 days. |
| Weekly and before releases | Check dependency advisories, storage quotas, failed deliveries, expiring certificates, backups and admin access. Review and apply supported security updates. |

Default retention is 180 days for archived enquiries and eligible closed appointments, 90 days for archived applications, measured from creation. Payment-linked appointments are exempt. Exclude legal holds from archiving. Agree on a process for financial records, audit trails, stale public media, unarchived records, login history, backups and failed notices. These require separate retention decisions. A successful SMTP acceptance does not guarantee delivery. Configure SPF, DKIM, DMARC and bounce monitoring. Preview mail is written locally, and automated tests use a memory backend.

## Checkout and notifications

Stripe Checkout is the proposed provider. Confirm account eligibility, Indian settlement requirements and client approval before use. Configure an isolated test environment with a test secret and webhook secret. Subscribe the HTTPS endpoint /payments/hook/ to checkout.session.completed, checkout.session.expired and charge.refunded. Use distinct endpoint secrets per environment. Enable payments only after setting a whole-rupee consultation fee and approved cancellation and refund wording. Production checkout requires the live activation flag and live credentials. If a fee is configured but payment is unavailable, visitors can send an enquiry.

Verify real sandbox redirects, retry delivery, paid and expired sessions, delayed event order, duplicate events and full and partial refunds. Reconcile unacknowledged and stale sessions with the provider before changing appointment state. The checkout success redirect never confirms payment. Refund decisions are manual in the provider dashboard. No card data enters the application. Calls or video links must be arranged using the practice’s approved channel. WhatsApp opens a generic prefilled enquiry when a verified number is configured. It never sends automatically.

## Operations, backup and rollback

Monitor HTTP error rates, latency, job completion, permanent mail failures, pending transactions, storage and database connections. Production logs omit normal Django request details. The application emits status and route identifiers for server errors. Configure restricted monitoring with request data scrubbing and alert routing. Review permissions, backups and MFA enrolments periodically. Scan PDFs in quarantine using the organisation’s approved malware scanning service before live hiring. The included PDF structure checks alone cannot establish that a document is harmless.

Enable PostgreSQL point-in-time recovery if supported. Take encrypted daily logical dumps and matching volume snapshots, retain them under a client-approved rotation and test restore in isolation. With database authentication supplied by a protected client configuration, a representative backup and restore drill is

```sh
pg_dump --format=custom --file=practice.dump
createdb restore_drill
pg_restore --exit-on-error --no-owner --dbname=restore_drill practice.dump
```

Restore matching public and private assets, verify checksums, migrations, counts, MFA, file access and booking constraints with outbound delivery disabled. Keep the signing key and required encryption keys in a separately controlled recovery store. Record the tested recovery time and acceptable data loss with the provider.

For an incident, restrict intake at the edge, drain workers and pause dispatch and purge jobs. Preserve new transactions and evidence. Roll back the application and matching static bundle to the prior signed release when the schema is compatible. Otherwise restore the database and volume snapshots to a new isolated target, reconcile post-snapshot bookings and provider events, and switch traffic only after verification. Never blindly reverse destructive migrations. Re-enable jobs and observe queue recovery.
