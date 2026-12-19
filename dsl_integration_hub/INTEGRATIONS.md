# Integration Hub — per-module reference

Concrete request/response contracts for all 7 adapter modules. See
[`workflow.md`](workflow.md) for the hub's own architecture (connector model,
shared client, the 3-step convention for adding a new integration) and
[`CHECKLIST.md`](CHECKLIST.md) for live-tested pass/fail status of each row
below, including one real bug this caught and fixed (`hall_erp_push`'s
missing JSON-RPC envelope, see §3).

Every connector below also has a **Test Connection** button (its form view,
and a row-level "Test" link in the Integrations list) that fires a real,
read-only call through the same code path production traffic uses and shows
you the exact request/response — see CHECKLIST.md's "Test Connection"
section for how it's wired per connector.

---

## 1. `daffodil_edu_erp_api`

### `eduerp_payment_sync` — outbound, cron every 5 min

Pushes posted hall-fee payments to EduERP.

- **Trigger**: `account.payment.action_post()` (immediately) and the
  `Sync Pending Hall Payments to EduERP` cron (catches anything missed)
- **Endpoint**: `POST {base_url}/hall/v1/payment-collection`
- **Auth**: custom headers — `clientId`, `clientSecret` (from
  `extra_headers_json` on the connector)
- **Request body**:
  ```json
  {
    "tracerId": "<payment.id>",
    "semesterName": "Fall",
    "semesterYear": "2026",
    "studentId": "<student_registration_no or student_id_string>",
    "paymentMode": "<journal name>",
    "paymentAmount": "2500",
    "paymentDate": "2026-09-23T00:00:00.000",
    "createdTime": "2026-09-23T00:00:00.000",
    "createdBy": "710002592"
  }
  ```
- **Success response**: `{"status": true, ...}` → payment marked
  `is_sync_eduerp=True`
- **Failure**: any non-2xx, or `{"status": false}` → `is_sync_eduerp_note` set
  to the response/error text, `is_sync_eduerp` stays `False` (cron retries it
  next run)

### `eduerp_student_profile` — outbound

Registers/updates a student's profile in EduERP if not already registered.

- **Trigger**: `dsl.student.sync_student_profile_data_to_eduerp()` — called
  directly, or delegated to from `daffodil_student_id_edu_erp_api`'s button
- **Endpoint**: `POST {base_url}/v1/student` (base_url:
  `apps.diu.edu.bd:8021/rest`)
