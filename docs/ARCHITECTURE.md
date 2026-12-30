# Architecture and design system

## Application

Django 5.2 LTS renders semantic HTML and handles POST actions. A single release provides public pages, an independently authenticated staff console and background management commands. The synchronous boundary keeps validation, sessions and database transactions together. PostgreSQL handles production writes and concurrency. SQLite is used for local evaluation. Gunicorn serves WSGI, and WhiteNoise serves hashed compressed static files. No JavaScript bundle build, external font service or mandatory analytics provider is required.

| Area | Location | Responsibility |
|---|---|---|
| Runtime | config/settings.py, config/urls.py | Environment validation, HTTPS, hosts, session policy and routes |
| Persistence | desk/models.py, desk/migrations | Relationships, validation, review and publication queries, partial uniqueness, private storage |
| Public actions | desk/views.py, desk/forms.py, desk/workflows.py | Localised discovery, application validation, secure intake, appointment ownership and transactions |
| Payment boundary | desk/payments.py | Hosted Stripe Checkout creation and signed webhook processing |
| Back office | desk/console.py, desk/admin.py, desk/reports.py | MFA, roles, dashboard, content revisions, calendar, downloads and reports |
| Delivery | desk/management/commands | Initial catalogue, MFA enrolment, outgoing email, retention and preflight |
| Interface | templates, assets, desk/i18n.py, desk/templatetags | HTML, structured plain text, localised labels, icon sprite, CSS and small enhancements |
| Verification | desk/tests.py, qa/ | Database tests, route crawl, browser workflows and accessibility checks |

Settings is a single site record. Entry models pages, services, areas, articles, profiles and vacancies using explicit kinds, optional category and author references and directed related links. Translation has one row per entry and locale. Revision history is separate from the operational records. The initial import reads desk/data/*.psv and the guides in seed.py. Subsequent editing happens in the database. Seeding fills missing keys and can restore default relationships when links are empty. Use it on fresh installs or intentionally maintained previews.

Publication requires an eligible status, approval and a publication date in the past. Preview content is visible only outside production. Approved translations control production localisation, indexing and alternates. Unified search is restricted to the eligible content queryset. Private data never joins the search index. No geographic office data appears in structured data until explicitly configured and approved.

## Data and actions

- Enquiry references are random, unique and independent of row IDs. Stage, assignee, follow-up and timestamped updates are staff-only. Reporting exports omit case descriptions.
- Slot records have an aware start, duration, mode and optional provider. Public booking locks the selected row and rechecks availability. A partial unique constraint permits one active appointment per slot. Cancellation releases it. An opaque UUID exchanged for a server-side session grants management access. The email link uses a fragment to avoid putting the key in a server URL.
- Application requires a live vacancy and a private PDF résumé. Object names are random. Staff downloads pass through permission checks and are logged. Files are removed after committed deletion. Image uploads are re-encoded to a different storage tree.
- Payment is one-to-one with Appointment. The server supplies the fee and stable checkout key. PaymentEvent records unique provider event IDs. Amount, currency, reference, signature and environment are checked. Late payments on cancelled or expired bookings enter refund review.
- Notice rows are created with the business transaction. The dispatcher selects outstanding rows under lock, reads current contact details at delivery and retries up to five times. Delivery is at least once. A transport failure after acceptance can produce a duplicate email.
- Metric stores one daily counter per entry. The app never exports URLs, queries, contact fields or legal details to an analytics provider. Theme preference alone is stored in local storage.

## Visual language

The provisional mark draws a gateway around balanced scales. An etched court illustration anchors the opening spread. Forest ink (#103E35), warm paper (#FBF5E9) and sandstone (#A2492B) carry into reading pages and the practice desk. Newsreader sets editorial headings, with DM Sans for interface and body text. Devanagari and Gurmukhi use local Noto Sans faces. Use the CSS variables in assets/site.css for theme changes.

The main content width is capped at 1,480 px. Desktop uses continuous horizontal dividers, a four-part shortcut strip and a reading column with contextual actions. Tablet navigation collapses and shortcuts reflow into two columns. At 680 px the illustration moves below the copy. On narrow screens forms stack and controls retain usable touch targets. A short pointer response affects the court image only on fine pointers. Page transitions are optional browser enhancements. Reduced-motion preferences disable them. Native links, details and server forms carry the content. The menu, theme switch and email fragment exchange use JavaScript.

Search, empty states, validation, confirmation, closed opportunities and errors use explicit text. Forms show required markers, native constraints and server errors. There is no synthetic loading screen. The admin uses compact tables, filters and a responsive schedule. Assets and styles are served locally.

## Asset register

| Asset | Origin and use |
|---|---|
| assets/mark.svg | Original provisional vector identity drawn for this project. Replace through Website settings after brand approval. |
| assets/court*.webp | Original AI-generated illustration of the Supreme Court of India, encoded at 900, 1,280 and 1,774 pixels. Illustrative, with no institutional endorsement. Review before commercial use. |
| assets/icons.svg | Selected Lucide icons, supplied with the upstream license in assets/LUCIDE-LICENSE.txt. Retain the notice. |
| assets/fonts | Fontsource-distributed Newsreader, DM Sans, Noto Sans Devanagari and Noto Sans Gurmukhi. Local WOFF2 files and individual SIL Open Font License notices are bundled. |
| Legal and policy drafts | Original general information for review. No copied organisation identities, lawyer biographies, outcomes, addresses, testimonials or reference-site artwork. |

Replacement imagery needs a rights record and accessible description. Obtain permission for all identifiable people and check the permitted context. A generated image of a person must never stand in for a real member of the practice.
