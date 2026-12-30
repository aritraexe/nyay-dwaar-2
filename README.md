# Nyay Dwaar

A server-rendered Indian legal services directory and staff practice desk. The initial catalogue covers 35 services in six areas. The home page, articles, appointments, intake, recruitment and reporting use one persistent database.

**Release state** — Private preview. The only confirmed client fact is the name Nyay Dwaar. The initial articles, service text, artwork, policies, service categories and translation drafts are provisional. There are no invented advocates, client endorsements, offices, statistics or open jobs. No live notifications, business integrations or payments are enabled in the delivered preview.

## Start exploring

| Route | Use |
|---|---|
| `/`, `/hi/`, `/pa/` | English, Hindi and Punjabi interfaces |
| `/services/`, `/areas/documentation/` | Search the catalogue or browse by category |
| `/services/civil-law-services/` | See related services and open a preselected enquiry |
| `/consultation/`, `/online/` | Book an available time or request another arrangement |
| `/contact/`, `/faq/`, `/search/` | Ask a question, find answers or search public content |
| `/knowledge/` | Browse guides and filter by topic |
| `/advocates/`, `/careers/` | Publish real profiles and opportunities when supplied |
| `/admin/`, `/admin/calendar/`, `/admin/reports/` | Manage the practice with an authorised staff account |

Preview slots are test records. Never enter real personal data into the preview. Refresh dated test slots with `python manage.py seed --demo` only in a development environment. The Cloud preview has a private, randomly generated staff account outside this archive. New installations have no accounts.

## Project guide

- [Administration and editorial workflow](docs/ADMIN.md)
- [Architecture, design system and asset sources](docs/ARCHITECTURE.md)
- [Deployment, security and recovery](docs/OPERATIONS.md)
- [Release checklist and client inputs](docs/RELEASE.md)
- [QA evidence and known limitations](docs/QA.md)

## Reproduce the preview

Use Python 3.12 and a fresh virtual environment. Node is only needed for browser QA. Run from the directory containing manage.py. A dependency lock, database migrations and initial content are included. Do not use production secrets or a production database for this sequence.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py seed --demo
python manage.py createinitialrevisions
python manage.py createsuperuser
python manage.py collectstatic --noinput
python manage.py runserver 127.0.0.1:3000
```

Visit http://127.0.0.1:3000/. By default the app writes a random key, SQLite database and development mail under var/. The directory must be writable and excluded from web serving and source control. Rerun collectstatic and restart after changing static assets. To exercise staff MFA in preview, run `python manage.py enrol USERNAME` and use `MFA=1` when starting the service.

## Verify

```sh
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
npm ci --prefix qa
qa/node_modules/.bin/playwright install chromium firefox
python qa/browser.py
```

The browser runner creates a disposable database, staff account and local web server. The test runner uses the configured database engine. Use a dedicated PostgreSQL test cluster with permission to create a test database to exercise real row locks. Never grant this permission to a production application account. Browser tests prefer /usr/bin/chromium if installed. Specify a single browser with `python qa/browser.py chromium` or `python qa/browser.py firefox`.
