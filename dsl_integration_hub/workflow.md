# Integration Hub — `dsl_integration_hub`

Central registry, on/off switch, credential store and call log for every
external API integration in the Hall ERP system (EduERP, Hall ERP reverse
sync, Bank API, Student Portal, 1Card payments, and any future one).

This document explains how the module works, how the 7 integrations
currently plug into it, and — most importantly — **how to wire in a new
integration** without touching this module's code.

See [`INTEGRATIONS.md`](INTEGRATIONS.md) for the concrete request/response
contract of each of the 7 adapters, and [`CHECKLIST.md`](CHECKLIST.md) for
their live-tested pass/fail status.

---

## 1. Why this module exists

Before this module, every integration addon (`dsl_bank_api`,
`daffodil_edu_erp_api`, ...) hand-rolled its own `requests.get/post` calls,
stored its base URL and credentials in scattered `ir.config_parameter` keys
or hardcoded strings, had no on/off switch other than uninstalling the
whole addon, and logged nothing beyond `_logger.info()` lines buried in the
server log.

`dsl_integration_hub` centralizes exactly those four concerns:

| Concern | Before | Now |
|---|---|---|
| Config (URL, timeout, retries) | Hardcoded or scattered `ir.config_parameter` keys | One `dsl.api.connector` record per integration |
| Credentials | Hardcoded in `.py` files or plaintext XML | Stored on the connector, fields restricted to `base.group_system` |
| On/off switch | Uninstall the module | Toggle `active` on the connector — takes effect on the *next* call, no restart |
| Observability | `_logger.info()` in the container log | Every call (success or failure) logged to `dsl.api.log`, visible in the Dashboard |

It does **not** replace the adapter modules. Each integration's business
logic (what to send, when to send it, how to react) still lives in its own
module. The hub only owns the "how do I reach the outside world, and is
that allowed right now" part.

**Installing the hub installs every adapter with it.** `dsl_integration_hub`
is the single entry point: `odoo -i dsl_integration_hub` (or clicking Install
in Apps) installs the hub and, via a `post_init_hook`
(`dsl_integration_hub/hooks.py`), immediately installs all 6 registered
adapter modules too (`daffodil_student_accounts` is deliberately excluded —
see §10). This can't be expressed as a plain manifest `depends` entry: each
adapter's own connector-registration data file needs the hub's
`dsl.api.connector` model to already exist, so the hub must finish installing
*before* any adapter does — and a `depends` edge from hub → adapters would
force the opposite order (dependencies always install first) while a
`depends` edge in *both* directions is a cycle Odoo refuses outright. The
`depends` direction stays adapter → hub (unchanged, correct); the
`post_init_hook` is what makes installing the hub pull everything else in.

---

## 2. Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│  dsl_integration_hub                                            │
│                                                                   │
│   dsl.api.connector  ──────────────►  dsl.api.log               │
│   (config + credentials +             (every call, success       │
│    active flag + health)               or failure, logged)       │
│                                                                   │
│   .request(method, path, ...)  →  shared HTTP client              │
│   .get_connector(code)         →  self-registration lookup        │
│   .get_config()                →  merged config dict              │
└─────────────────────────────────────────────────────────────────┘
        ▲                ▲                ▲                ▲
        │ depends on     │ depends on     │ depends on     │ depends on
   daffodil_edu_    daffodil_hall_    dsl_bank_api    payment_onecard
   erp_api          erp_api                            daffodil_student_
   daffodil_student_                                    portal_api
   id_edu_erp_api
