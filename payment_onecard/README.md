# 1Card — Odoo 18 local integration

This module uses Odoo's payment provider/transaction lifecycle. No additional app is required.
Configure Domain URL, Payment URL, Validation URL and Validation Token on **Payment Providers → 1Card**. Only system administrators can read credentials. The Integration Hub connector must also be enabled for initiation or verification. The provider is delivered **Disabled / Unpublished**.

## Verification contract and limitations

The Odoo 13 redirect form is the compatibility reference. No current gateway documentation or actual gateway verification was available. Tests use mocked HTTP only; this does **not** establish live gateway compatibility.

The validation POST sends `reff_id` and `token` to the transaction's provider URL with a 20-second timeout and no redirects. A JSON object, optionally wrapped in `data`, must contain:

- `reff_id`: exact Odoo transaction reference
- `tran_id`: non-empty gateway transaction ID
- `amount`: finite numeric amount matching the transaction at currency precision
- `currency_code`: exact Odoo currency code
- `status`: VALID / VALIDATED, PENDING / EXPIRED, or CANCEL / CANCELED / CANCELLED

`amount` and `currency_code` response names are conservative local contract assumptions: the legacy code did not validate them. Responses without these fields fail closed until authentic gateway evidence supports a mapping. No undocumented success-status aliases are accepted.

Browser return never confirms payment. Webhook HTTP results: 200 for verified processing/duplicate, 400 for invalid reference or validation mismatch, 503 for disabled/incomplete configuration or unavailable/malformed gateway response. This retry contract is local behavior; gateway retry compatibility remains unverified.

Canonical routes: `/payment/onecard/return`, `/payment/onecard/webhook`. Legacy aliases: `/payment/onecard/dpn`, `/payment/onecard/dpn/`, `/payment/onecard/ipn`, `/payment/onecard/ipn/`.

Transaction/provider locks and a unique gateway-reference constraint protect concurrent callbacks. Done/canceled transactions cannot be downgraded. Logs contain only reference, status and sanitized verification metadata, never token/raw payload. Hub Test Connection performs configuration checks only and explicitly says remote connectivity is not verified.

## Scope

No refunds, tokenization, manual capture, historical payment migration or Hall portal workflow changes. No modifications to Integration Hub core or other adapters. Do not submit the redirect form to live gateway endpoints when checking a local installation: Test Mode alone does not create a sandbox.

## Repeatable local tests

Use a disposable `*_test` database cloned from Hall; stop the local proxy before tests so browser traffic cannot reach a compose test container. Maintain the internal network and `max_cron_threads=0`.

```bash
docker compose -p odoo18hall -f docker-compose.hall.yml run --rm --no-deps hall18 odoo -c /etc/odoo/odoo_hall.conf -d hall_onecard_test -u payment_onecard --test-enable --test-tags /payment_onecard --http-interface=127.0.0.1 --stop-after-init

docker compose -p odoo18hall -f docker-compose.hall.yml run --rm --no-deps -T hall18 odoo shell -c /etc/odoo/odoo_hall.conf -d hall_onecard_test --no-http < addons_hall/payment_onecard/tests/concurrency_check.py
```

Concurrency checks intentionally create committed mocked fixtures in the disposable test database. Never run them against `hall18` or production.

## Upgrade and rollback

Version `18.0.1.1.0` upgrades the existing provider's display name/logo without overwriting its credentials, state, company or existing XML ID. The nullable unique gateway-reference field is new; existing provider references are also checked for reuse.

Implementation backups: `backups/onecard-implementation/module-before.tar.gz` and `hall18-before.dump`. Stop local Hall before restoring. Restore module files from the archive and restore the dump into a **new local database**, then point the local configuration to that database and its Hall filestore. Keep the current database until rollback is verified; do not drop production or restore anything remotely. Subsequent local business changes would require reconciliation before database rollback.
