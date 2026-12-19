# DSL ZKTeco BioTime Attendance - v18.0.1.0.0

## Workflow

1. Configure **Attendances -> ZKTeco -> BioTime Server**.
2. **Sync Attendance Log** imports every BioTime API transaction into **ZKTeco -> Attendance Log**.
3. Raw logs are stored even when no Odoo employee matches.
4. Enter BioTime `emp_code` in **Employee -> BioTime ID**.
5. For each employee and Bangladesh calendar day:
   - first punch = `hr.attendance.check_in`
   - last punch = `hr.attendance.check_out`
   - middle punches remain only in Attendance Log
6. Exactly one BioTime-managed `hr.attendance` row is maintained per employee/day.

Example:

- 10:26:18 -> Check In
- 10:26:20 -> middle log only
- 10:26:22 -> middle log only
- 12:20:03 -> middle log only
- 17:54:55 -> middle log only
- 19:09:25 -> Check Out

Result: one HR Attendance row from 10:26:18 to 19:09:25.

## Rebuilding old attendance

After upgrading from the old alternating-punch logic, open **ZKTeco -> BioTime Server** and click **Rebuild HR Attendance** once. It uses the already-stored raw logs and collapses old BioTime-created attendance rows into the new one-row-per-day structure.

Only HR Attendance rows already linked to BioTime logs are removed during the rebuild. Unrelated manual attendance rows are not deleted.

## Removed legacy workflow

The user-facing **All Attendance**, **ZKTeco Devices**, and **ZKTeco Sync History** menus are disabled. Their old database tables are not force-dropped during upgrade, which avoids destructive database migration; the current module no longer registers or uses those legacy models.

## Upgrade

```bash
./odoo-bin -c <odoo.conf> -d <database> -u dsl_zkteco_bio_time --stop-after-init
```

Restart Odoo normally after the upgrade.