```

Each adapter module:
1. **Depends** on `dsl_integration_hub` in its `__manifest__.py`.
2. **Ships one XML data file** that creates its own `dsl.api.connector`
   record(s) — this is the "self-registration." The hub never needs a code
   change to learn about a new integration.
3. **Calls** `self.env['dsl.api.connector'].sudo().get_connector('my_code')`
   and either uses `connector.request(...)` (outbound calls) or reads
   `connector.active` / credential fields directly (inbound routes).

---

## 3. The `dsl.api.connector` model

| Field | Purpose |
|---|---|
| `code` | Unique technical key adapters use to look themselves up, e.g. `eduerp_payment_sync`. |
| `name` | Human-readable name shown in the UI. |
| `module_name` | Which addon owns this connector (informational). |
| `active` | **The on/off switch.** `request()` raises if this is `False`. Inbound controllers check it manually and return a 503. |
| `base_url` | Base URL for outbound calls. Not used by inbound-only connectors. |
| `auth_type` | `none` / `api_key` (header) / `basic` / `custom_header`. Determines which credential fields apply. |
| `api_key_header`, `api_key` | Used when `auth_type = api_key`. |
| `username`, `password` | Used when `auth_type = basic` — also reused generically by inbound connectors (e.g. `dsl_bank_api`) as a userId/password pair even though the actual check isn't HTTP Basic Auth. |
| `extra_headers_json` | Used when `auth_type = custom_header`, e.g. `{"clientId": "...", "clientSecret": "..."}`. |
| `timeout`, `retry_count` | Applied automatically by `request()`. |
| `config_json` | Free-form JSON bag for anything adapter-specific the hub doesn't need to know about in advance (e.g. `{"created_by": "710002592"}`, `{"access_key": "..."}`). This is what makes the hub schema-agnostic — a brand new integration can stash whatever it needs here without a hub migration. |
| `health_status` (computed) | `healthy` / `warning` / `error` / `disabled` / `no_data`, based on the success rate of the last 20 logged calls. |
| `last_call_at`, `calls_today`, `success_rate` (computed) | Drive the Dashboard and the list view badges. |

**Credential fields (`api_key`, `username`, `password`, `extra_headers_json`)
carry `groups="base.group_system"`** — only an Odoo Administrator can see or
edit them, even in the form view's raw HTML.

---

## 4. The shared HTTP client — `connector.request(...)`

```python
connector = self.env['dsl.api.connector'].sudo().get_connector('eduerp_payment_sync')
response = connector.request('POST', '/hall/v1/payment-collection', json_body=payload)
response.raise_for_status()
```

What it does automatically, so adapters don't have to:
- Builds the full URL from the connector's `base_url` + the path you pass.
- Applies auth headers / basic auth based on `auth_type`.
- Applies `timeout` and retries up to `retry_count` times on any exception.
- **Raises `UserError`** immediately if the connector is disabled — no
  network call is even attempted.
- **Logs every attempt** (success, failure, or exception) to `dsl.api.log`
  with method, endpoint, status code, duration, and a truncated
  request/response body (5000 chars max, to keep the log table sane).

For **inbound** routes (the bank or the student portal calling *us*), there
is no outbound request to wrap, so those controllers instead:
- Look up the connector directly and check `.active` as a gate.
- Read `.username`/`.password`/`.api_key` for their own auth check.
- Call `connector._log_call(...)` manually to still get the observability
  benefit.

---

## 5. How to wire in a NEW integration (the 3-step convention)

This is the part that matters for the future — you should **never need to
edit this module** to add integration #8.

**Step 1 — depend on the hub**
```python
# my_new_module/__manifest__.py
'depends': ['base', 'dsl_integration_hub', ...],
'data': ['data/dsl_api_connector_data.xml', ...],
```

**Step 2 — self-register a connector**
```xml
<!-- my_new_module/data/dsl_api_connector_data.xml -->
<odoo>
    <data noupdate="1">
        <record id="connector_my_new_thing" model="dsl.api.connector">
            <field name="code">my_new_thing</field>
            <field name="name">My New Thing</field>
            <field name="module_name">my_new_module</field>
            <field name="base_url">https://example.com/api</field>
            <field name="auth_type">api_key</field>
            <field name="api_key">CHANGE_ME</field>
            <field name="timeout">20</field>
        </record>
    </data>
