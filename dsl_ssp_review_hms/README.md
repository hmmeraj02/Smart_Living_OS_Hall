# Sale Stock Purchase Review — Odoo 18

Version: `18.0.1.0.0`. Technical name: `dsl_ssp_review_hms`.

This module provides the Smart-Review dashboard, growth chart, accounting drill-down
reports, scheduled review emails, and an investment flag on accounts.

## Migration changes

- Odoo 18 manifest assets, Owl field component, and the bundled Chart.js library.
- List views, direct visibility expressions, current account form inheritance,
  QWeb mail bodies, inline mail headers, current cron fields and environment hook.
- Technical account types and shared account company membership; payment method
  outstanding accounts, payment states, payment memo and reconciliation APIs.
- Explicit `stock_account` dependency and Odoo 18 storable-product filtering.
- Batch record creation, quarterly emails, default dashboard periods, date validation,
  corrected refresh cron and report handling of payments covering multiple invoices.
- Summary updates only for actually posted moves, reversal when resetting posted
  entries, and serialized refreshes scoped to permitted companies.
- Unique access-control IDs, read-only summary caches, company record rules and
  authenticated report checks. Existing SSP groups retain their accounting-manager
  implication. Refresh requires the SSP Manager role.

## Install or upgrade

Place the module in the Odoo 18 addons path and restart Odoo. Install **Sale Stock
Purchase Review** from Apps, or update an existing installation:

```sh
./odoo-bin -c /path/to/odoo18.conf -d DATABASE -u dsl_ssp_review_hms --stop-after-init
```

Use `-i dsl_ssp_review_hms` for a new installation. Assign SSP Dashboard/User or
Manager to the intended users. The installation hook populates summaries; the
versioned migration script rebuilds them on upgrade. They can also be rebuilt from
**Smart-Review → Configuration → Refresh**.

An existing Odoo 14 database requires a separate core/database migration to Odoo 18
before using this module. Replacing this addon's code alone does not migrate core
accounting, stock, or other installed modules.

## Preserved business behavior

If another installed module supplies `account.move.sales_type`, its `online` value
is used to split online sales. On standard Odoo, invoices are classified as offline.
This addon does not create a competing custom sales field.

The original BDT labels and raw-currency aggregation are retained. Cross-currency
consolidation is not implemented. Balance and stock cards represent current totals;
the selected date range applies to period activity. Summary rebuilds scan posted
journal items and may take time on large databases.

## Validation

Regression tests are in `tests/test_migration.py`. Run on a separate test database:

```sh
./odoo-bin -c /path/to/odoo18.conf -d TEST_DATABASE -u dsl_ssp_review_hms \
  --test-enable --test-tags=/dsl_ssp_review_hms --http-port=8198 \
  --max-cron-threads=0 --stop-after-init
```

The browser test requires Chrome/Chromium. The suite exercises dashboard/email
rendering, all 20 report routes, payment allocation, journal reset/reposting,
summary rebuilds, deferred posting, and date validation.

Frontend implementation follows Odoo 18's [field registry API](https://www.odoo.com/documentation/18.0/developer/reference/frontend/registries.html)
and the locally installed journal dashboard graph component.
