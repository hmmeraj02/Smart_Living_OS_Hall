# Installation and Configuration

## 1. Install

Place `dsl_creative_website` in an Odoo 18 addons directory and install the addon from Apps.

Example command for a staging database:

```bash
./odoo-bin -d <database> -i dsl_creative_website --stop-after-init
```

For an update after code changes:

```bash
./odoo-bin -d <database> -u dsl_creative_website --stop-after-init
```

## 2. Configure public hall details

Open Odoo Settings and locate **Creative International Hall**. Configure only verified institutional data:

- Public hall phone
- Public hall email
- Hall address
- Emergency phone
- WhatsApp number

If a value is empty, the website avoids inventing it.

## 3. Configure users

Assign internal staff to one of:

- **Hall Officer** - operational create/read/update access, no delete
- **Hall Manager** - full operational access

Portal users use Odoo's normal Portal group and access resident actions through `/my`.

## 4. Configure languages

Install/publish English and Bangla from the Odoo language/website settings. The addon includes a baseline `bn.po`; institution-approved content translations should be reviewed before publication.

## 5. Verify login routing

1. Open `/web/login` as a logged-out user.
2. Sign in as an internal Odoo user; verify the destination is `/web`.
3. Sign out, then sign in as a portal user; verify the destination is `/my`.
4. Open a protected resident URL while logged out; after authentication, verify the explicit protected destination is preserved.

## 6. Production checks

Before go-live, verify SSL/reverse proxy, email delivery, attachment policy, user roles, backup/restore, accessibility, English/Bangla content, emergency contacts, privacy/legal pages and any payment or access-control integration actually enabled in the database.
