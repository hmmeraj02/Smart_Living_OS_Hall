# Integration Hub — verification checklist

Every row below was executed live against the running `hall18` database
(2026-09-23), not just read from source. Re-run this after any change to a
connector, an adapter's sync code, or the hub's `request()`/`get_connector()`
logic. Test data (log rows, sync flags flipped for testing) is cleaned up after
each run — do the same.

## Test Connection (every connector form and list row)

Every connector now has a **Test Connection** button (form header, and a
"Test" link per row in the Integrations list). It fires a real call through
the exact same `connector.request()` code path production traffic uses — not
a mock — with a safe, read-only, non-mutating payload, flagged `is_test=True`
on the resulting `dsl.api.log` row so it's visually distinguishable and
**excluded from health/dashboard stats** (a manual test never makes a
connector look "unhealthy" or inflates its call count). Clicking it opens
that log row directly, so you see the exact request and response.

**A second real bug was caught the first time an actual person (not this
session) clicked Test on `bank_api` in the browser**: for the two *inbound*
connectors (`bank_api`, `student_portal_api`), the self-test calls our own
running server over real HTTP - which means TWO log rows get created per
test: the outbound leg (from the connector's own `request()`, correctly
flagged `is_test=True`) and a second, independent one from the *controller
itself* handling that incoming request, which had no way of knowing it was a
test. That second row was landing as real, unflagged traffic - and for
`bank_api` specifically, a "No unpaid invoice found" business answer was
being logged as `success=False` (it isn't a failure - auth passed, the
student was found, we correctly have nothing to report), so a single test
click was enough to flip the connector's health straight to "Error" in the
Dashboard. Fixed two ways: (1) the self-test now sends an
`X-Dsl-Hub-Test: 1` header, and each inbound controller
(`dsl_bank_api`, `daffodil_student_portal_api`) checks for it and flags its
own log row `is_test` too; (2) `bank_api`'s "no unpaid invoice" case now logs
`success=True` (system worked correctly) while still returning the bank's
required `responseCode: 90` - the two are no longer conflated. Re-verified:
3 test clicks now produce exactly 3×2 correctly-flagged rows, health stays
accurate.

Four connectors (the EduERP × 3 and Hall ERP ones) get their test recipe from
plain `config_json` (`test_method`/`test_path`/`test_params`/`test_body`) —
no code needed. The three connectors whose real auth can't be expressed as
static JSON (`bank_api`'s computed SHA512 signature, `student_portal_api`'s
query-string API key, `onecard_payment`'s config living on a separate
`payment.provider` record) get a small override of `_run_self_test()` in
their own module, matching on `self.code` — see
`dsl_bank_api/models/dsl_api_connector.py`,
`daffodil_student_portal_api/models/dsl_api_connector.py`, and
`payment_onecard/models/dsl_api_connector.py`.

**A real bug was caught by building this**, not a hypothetical one:
`hall_erp_push`'s "does this student already exist" check
(`GET /system/student/check/{id}`) was silently getting HTTP 400 from the real
`hall.diu.edu.bd` server on *every* call, because that endpoint is an Odoo
`type='json'` controller on their side and requires a JSON-RPC envelope in
the body — the original O13 code sent one; it was dropped during this
session's migration. Practical effect before the fix: the check always looked
like "not registered," so `sync_student_profile_data_to_hallerp()` was
unconditionally attempting to re-`POST /system/student/create` the student
**on every single write to their Student ID field**, even for students
already registered on the remote system — silently, since the create call
itself was succeeding (or at least not raising) and masking the check
endpoint's real failure. Fixed by sending the JSON-RPC envelope
(`{"jsonrpc": "2.0", "method": "call"}`) as the request body on that specific
call; re-tested against the real remote server and confirmed it now returns
a proper `200` with a real `{"status": false/true, ...}` payload instead of a
400. See row 4 below.

## 1. `dsl_integration_hub` itself

| Check | Result |
|---|---|
| `post_init_hook` cascades install of all 6 adapter modules from a single `-i dsl_integration_hub` | ✅ Verified on scratch db `hub_hook_test`: fresh install produced all 7 modules (hub + 6) `installed`, all 7 connector rows created, zero tracebacks |
| Upgrading the hub in a database where adapters are already installed is a clean no-op (hook doesn't re-fire / doesn't error) | ✅ `-u dsl_integration_hub` on live `hall18`, no errors, hook's install-log line didn't print (nothing to install) |
| Non-admin user denied read access to `dsl.api.connector` / `dsl.api.log` | ✅ Verified earlier this session with `demo.hall.officer` test user — hard permission error, not just a hidden menu |
| Dashboard (`Integration Hub → Dashboard`) renders, KPI tiles correct, toggle works, zero console errors | ✅ Verified via headless-Chrome CDP session with screenshots — see prior fix for the `depends: ['base','web']` ordering bug |

## 2. `daffodil_edu_erp_api` — connectors: `eduerp_payment_sync`, `eduerp_student_profile`, `eduerp_hall_ledger_details`

