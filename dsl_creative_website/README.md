# dsl_creative_website

Odoo 18 website and portal addon for **Creative International Student Hall**.

The module implements the public student-hall website, authenticated hall-allocation application, enquiry forms, public notices, resident service/complaint tools, backend hall work queues, and Creative International branding.

## Key behavior

- Replaces the Odoo Website `/` route with the Creative International homepage.
- Uses the provided Creative International logo without changing the artwork.
- Sign-in URL is `/web/login`.
- Successful sign-in without an explicit requested destination routes:
  - **Internal Odoo user** -> `/web`
  - **Portal/external user** -> `/my`
- An already authenticated user who opens `/web/login` is routed using the same rule.
- Explicit protected-route redirects are preserved so a portal user can sign in and continue to a requested portal page.
- Public page structure is focused only on student-hall/residence services.
- Hall application is authenticated at `/my/hall/allocation/new`; there is no separate public application form.
- Logged-in public-site navigation uses a user icon menu with **My Account** (`/web`) and **Log Out**.
- `/web/login` is restyled with Creative International branding while preserving Odoo authentication behavior.

## Odoo dependencies

- `website`
- `portal`
- `mail`

No third-party Python package is required by this addon.

## Installation

1. Copy the `dsl_creative_website` directory into an Odoo 18 addons path.
2. Restart Odoo.
3. Update the Apps list.
4. Install **Creative International Student Hall Website**.
5. Open **Settings -> Creative International Hall** and configure public phone, email, address, emergency phone and WhatsApp details.
6. Assign internal staff to **Creative International Hall / Hall Officer** or **Hall Manager** as appropriate.
7. Enable/install Bangla as a website language if bilingual publishing is required.

## Public URLs

See `docs/ROUTES.md` for the complete route inventory.

## Backend records

The addon creates governed Odoo records for:

- Hall Applications
- Website Enquiries
- Hall Notices
- Service Requests
- Complaints / Grievances

Portal users do not receive direct model ACLs. Portal controllers use the authenticated partner and explicit record-domain filtering for resident-owned data.

## Contact/content safety

The module intentionally does not hardcode Creative International fees, room availability, official address, emergency number, or legal text. These must be configured/published from approved institutional information.

## Development validation

Included smoke tests cover the public route registry. A production deployment should additionally execute Odoo installation/update tests, role/record-rule UAT, English/Bangla testing, accessibility checks, backup/restore rehearsal, payment/integration tests where connected, and security review.