</odoo>
```
`noupdate="1"` matters — it means an admin's later edits (real credentials,
a changed URL) survive future module upgrades instead of being silently
overwritten.

**Step 3 — use it**
```python
connector = self.env['dsl.api.connector'].sudo().get_connector('my_new_thing')
response = connector.request('GET', '/status')
```

That's the whole contract. The connector immediately shows up in the
Dashboard and the Integrations list, with a working toggle and logging,
with zero changes to `dsl_integration_hub` itself.

---

## 6. The 7 integrations currently wired in

| Connector code | Module | Direction | What it does |
|---|---|---|---|
| `eduerp_payment_sync` | `daffodil_edu_erp_api` | Outbound | 5-minute cron pushes posted hall-fee payments to EduERP (`apps.diu.edu.bd:8043`). |
| `eduerp_student_profile` | `daffodil_edu_erp_api` | Outbound | Pushes a student's profile to EduERP (`apps.diu.edu.bd:8021`) if not already registered there. Also used by `daffodil_student_id_edu_erp_api`'s "Sync from EduERP" button, which checks registration status first and delegates the actual push to this same connector. |
| `eduerp_hall_ledger_details` | `daffodil_edu_erp_api` | Outbound | Pulls detailed hall ledger lines from `billapi.daffodilvarsity.edu.bd` for the "Hall Payment Information" wizard. |
| `hall_erp_push` | `daffodil_hall_erp_api` | Outbound | Reverse sync: pushes a student's profile to `hall.diu.edu.bd` whenever their Student ID is set. |
| `bank_api` | `dsl_bank_api` | **Inbound** | Celfin / Islami Bank calls *us* at `/v1/getFeeInfo` and `/v1/payment` (IPN). `username`/`password` hold the credentials the bank must present (validated via a SHA512 hash check in the controller). |
| `onecard_payment` | `payment_onecard` | Outbound (from a webhook) | The actual gateway URL/token live on the `payment.provider` record (the standard Odoo pattern for payment providers) — this connector exists purely so the validation call can be toggled off and logged from the same place as everything else. |
| `student_portal_api` | `daffodil_student_portal_api` | **Inbound** | Daffodil's central Student Portal calls *us* at `/student/portal/hall/seat` and `/student/portal/hall/dues`. `api_key` is the key the portal must send as `?api_key=`. |

---

## 7. The Dashboard

**Integration Hub → Dashboard** (first menu item) gives an at-a-glance view:

- **KPI row**: total integrations, how many are active, how many need
  attention (health = warning/error), and total calls made today across
  everything.
- **Integrations table**: every connector with a colored health dot
  (green/amber/red/grey), last call time, calls today, success rate over
  its last 20 calls, and a toggle switch that flips `active` in place —
  no need to open the record.
- **Recent failures panel**: the last 8 failed calls system-wide, with the
  connector name, endpoint and error, so a bank IPN failure or a broken
  EduERP push shows up immediately instead of requiring a log grep.

Health status logic (`_compute_health` on `dsl.api.connector`):
- `disabled` — connector's `active` is off.
- `no_data` — active, but no calls logged yet.
- `healthy` — ≥ 90% success over the last 20 calls.
- `warning` — 50–89% success.
- `error` — < 50% success.

---

## 8. Access rights

**Everything in this module is restricted to `base.group_system`**
(Odoo's "Administration: Settings" access level, set on a user's Access
Rights form) — connectors, logs, the menu, and the Dashboard. There is no
line in `security/ir.model.access.csv` for regular internal users, so a
non-admin gets a hard permission error, not just a hidden menu.

This is intentionally separate from whatever access a user has to the
business data the adapters touch (students, invoices, hall allocations).
A Hall Officer can still process payments; they just can't see or change
*how* those payments get synced to EduERP, or view the raw API credentials.

If you later want a narrower group (e.g. someone who can toggle
integrations on/off but not see the raw credential values), that needs a
new dedicated security group — it is not built in today.

---

## 9. Troubleshooting

- **"Integration Hub: no connector registered with code 'x'"** — the owning
  adapter module's `data/dsl_api_connector_data.xml` either wasn't shipped,
  wasn't listed in `__manifest__.py`'s `data`, or the module hasn't been
  upgraded since the file was added. Run
  `odoo -u <module> -d <db>` to load it.
- **"Integration 'X' is currently disabled."** — someone switched it off in
  the Dashboard or the Integrations list. Toggle `active` back on.
- **A push silently does nothing** — outbound adapters generally catch
  exceptions and write a note field (`is_sync_eduerp_note`,
  `is_sync_hallerp`, etc.) rather than raising, so cron jobs don't get
  stuck. Check the record's note field or the connector's Call Logs first.
- **Inbound call returns 503** — the connector is disabled. Returns 401 —
  the caller's credentials didn't match what's stored on the connector.
- **Credentials look wrong / need rotating** — Integration Hub → Integrations
  → open the connector → Authentication section. Only visible to
  `base.group_system` users.

---

## 10. Known gaps / deliberately out of scope

- The 5 originally-hardcoded adapters (everything except `dsl_bank_api`,
  which was already `ir.config_parameter`-based) have now been migrated to
  call the hub, but none of them retry with exponential backoff beyond the
  connector's flat `retry_count` — fine for the current call volumes, would
  need revisiting under heavier load.
- `payment_onecard` deliberately keeps its URL/token on the
  `payment.provider` record rather than the connector, since that's the
  correct multi-provider Odoo pattern; the connector there is
  logging/toggle-only.
- No secret rotation history, no per-connector audit trail beyond the call
  log — if that's needed later, it's a natural extension of `dsl.api.log`.