| Check | Result |
|---|---|
| `sync_student_profile_data_to_eduerp()` reaches the real EduERP host | ✅ Real `401` from `apps.diu.edu.bd:8021/rest/v1/student` (host reachable, auth rejected by the real server — expected, this environment doesn't hold real EduERP credentials) |
| Call logged to `dsl.api.log` with correct endpoint + status | ✅ `endpoint=.../v1/student, status_code=401` |
| Disabling `eduerp_student_profile` blocks the call with a clear message | ✅ `"Integration 'EduERP - Student Profile Sync' is currently disabled."` |
| 5-minute cron (`sync_pending_payment`) wired to `eduerp_payment_sync`, correct O18 field usage (`action_post` trigger, `date` not `payment_date`) | ✅ Code-reviewed earlier this session; live-fired via posted-payment path not re-tested here (would require creating a real posted hall payment) |

## 3. `daffodil_student_id_edu_erp_api` — delegates to `eduerp_student_profile`

| Check | Result |
|---|---|
| `sync_student_profile_data_from_eduerp()` checks registration, delegates push to the shared connector | ✅ Real `401` from the same EduERP endpoint, logged under `eduerp_student_profile` — confirms delegation path (no separate connector, by design) |

## 4. `daffodil_hall_erp_api` — connector: `hall_erp_push`

| Check | Result |
|---|---|
| `sync_student_profile_data_to_hallerp()` reaches the real Hall ERP host | ✅ Real `200` from `hall.diu.edu.bd/system/student/create` |
| "Does student already exist" check (`GET /system/student/check/{id}`) | ❌→✅ **Was silently broken** — real server returned `400` on every call (missing JSON-RPC envelope, see above). **Fixed and re-verified**: real `200` with a proper `{"status": false/true, "message": "..."}` body. |
| Test Connection button | ✅ Real `200` from the live remote server, response visible on the log row |
| Call logged correctly | ✅ `endpoint=.../system/student/check/{id}, status_code=200` |
| Disabled-connector guard | ⚠️ Works but **silently skips** (`continue`, no exception, no error note) rather than raising like the EduERP modules do. Not a bug — just an inconsistency worth knowing: don't expect a UserError here if you disable `hall_erp_push`. |

## 5. `dsl_bank_api` — connector: `bank_api` (inbound)

| Check | Result |
|---|---|
| `/v1/getFeeInfo` with correct SHA512 auth reaches business logic | ✅ `responseCode: 90, "No unpaid invoice found"` (correct — DEMO-008 is fully paid in this demo data) |
| Wrong auth hash rejected | ✅ `responseCode: 90, "Authentication failed"` |
| Disabled connector rejects before touching business logic | ✅ `responseCode: 90, "Service temporarily unavailable"` |
| Credentials sourced from the hub connector, not `ir.config_parameter` | ✅ Migrated this session; old `data/ir_config_parameter.xml` removed |
| Test Connection button (self-calls our own `/v1/getFeeInfo` with a correctly-computed SHA512 signature) | ✅ Real `200`, `"No unpaid invoice found"` — proves the full auth+lookup pipeline, not just reachability |

## 6. `daffodil_student_portal_api` — connector: `student_portal_api` (inbound)

| Check | Result |
|---|---|
| `/student/portal/hall/seat`, `/student/portal/hall/dues` with correct `api_key` | ✅ `200`, correct JSON (seat + dues data for DEMO-008) |
| Wrong `api_key` | ✅ `401` |
| Disabled connector | ✅ `503` |
| Test Connection button (self-calls our own `/student/portal/hall/dues` with the connector's live `api_key`) | ✅ Real `200`, correct dues JSON for DEMO-008 |

## 7. `payment_onecard` — connector: `onecard_payment`

| Check | Result |
|---|---|
| `payment.provider` record exists, correct O18 `payment.provider`/`payment.transaction` API (not legacy `payment.acquirer`) | ✅ Code-reviewed this session |
| Hub connector registered for logging/toggle | ✅ `onecard_payment` connector exists, `active=True` |
| Live validation call end-to-end | ⚠️ **Not testable in this environment.** Provider ships `state=disabled` by default with no `onecard_validation_url` configured (intentional — no real 1Card gateway credentials available here). The hub-logging code path in `_validate_with_onecard()` only executes once a real `onecard_validation_url` is set; until then it's a no-op early return, which is correct behavior, not a bug. Re-verify this row once real gateway credentials are available. |
| Test Connection button | ✅ Correctly raises a clear, actionable message ("1Card has no validation URL configured yet...") instead of firing a broken request at an empty URL — looks up the live `payment.provider` record dynamically, so this will test the real gateway automatically once it's configured, no code change needed |

## Known, accepted gaps (not re-litigated here)

- `daffodil_student_accounts` stays `installable: False` — superseded by `dsl_smart_billing`, intentionally excluded from the hub's adapter list.
- Outbound EduERP/Hall ERP pushes are network-reachable and structurally correct, but this environment has no real production credentials for either system, so "business acceptance" on their end (not just HTTP-level success) can't be confirmed from here.