- **Auth**: none (open endpoint on EduERP's side)
- **Request body**:
  ```json
  {
    "id": "<student_registration_no or student_id_string>",
    "student_code": "<student_id_string>",
    "person": {
      "firstName": "...", "lastName": "...", "sex": "MALE|FEMALE",
      "birthDate": "1998-01-01T00:00:00", "email": "...", "mobile": "...",
      "presentHouse": "...", "presentStreet": "...", "presentCountry": "...",
      "presentZipCode": "...", "personType": "Student",
      "nationality": "...", "stuEnabled": 1
    }
  }
  ```
- **Success**: 2xx → `is_sync_eduerp=True`, note set to the response body
- **Failure**: raises `UserError`, note set to the exception text

### `eduerp_hall_ledger_details` — outbound

Pulls detailed hall ledger lines for the "Hall Payment Information" wizard
(used by `dsl.sl.allocation.request/renew/cancel`).

- **Trigger**: "Get Payment Information" button on an allocation record
- **Endpoints**:
  - `GET {eduerp_payment_sync base}/hall/v1/payment-collection/get-due/student/{id}` — summary (payable/paid/due totals)
  - `GET {this connector's base}/smallp/api/StudentHallLedgerAPI?accessKey=...&StudentID={id}` — itemized ledger lines (base_url: `billapi.daffodilvarsity.edu.bd`, `accessKey` stored in `config_json`)
- **Response**: summary → `{"studentId", "firstName", "payable", "paid", "due"}`; details → list of `{"student_ID", "paymentMode", "paY_HEAD", "installmenT_DATE", "installmenT_AMOUNT", "paiedAmount", "paymentDate"}`, rendered into the wizard's ledger lines.

---

## 2. `daffodil_student_id_edu_erp_api`

No connector of its own — reuses `eduerp_student_profile`.

- **Trigger**: "Sync from EduERP (Student Info)" button on the student form
- **Flow**: `GET {base}/v4/student/basic-info/{student_id}` to check if
  already registered (`{"status": "success"}` = yes) → if not, delegates to
  `daffodil_edu_erp_api`'s push (same connector, same payload as above)

---

## 3. `daffodil_hall_erp_api` — connector: `hall_erp_push`

Reverse sync: pushes a student's profile to the central Hall ERP whenever
their Student ID is set.

- **Trigger**: `dsl.student.write()` override, fires when `student_id_string`
  is set in the write values
- **Endpoints**:
  - `GET {base_url}/system/student/check/{student_id}` — existence check (base_url: `hall.diu.edu.bd`). **This endpoint is an Odoo `type='json'` controller on the remote side** — the request body must be a JSON-RPC envelope (`{"jsonrpc": "2.0", "method": "call"}`) or it 400s. Easy to miss since it's a `GET`.
  - `POST {base_url}/system/student/create` — registration if not found (plain REST, no envelope needed)
- **Auth**: none
- **Request body** (create):
  ```json
  {
    "first_name": "...", "middle_name": "...", "last_name": "...",
    "birth_date": "2026-01-01", "email": "...", "mobile": "...",
    "blood_group": "a+", "gender": "male",
    "student_id": "DEMO-008", "student_registration_no": "DEMO-REG-008",
    "street": "...", "street2": "...", "city": "...", "zip": "...",
    "semester_id": 3, "semester_type": 1, "semester_year": "2026"
  }
  ```
- **Success**: 2xx → `is_sync_hallerp=True`
- **Failure**: raises `UserError` with the exception text
- **Note**: disabling this connector makes the sync **silently no-op**
  (`continue`, no error raised) — different from the EduERP modules, which
  raise. See CHECKLIST.md.

---

## 4. `dsl_bank_api` — connector: `bank_api` (**inbound**)

Celfin / Islami Bank (IBBPLC) calls *these* routes — this is the one
integration where the hub's `base_url` field is informational only; the
credentials (`username`/`password`) are what the bank must present, not
where we call out to.

### `POST /v1/getFeeInfo`

- **Request** (from the bank):
  ```json
  {
    "operation": "FEE_INFO", "iid": "dci",
    "referenceId": "<student_id or reg_no>",
    "random": "<salt>", "userId": "<configured username>",
    "password": "<SHA512(password + random + referenceId)>"
  }
  ```
- **Success response**:
  ```json
  {
    "responseCode": "00", "responseMsg": "SUCCESS",
    "feeDetails": {"studentId": "...", "instituteName": "...", "fee": 2500.0, "totalDue": 2500.0, ...}
  }
  ```
- **Failure response**: `{"responseCode": "90", "responseMsg": "<reason>"}` —
  reasons include `"Invalid operation"`, `"Invalid iid"`,
  `"Authentication failed"`, `"Student not found"`,
  `"No unpaid invoice found"`, `"Service temporarily unavailable"` (connector
  disabled)

### `POST /v1/payment` (IPN)

- **Request**: `{"iid": "dci", "invoiceNo": "...", "trId": "...", "status": "APPROVED", "cr_amount": 2500.0, ...}`, auth hash = `SHA512(password + trId + invoiceNo)`
- **Effect on success**: creates and posts an `account.payment`, reconciled
  against the named invoice, idempotent on `trId` via `payment_reference`
- **Response**: `{"responseCode": "00"|"90", "responseMsg": "..."}`

---

## 5. `payment_onecard` — connector: `onecard_payment`

Standard Odoo `payment.provider`/`payment.transaction`. The actual gateway
URLs/token live on the **provider record** (`onecard_domain_url`,
`onecard_pay_url`, `onecard_validation_url`, `onecard_validation_token`) —
the hub connector exists purely so the validation call can be toggled off and
logged alongside everything else; it doesn't hold the real credentials.

- **Outbound (webhook-triggered)**: `POST {onecard_validation_url}` with
  `{"reff_id": "<payment reference>", "token": "<onecard_validation_token>"}`,
  expects `{"data": {...}}` or a flat notification dict back
- **Inbound routes**: `/payment/onecard/return` (browser redirect after
  payment), `/payment/onecard/webhook` (server-to-server notification)
- Ships `state="disabled"` by default — no live gateway credentials in this
  environment (see CHECKLIST.md)

---

## 6. `daffodil_student_portal_api` — connector: `student_portal_api` (**inbound**)

Daffodil's central Student Portal calls these routes; `api_key` is the shared
secret the portal must send as `?api_key=`.

### `GET /student/portal/hall/seat?student_id=...&api_key=...`
```json
{
  "student_id": "DEMO-008", "registration_no": "DEMO-REG-008", "name": "Mim Sultana",
  "has_seat": true, "allocation_reference": "...", "status": "provost_approved",
  "hall": "...", "level": "...", "room": "...", "semester": "...",
  "start_date": "2026-01-01", "end_date": "2026-06-30"
}
```
(`has_seat: false` and the rest omitted if no active allocation)

### `GET /student/portal/hall/dues?student_id=...&api_key=...`
```json
{
  "student_id": "DEMO-008", "name": "Mim Sultana",
  "total_billed": 2500.0, "total_paid": 2500.0, "total_due": 0.0,
  "fees": [{"reference": "...", "semester": "...", "total_amount": 2500.0, "amount_paid": 2500.0, "amount_due": 0.0, "due_date": "2026-10-01", "status": "paid"}]
}
```

### Error responses (both routes)
- `401 {"error": "Unauthorized"}` — wrong/missing `api_key`
- `404 {"error": "Student not found"}`
- `503 {"error": "Service temporarily unavailable"}` — connector disabled
