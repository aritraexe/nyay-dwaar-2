# Practice desk guide

Use **/admin/**. Change the preview password after first access. Production requires a password and authenticator code. Invitations and resets expire after one hour. MFA enrolment requires a supervised private terminal session, described in the operations guide.

## Before publishing

1. Open **Website settings** from the release checklist. Confirm the organisation, registration, contact channels, official addresses, business hours, service areas and domain. The recipient for staff email is private. Enter WhatsApp as digits including country code. Use one HTTPS social URL per line. Blank values stay hidden.
2. Upload licensed images to **Assets**. Supply a useful description, collection and rights record. Accepted formats are JPEG, PNG and WebP up to 5 MB and 16 megapixels. The application creates a new WebP file up to 2,200 pixels. Replacing the file preserves its database reference. Referenced assets cannot be deleted. Confidential documents never belong here.
3. In **Pages & publications**, filter by kind or search by title. Review English copy, links, images and SEO fields. Save as Draft to work privately. Select Preview in the list to inspect a saved record. A Preview status also appears on the development website. It is always excluded from production.
4. Only a reviewer with approval permission can publish. Verify claims, legal accuracy and permission to display each item before ticking Reviewed and selecting Published. A future publication time delays visibility. Changes to previously approved content require explicit reconfirmation or withdrawal. For corrections, return to Draft, edit and review again. Archive removes content from discovery. Keep required core pages available or the release gate will close.
5. **Translations** tracks language, text, search metadata and state. Incomplete permits partial work. Pending requires all substantive fields. Approval requires a qualified reviewer. Editing source text resets its translations to Incomplete. Production displays English with a notice until approval. Decide whether to disable an entire language pending review.
6. Use **History** to compare change dates and restore a saved version. Review any restored approvals, translation states and linked assets before release. Restore on staging first when a version changes public claims. The staff activity log records the user and affected object.

## Authoring

The title, summary and body are separate fields. Enter a heading with two hash signs followed by a space. Enter each paragraph on a separate line. A question beginning with a question mark consumes the next line as its answer. For example,

```text
## Before a meeting
List the dates on the papers you received.
- Keep the delivery receipt.
? Should I send the originals?
Wait for instructions about secure document sharing.
```

HTML is escaped. Use Links to connect records. The home page uses its title for the first line and body for the italic continuation. Use a short phrase in each. The home summary is the supporting sentence. Six featured services and up to three articles are shown. The home section list accepts services, approach and articles in the desired order. Header and footer use comma-separated page slugs. Keep the header compact. Theme and palette choices are constrained, and visitors can change theme in the footer.

| Kind | What to enter |
|---|---|
| Category | Title and short description. For the homepage icon use a supported symbol in Tags, for example scale, house, users-round, shield-check, scroll-text or landmark. |
| Service | Choose a category, provide situation-specific preparation and FAQs, and select related records. Lower position values come first. |
| Advocate | Use for all team roles. Specify role, verified qualifications, enrolment, experience, languages, biography and approved photograph. Link practice services to limit booking eligibility. Only assign slots to authorised professionals. |
| Article | Use Role for Guide, Update or Article, comma-separated Tags for topics, Category for the practice area and Author for a verified profile. Published date and revision date appear on the page. |
| Job | Enter role type, location, responsibilities, requirements, closing date and whether a cover letter is required. The closing date is inclusive in India. Closed jobs reject applications. Archive when appropriate. |
| Page | Core slugs are reserved. Use a unique new slug for additional information pages. Add approved pages to the desired navigation list. |

Search metadata falls back to the title and summary. Keep canonical overrides absolute and on an approved domain. Set Noindex for pages that must stay out of search engines. For changed slugs add the previous path including both slashes in Redirects. A current page takes precedence over a redirect.

## Daily work

**Enquiries.** Use a reference, email, name, service, stage or date to locate a submission. Assign a permitted staff member, set a follow-up date and record private notes. Add dated updates to document progress. New is the initial stage. Configure subsequent stages under Stages. Archive completed work only after checking retention and legal holds. Export selected contacts only when authorised. Treat CSV files as confidential.

**Appointments.** Create slots in IST using the calendar. Choose a provider or leave it blank for general intake. Supply duration and mode. Overlapping times for the same provider are rejected. Configure advance notice, booking horizon, change window and fee under Website settings. Use New appointment for staff bookings. To move a booking, change its slot. Use Cancelled to release a slot. Staff should arrange an approved meeting channel separately for online appointments.

**Clients.** A request acknowledgement provides a reference. A booking page shows its status and change options. The private management link sent by email grants access to that appointment. Do not forward it. In preview, keep the browser session open. Email goes to a local test backend only when the dispatcher runs.

**Payments.** Awaiting payment reserves a time. Only a verified payment confirms a paid booking. Review refund_review items against the approved policy and transact refunds in the provider dashboard. A signed refund event updates the payment history. Check payment references before closing the item. Amounts in Payments are in paise, while Website settings and Appointments show rupees.

**Applications.** Filter by job, date and stage. Open the record to download the résumé or letter. Use a managed PDF viewer after scanning the download. Restrict access to hiring staff. Record interview time in IST and use Notes for internal observations. Changing interview time queues a notice. Archive or delete according to policy.

**Reports and notices.** Choose an inclusive date range up to three years. Counts are based on creation dates and current statuses. Page requests include repeat visits and bots. They are not counts of unique users. Review delivery attempts under Notices. Escalate unsent items with five attempts to the operator.

## Access

A super administrator manages accounts, invites, MFA devices, groups and audit access. Administrator covers site and practice operations, publication, billing visibility and exports. Content Editor manages draft content and media. Enquiry Manager handles intake, slots and appointments. Advocate sees assigned enquiries. Recruitment Manager handles candidate records and downloads. Assign one minimum role where possible. Deactivate departing accounts under Users immediately and review open assignments.
