# Nyay Dwaar verification report

**Decision — Ready for private evaluation. Public release remains gated.** The checks below used synthetic records and local services. No genuine client submission, outgoing external message, live charge, public deployment or DNS change was made.

## Automated results

| Check | Result | Coverage |
|---|---|---|
| Django tests on PostgreSQL 16.2 | 25 passed in 25.646 s | Includes two simultaneous booking attempts on a single slot. Only one succeeded. |
| Django tests on SQLite | 24 passed, one skipped in 14.273 s | The database-specific row lock race runs on PostgreSQL. The duplicate constraint and ordinary booking workflow ran on both. |
| Catalogue and navigation | Passed | 60 seeded entries in each of three locales, 180 rendered routes. All 35 English service pages have distinct content. The crawl checked record identity, H1 count, duplicate IDs, canonical and language links, and internal destinations. |
| Playwright on Chromium 156.0.8078.79 and Firefox 162.0.1 | Both passed | Mobile navigation, service search, FAQ, contextual enquiry, receipt, booking, move, cancellation, staff sign-in, page edit and verification, language change and dark mode. No runtime or HTTP errors on the exercised paths. |
| axe-core 4.14.1 | Zero violations in the final Chromium run | WCAG 2 A and AA, 2.1 A and AA and 2.2 AA rule tags. 18 sampled states, including two home widths, Hindi and Punjabi home, forms, directory, guide index, service, FAQ, careers, team, login, dashboard, editor, content list, reports and calendar. |
| Production configuration smoke test | Passed locally | HTTPS redirect, unauthorised public 503, password-only rejection, valid TOTP login, secure session cookie, approved home 200, unapproved service 404. Fixtures rolled back. |
| Checkout integration test | Passed with simulated provider | Mock creation of a hosted session. Real SDK verification of synthetic signed events, invalid signature and amount rejection, stable retry key, duplicate suppression, booking confirmation, cancellation review and refund event. No live or remote sandbox transaction. |
| Recruitment and media | Passed | Closed vacancies, invalid PDF rejection, valid synthetic résumé, private file permissions, authorised staff download, image conversion and production visibility. |
| Administration and privacy | Passed | Role restrictions, assignment, history, manual booking, publication and withdrawal, version records, escaped markup, reset and invitation, CSRF, rate limiting, hidden drafts, retention and notification delivery to in-memory mail. |
| Build checks | Passed | Django system checks, migration drift check, Ruff checks on application code, Gunicorn configuration, production static collection and manifest verification. |
| Backup drill | Passed locally | Logical dump restored to a separate PostgreSQL database. Verified 16 pages, 6 categories, 35 services and 3 articles. Production storage snapshots and a complete disaster drill remain untested. |

The suite verifies expected failure cases. The 503 emitted during the database test is an intentional unpublished-site assertion. Test commands are in the [project guide](../README.md).

## Visual checks and performance

Reviewed the public interface at representative desktop, tablet and narrow-phone sizes and inspected the staff dashboard on desktop and mobile. Additional captures included staff content editing and scheduling, translated navigation, service listings, details and booking. Automated home widths were 320, 375, 390, 768, 1024, 1280, 1366 and 1920 pixels. Other sampled public routes used 320 and 1280, and staff workspaces used 390 and 1366. No horizontal document overflow was found in the final checks.

Lighthouse 13.9.1 ran against the local English preview homepage in headless Chromium, once per final preset. These results describe a controlled lab run. They do not establish production Core Web Vitals or certify WCAG conformance.

| Metric | Mobile | Desktop |
|---|---:|---:|
| Performance | 98 | 100 |
| Accessibility | 100 | 100 |
| Best practices | 100 | 100 |
| SEO | 69 | 69 |
| First contentful paint | 0.84 s | 0.22 s |
| Largest contentful paint | 2.06 s | 0.68 s |
| Total blocking time | 129 ms | 1 ms |
| Cumulative layout shift | 0.00026 | 0 |
| Transfer size | 296 KiB | 578 KiB |

The initial mobile run fetched a 693 KiB page and recorded 4.0 s LCP. Explicit mobile and tablet image sources and adjusted WebP compression improved it. The SEO audit flags the intentional preview noindex policy. Rerun on the approved site with normal crawl settings. One final local search interaction sample measured 80 ms at 1366 px and 24 ms at 390 px. These are individual events. Field INP remains unknown. [Raw metric summary](lighthouse-summary.json).

## Issues corrected during QA

- Locale routing previously interpreted Hindi and Punjabi home paths as English page slugs.
- A restrictive referrer setting interfered with a real browser’s CSRF-protected login.
- PostgreSQL rejected a cleanup lock on a nullable join. The job now locks only appointment rows.
- The booking and enquiry forms shared HTML IDs. Booking fields now use a distinct ID pattern.
- Navigation controls needed larger targets and an accessible name containing the displayed language code. Staff date inputs, filters and breadcrumb links also needed accessibility improvements.
- Desktop shortcut wrapping, phone illustration spacing and oversized image downloads were corrected.

## Outstanding review and limits

1. The deployment check reports Django security.W005 and security.W021. The host uses HSTS, while inclusion of subdomains and preload await confirmation of permanent HTTPS coverage for the final domain.
2. The Python dependency audit reported Pillow 13.0.0 advisory CVE-2026-137940, also listed as GHSA-rr9w-vmjp-9cg9. No fixed version was listed by the registry during the scan. The issue concerns ImageMath integer operations. This code does not use ImageMath and limits image decoding to JPEG, PNG and WebP. Recheck and update before release. The audit is not a penetration test.
3. Production hosting, domain, mail delivery, approved payment account, actual provider callbacks, refund reconciliation, WhatsApp number, meeting arrangements and external credentials remain unverified. Checkout and refunds require client approval. Refund initiation stays with the payment provider.
4. The team and jobs states are intentionally empty. Profiles, qualifications, actual vacancies and fees must come from the client. Professional legal, regulatory, privacy and language approvals are outstanding. Hindi and Punjabi navigation and draft labels exist. Many substantive texts fall back to English, and some operational copy and validation messages are in English.
5. Upload checks are structural. Add managed malware scanning and secure viewer procedures before accepting live candidate files. Complete independent application security review, real-device and screen-reader checks, Safari/WebKit testing, load tests, provider staging and a storage restore drill. The browser suite samples important paths and does not exercise every option in every staff widget.
